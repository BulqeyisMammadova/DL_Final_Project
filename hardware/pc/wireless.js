// PC-only loopback stream. Audio is never exposed through the phone server.
const equal=(a,b)=>a&&a.length===b.length&&a.every((v,i)=>v===b[i]);
const command=(url,id,signal)=>fetch(url,{method:'POST',cache:'no-store',redirect:'error',keepalive:url==='stop',headers:{'Content-Type':'application/json'},body:JSON.stringify({id}),signal});
export async function wireless({signal,onFrame,onGap,onWait}){
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),i=>i.toString(16).padStart(2,'0')).join('');
 const stats={frames:0,lost:0,invalid:0,repeated:0,gaps:0,timingWarnings:0,zero:0,peak:0,rms:0,lane:0,deliveredHz:0,clipped:0,gain:8,slot:2};
 let key,result,reader,token,seq,tick,last,first,overflow=new Uint8Array(),lastSecret,missed=false,warning=0;
 const start=performance.now();
 function gap(reason){
  if(missed||!stats.frames||signal.aborted)return;
  stats.gaps++;missed=true;onGap(reason);
 }
 const watch=setInterval(()=>{
   if(!last||performance.now()-last>420) {
    gap('Wi-Fi axınında fasilə');
    if(performance.now()-(last||start)>4800)onWait(stats.invalid&&stats.frames===0?'Səsin doğruluğu təsdiqlənmədi. Wi-Fi ayarlarını yenilə.':'Lövhə gözlənilir. Enerjini, 2,4 GHz Wi-Fi-ı və kompüterin şəxsi şəbəkə icazəsini yoxla.');
   }
 },600);
 try{
  result=await command('stream',id,signal);
  if(!result.ok)throw Error(result.status===409?'Mikrofon başqa səhifəyə qoşulub. Orada dayandır və təkrar sına.':'Wi-Fi açılmadı. Wi-Fi ayarlarını və proqramı yoxla.');
  reader=result.body.getReader();
  while(!signal.aborted){
   const {done,value}=await reader.read();
   if(done)throw Error('Kompüterdə Wi-Fi xidməti dayandı.');
   const data=new Uint8Array(overflow.length+value.length); data.set(overflow);data.set(value,overflow.length);
   let i=0;
   for(;i+716<=data.length&&!signal.aborted;i+=716){
    const unit=data.subarray(i,i+716), head=unit.subarray(16,40);
    if(head[0]!==72||head[1]!==83||head[2]!==65||head[3]!==49)continue;
    const secret=unit.subarray(0,16);
    if(!equal(lastSecret,secret)){
      key=await crypto.subtle.importKey('raw',secret,'AES-GCM',false,['decrypt']);lastSecret=secret.slice();
    }
    const iv=new Uint8Array(12);iv.set(head.subarray(4,12));iv.set(head.subarray(20),8);
    let clear;
    try{clear=await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:head,tagLength:128},key,unit.subarray(40))}
    catch{stats.invalid++;continue}
    if(signal.aborted)break;
    const dv=new DataView(clear),session=head.subarray(4,20);
    const flags=dv.getUint16(18,true),next=dv.getUint32(8,true),stamp=dv.getUint32(12,true);
    if(clear.byteLength!==660||dv.getUint32(0,false)!==0x48533034||dv.getUint16(16,true)!==16000||flags>7||
       next!==new DataView(head.buffer,head.byteOffset,24).getUint32(20,true)){stats.invalid++;continue}
    const t=performance.now();
    if(!equal(token,session)){
      if(token)gap('Lövhə yenidən qoşuldu');
      token=session.slice();seq=undefined;
    }else if(seq!==undefined){
      if(next<=seq){stats.repeated++;continue}
      if(next>seq+1){stats.lost+=next-seq-1;gap('Wi-Fi paketi itdi')}
      else if(t-last>300||((stamp-tick)>>>0)>110)gap('Wi-Fi axınında fasilə');
      else if((flags&1)!==stats.lane)gap('Kanal dəyişdi');
    }
    missed=false;last=t;first??=t;seq=next;tick=stamp;
    stats.lane=flags&1;if(flags&4)stats.timingWarnings++;
    const pcm=new Int16Array(320);
    let peak=0,sum=0;
    for(let j=0;j<320;j++){
     const x=pcm[j]=dv.getInt16(j*2+20,true);
     if(x===-32768||x===32767)stats.clipped++;
     peak=Math.max(peak,Math.abs(x));sum+=x*x;
    }
    stats.frames++;if(!peak)stats.zero++;stats.peak=peak;stats.rms=Math.sqrt(sum/320);
    stats.deliveredHz=last>first?Math.round((stats.frames-1)*320000/(last-first)):0;
    onFrame(pcm,{...stats});
   }
   overflow=data.slice(i);
  }
 }catch(err){
   if(!signal.aborted)throw err;
 }finally{
  clearInterval(watch);
  if(reader)try{await reader.cancel()}catch{}
  if(lastSecret)lastSecret.fill(0);
  try{await command('stop',id,AbortSignal.timeout(1400))}catch{}
 }
}
