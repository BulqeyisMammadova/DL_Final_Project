import {startModel} from './weights.js';
import {gates,scoreText} from './decision.js';
import {watchPanel} from './watch.js';
import {wireless} from './wireless.js';
let network='usb', paired=false,airError='';
import {live} from './read.js';
const u=Object.fromEntries([...document.querySelectorAll('[id]')].map(el=>[el.id,el]));
const watchStatus=watchPanel(u);
const names=['Digər səs','Qapı döyülməsi','Qapı zəngi','Alarm','Körpə ağlaması'];
const map=['other','door_knock','doorbell','alarm','baby_cry'];
const sec=n=>n.toFixed(2).replace('.',',')+' s';
const pct=n=>(100*n).toFixed(1).replace('.',',')+'%';
let profile='live';
const meters=names.map((s,i)=>{
 s+=' <small class="gate" hidden></small>';
 const d=document.createElement('div');d.className='meter';
 d.innerHTML='<div class="row"><span>'+s+'</span><b>—</b></div><div class="track"><i></i></div>';
 u.scores.append(d);return d;
});
function applyProfile(){
 profile=u.validationMode.checked?'validation':'live';
 u.profileTitle.textContent=profile==='live'?'Canlı':'Model hədləri';
 u.filterHint.textContent=profile==='live'
  ?'Qapı zəngi 90% · Körpə ağlaması 75% · 2,5 saniyədə ən azı 3 zərbə'
  :'Qapı zəngi 60% · Körpə ağlaması üçün əlavə hədd yoxdur · Tək zərbə də bildiriş yarada bilər';
 meters.forEach((m,i)=>{
  const badge=m.querySelector('small'),minimum=gates[profile][i];
  badge.textContent=minimum?'Hədd '+Math.round(minimum*100)+'%':'';
  if(i===1&&profile==='live')badge.textContent+=' · 2,5 s · 3+ zərbə';
  badge.hidden=!minimum;
 });
}
let worker,run=0,ready=false,mode='idle',ctrl,buf,fill,ix,waiting,decisions,last,events,trend=[],current=0,bellAt=0;
function changeProfile(){
 if(mode!=='idle')return;
 applyProfile();
 reset('SƏS MƏNBƏYİ');
 state('Model hazırdır');
 hint('Rejim dəyişdi. Wi-Fi ilə başlat və ya WAV faylı aç.');
}
u.liveMode.onchange=u.validationMode.onchange=changeProfile;
applyProfile();
function state(t,level='ok'){u.state.textContent=t;u.state.className=level}
function hint(t,err=false){u.hint.textContent=t;u.hint.className=err?'bad':''}
function setMode(v){
 mode=v;const active=v==='live'&&network==='usb';controls();
 u.usb.disabled=!ready||!navigator.serial||!(active||v==='idle');
 u.usb.textContent=active?'Dayandır':v==='closing'?'Port bağlanır…':'USB sınağı';
 u.usb.classList.toggle('stop',active);
 u.open.disabled=!ready||v!=='idle';
 for(const el of [u.gain,u.slot,u.fix,u.liveMode,u.validationMode])el.disabled=!ready||v!=='idle';
 u.ring.disabled=true;
}
function draw(){
 const g=u.wave.getContext('2d'),d=devicePixelRatio||1;
 const w=Math.round(u.wave.clientWidth*d),h=Math.round(u.wave.clientHeight*d);
 if(u.wave.width!==w)u.wave.width=w;if(u.wave.height!==h)u.wave.height=h;
 g.clearRect(0,0,w,h);g.fillStyle='#30515a';
 for(let k=0;k<6;k++)g.fillRect(k*w/5,0,d,h);
 g.fillStyle='#497078';g.fillRect(0,h/2,w,d);
 const m=Math.max(4000,...trend),n=mode==='file'||u.source.textContent==='WAV FAYLI'?250:250;
 const delta=w/n;
 for(let k=0;k<trend.length;k++){
  const v=trend[k],height=Math.sqrt(v/m)*h*.91;
  g.fillStyle=v>=32767?'#ffbf85':'#76e5c1';
  g.fillRect((k+n-trend.length)*delta,(h-height)/2,Math.max(1,delta*.74),Math.max(1,height));
 }
}
window.addEventListener('resize',draw);
function clearScore(title,sub){
 u.label.textContent=title;u.label.className='';u.pct.textContent='';u.sub.textContent=sub;
 for(const m of meters){m.querySelector('i').style.width='0';m.querySelector('b').textContent='—';m.classList.remove('top')}
}
function reset(source){
 run++;waiting=ix=fill=decisions=events=current=0;buf=new Int16Array(15920);
 trend=[];draw();u.trackLog.replaceChildren();u.empty.hidden=false;u.meta.textContent=u.alert.textContent='';u.source.textContent=source;
 last=Array(5).fill(-Infinity);u.count.textContent='0 qərar';u.rate.textContent='16 kHz · mono';u.clock.textContent='';u.span.textContent='1,935 saniyə';
 clearScore('Səs gözlənilir','Balans+Fon · 5 səs sinfi');
}
function show(result,sub){
 const {label,scores,blocked,pending}=result;
 u.label.textContent=blocked?'Həddən aşağı':names[label];u.label.className=label?'hot':'';
 u.sub.textContent=blocked?names[blocked]+' · hadisə qeydə alınmadı':sub;
 u.pct.textContent=scoreText(scores[blocked||label],blocked||label,profile);
 if(pending&&mode==='file'){
  u.label.textContent='Təsdiqlənmədi';u.pct.textContent='';u.sub.textContent='Döyüntü şərtləri ödənmədi';
 }else if(pending){
  u.label.textContent='Dinləyir…';u.pct.textContent='';
  u.sub.textContent=pending.sent?'Bu seriya artıq qeydə alınıb':
   pending.hits?pending.hits+' zərbə · '+sec(pending.spanMs/1000)+(pending.hits>=3?' · səs yoxlanır':' · təkrar gözlənilir'):'Ardıcıl zərbələr gözlənilir';
 }
 meters.forEach((m,i)=>{
  m.querySelector('i').style.width=(100*scores[i])+'%';m.querySelector('b').textContent=scoreText(scores[i],i,profile);
  m.classList.toggle('top',!pending&&!blocked&&i===label);
 });
 u.count.textContent=decisions+' qərar';
}
function addEvent(r,t){
 const id=r.label;
 if(!id||(id===1&&profile==='live'&&!r.knock)||t-last[id]<5)return;
 last[id]=t;events++; if(mode==='live')syncPhone(r);u.empty.hidden=true;
 const li=document.createElement('li');
 const ts=document.createElement('time'),text=document.createElement('b'),prob=document.createElement('span');
 ts.textContent=sec(t);text.textContent=names[id];prob.textContent=pct(r.scores[id]);li.append(ts,text,prob);u.trackLog.prepend(li);
 if(u.trackLog.children.length>100)u.trackLog.lastChild.remove();
}
function adjustText(duplicate){
 if(!duplicate)return 'Standart emal';
 return u.fix.checked?'Təkrar nümunələr düzəldildi':'Təkrar nümunələr tapıldı · düzəliş sönülüdür';
}
function fail(t){
 state('Dayandı','bad');hint(t,true);
}
function onMessage({data:m}){
 if(m.type==='ready'){
  ready=true;setMode('idle');state('Model hazırdır');
  hint('Əvvəlcə iPhone bağlantısını sına. Wi-Fi quraşdırıldıqdan sonra “Wi-Fi ilə başlat” düyməsinə bas.');return;
 }
 if(m.type==='error'&&(!ready||m.epoch===run)){
  if(ctrl)ctrl.abort();setMode('idle');fail(m.message);return;
 }
 if(run!==m.epoch)return;
 if(m.type==='progress')hint('WAV təhlil olunur… '+m.n+' səs parçası işləndi.');
 if(m.type==='live'&&mode==='live'){
  waiting=Math.max(0,waiting-1);
  if(!m.result)return;
  if(performance.now()-m.clock>1200){
   hint('Model gecikir. Köhnə qərar ötürüldü. Ağır proqramları bağlayıb sınağı təkrarla.',true);
   return;
  }
  decisions++;const t=(m.index*7680+15600)/16000;
  show(m.result,map[m.result.label]+' · '+adjustText(m.result.phase>=0));
  addEvent(m.result,m.sourceTime||current);
  u.span.textContent=Math.round(m.ms)+' ms';
  if(!bellAt)u.ring.disabled=false;
  if(decisions===1||u.hint.className==='bad'||u.hint.textContent.startsWith('İlk qərar'))hint('Mikrofon işləyir. Dinamikin səsini orta səviyyəyə gətir və “Zəngi səsləndir” düyməsinə bas.');
 }
 if(m.type==='file'&&mode==='file'){
  decisions=m.all.length;
  let top=m.all[0];
  for(const x of m.all){
   addEvent(x,x.at);
   if(x.label&&(!top.label||x.scores[x.label]>top.scores[top.label])||!x.label&&!top.label&&x.scores[0]>top.scores[0])top=x;
  }
  show(top,'Seçilmiş qərar · '+sec(top.at-1.935)+' – '+sec(top.at));
  u.meta.textContent=decisions+' qərar · '+events+' hadisə · '+adjustText(m.corrected>0);
  u.count.textContent=decisions+' qərar';
  state('Təhlil bitdi');setMode('idle');
  hint(events?'Ən yüksək qiymət alan hədəf səs göstərilir. Hadisə vaxtları qərar anını bildirir.':'Hədəf səs qeydə alınmadı.');
 }
}
function frame(x,s){const resume=performance.now()-pairBeat>1100;pairBeat=performance.now();
 current=s.frames/50;
 if(s.frames===1||resume){
  state(network==='wifi'?'Canlı Wi-Fi':'Canlı USB');hint('İlk qərar üçün təxminən iki saniyə səs toplanır…');
  clearScore('Dinləyir…',network==='wifi'?'INMP441 · Wi-Fi':'INMP441 · USB');
 }
 if(s.frames%3===1){
  u.clock.textContent=sec(current);
  u.rate.textContent=s.frames>15?Math.round(s.deliveredHz)+' Hz · kanal '+s.lane:'16 kHz · mono';
  u.meta.textContent=s.frames+' paket · '+s.lost+' itki · '+s.clipped+' kəsilmiş nümunə · '+s.gaps+' fasilə';
  if(s.frames>150&&Math.abs(s.deliveredHz-16000)>800)u.alert.textContent='Ötürmə sürəti 16 kHz-dən uzaqdır. Nəticələri ehtiyatla qiymətləndir.';
  else if(s.frames>=100&&s.zero>.9*s.frames)u.alert.textContent='Siqnal çox zəifdir. Dayandırıb digər kanalı sına.';
  else u.alert.textContent='';
 }
 trend.push(s.peak);if(trend.length>250)trend.shift();if(!(s.frames%2))draw();
 buf.set(x,fill);fill+=x.length;
 if(fill>=15600){
  if(waiting<3){
   const patch=buf.slice(0,15600);
   worker.postMessage({type:'live',profile,epoch:run,index:ix,x:patch,clock:performance.now(),sourceTime:current,fix:u.fix.checked},[patch.buffer]);waiting++;
  }else{
   u.alert.textContent='Model gecikir. Köhnə səs hissəsi ötürüldü.';clearScore('Emal gecikir','Yeni səs gözlənilir');
  }
  ix++;buf.copyWithin(0,7680,fill);fill-=7680;
 }
}
function onGap(msg){pairBeat=-Infinity;
 run++;ix=fill=waiting=0;u.ring.disabled=true;
 clearScore('Axında fasilə',msg);u.alert.textContent=msg;
}
u.usb.onclick=async()=>{
 if(mode==='live'){setMode('closing');ctrl.abort();return}
 if(mode!=='idle')return;
 let failed=false;setMode('select');
 try{
  const port=await navigator.serial.requestPort({filters:[{usbVendorId:0x10c4}]});
  network='usb';pairBeat=-Infinity;reset('INMP441 · USB');ctrl=new AbortController();setMode('live');state('Qoşulur…','');
  hint('W4 ilə bağlantı qurulur. USB-ni qoşulu saxla.');
  await live(port,{gain:+u.gain.value,slot:+u.slot.value,signal:ctrl.signal,onFrame:frame,onGap});
 }catch(e){failed=true;fail(e.name==='NotFoundError'?'Port seçilmədi. CP2102 qoşulanda yenidən sına.':e.message)}
 finally{
  run++;ctrl=null;u.tone.pause();bellAt=0;setMode('idle');
  if(!failed){state('USB dayandı','');hint('Port sərbəstdir. Son nəticə ekranda saxlanılıb.')}
 }
};
u.ring.onclick=async()=>{
 if(mode!=='live'||u.ring.disabled)return;
 const started=bellAt=Date.now();u.ring.disabled=true;
 try{
  u.tone.currentTime=0;await u.tone.play();
  hint('Qapı zəngi səslənir. Mikrofondan gələn nəticəyə və hadisələr siyahısına bax.');
 }catch(e){hint('Səs səslənmədi. Kompüterdə səs çıxışını yoxla.',true)}
 setTimeout(()=>{if(bellAt!==started)return;bellAt=0;if(mode==='live'){u.ring.disabled=false;hint('Sınağı təkrarlaya və ya öz qapı zəngini mikrofona dinlədə bilərsən.')}},6000);
};
function unpack(data){
 const d=new DataView(data),bad=()=>{throw Error('W4 ilə yazılmış mono 16 kHz PCM16 WAV seç.')};
 const str=i=>String.fromCharCode(...new Uint8Array(data,i,4));
 if(data.byteLength<44||str(0)!=='RIFF'||str(8)!=='WAVE')bad();
 let pcm,fmt=false;
 for(let i=12;i+8<=data.byteLength;){
  const kind=str(i),len=d.getUint32(i+4,true);i+=8;
  if(i+len>data.byteLength)bad();
  if(kind==='fmt '){if(len<16||d.getUint16(i,true)!==1||d.getUint16(i+2,true)!==1||d.getUint32(i+4,true)!==16000||d.getUint16(i+14,true)!==16)bad();fmt=true}
  if(kind==='data'){if(len%2)bad();pcm=new Int16Array(data,i,len/2)}
  i+=len+len%2;
 }
 if(!fmt||!pcm)bad();
 if(pcm.length<30960)throw Error('Yazı ən azı 1,935 saniyə olmalıdır.');
 return pcm;
}
u.open.onclick=()=>{u.file.value='';u.file.click()};
u.file.onchange=async()=>{
 const f=u.file.files[0];if(!f||mode!=='idle')return;
 reset('WAV FAYLI');setMode('file');
 try{
  if(f.size>4*1024*1024)throw Error('Qısa sınaq üçün 4 MB-dək WAV faylı seç.');
  const x=unpack(await f.arrayBuffer());
  state('WAV təhlil olunur…');u.clock.textContent=sec(x.length/16000);
  const n=Math.floor(x.length/250);
  for(let i=0;i<250;i++){let v=0;for(let j=i*n;j<(i+1)*n;j++)v=Math.max(v,Math.abs(x[j]));trend.push(v)}
  draw();hint('WAV təhlil olunur…');clearScore('Təhlil edilir…',f.name.slice(0,66));
  worker.postMessage({type:'file',profile,epoch:run,x,fix:u.fix.checked},[x.buffer]);
 }catch(e){fail(e.message);setMode('idle')}
};
async function load(){
 draw();
 try{
  if(!window.isSecureContext||window.top!==window.self)throw Error('HTML faylını kompüterə endirib Google Chrome-da ayrıca aç.');
  const url=URL.createObjectURL(new Blob([u.engine.textContent],{type:'text/javascript'}));
  worker=new Worker(url);worker.onmessage=onMessage;
  worker.onerror=()=>{ready=false;ctrl?.abort();setMode('idle');fail('Model açıla bilmədi. Faylı yenidən Chrome-da aç.')};
  const raw=u.weights.textContent.trim();
  const bytes=new Uint8Array(Math.floor(raw.length/4*3)-(raw.endsWith('==')?2:raw.endsWith('=')?1:0));
  for(let i=0,j=0;i<raw.length;i+=262144){
   const block=atob(raw.slice(i,i+262144));
   for(let k=0;k<block.length;k++)bytes[j++]=block.charCodeAt(k);
  }
  u.weights.remove();u.engine.remove();
  await startModel(worker,bytes);
 }catch(e){fail(e.message)}
}
let pairBeat=-Infinity,busyPoll=false,lastUpdate=0,nextUpdate=0,requestedPing=0,pingTime=0,pinging=false;
function controls(){
 const free=mode==='idle'&&ready;
 u.wifi.disabled=!(free&&paired&&!airError||mode==='live'&&network==='wifi');
 u.wifi.textContent=mode==='live'&&network==='wifi'?'Dayandır':'Wi-Fi ilə başlat';
 u.wifi.classList.toggle('stop',mode==='live'&&network==='wifi');
 u.configure.setAttribute('aria-disabled',mode!=='idle'?'true':'false');
 u.configure.onclick=()=>mode==='idle';
}
async function syncPhone(ev){
 const active=mode==='live'&&performance.now()-pairBeat<1300;
 if(!ev&&busyPoll)return;
 if(!ev)busyPoll=true;
 const n=++nextUpdate;
 try{
  const msg={live:active};
  if(active&&ev){
   msg.profile=profile;msg.label=ev.label;msg.score=ev.scores[ev.label];
   if(ev.knock)msg.knock=ev.knock;
  }
  const res=await fetch('state',{method:'POST',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify(msg),signal:AbortSignal.timeout(2300)});
  if(!res.ok)throw Error();
  const st=await res.json();
  if(n<lastUpdate)return;lastUpdate=n;
  watchStatus(st.watch,st.watchLayout);
  const access=st.access;
  u.networkCheck.hidden=!access?.note;
  u.networkCheck.textContent=access?.note||'';
  u.networkCheck.className=access?.ok?'ok':'';
  paired=!!st.air.paired;airError=st.air.error||'';controls();
  u.mq.textContent=st.mqtt?'MQTT · kompüter hazırdır':'MQTT dayanıb';u.mq.className=st.mqtt?'ok':'off';
  u.phoneState.textContent=st.phone?'Telefon qoşulub':'Telefon gözlənilir';u.phoneState.className=st.phone?'ok':'';
  u.ping.disabled=pinging||!st.mqtt||!st.phone||Date.now()-pingTime<1800;
  if(requestedPing){
   const ack=st.checked===requestedPing,timeout=Date.now()-pingTime>5500;
   u.testResult.className=!ack&&timeout?'bad':'';
   u.testResult.textContent=ack?'MQTT sınağını telefon təsdiqlədi ✓':timeout?'Cavab gəlmədi. Safari-ni aç və təkrar yoxla.':st.ping===requestedPing?'MQTT keçdi. Telefon gözlənilir…':'MQTT yoxlanılır…';
  }
  const ok=(requestedPing||st.ping)&&st.checked===(requestedPing||st.ping);
  if(!st.mqtt){u.step.textContent='MQTT bağlantısı kəsildi';u.instruction.textContent='BASLA.cmd faylını yenidən başlat və yeni QR kodu oxut.'}
  else if(!st.phone){u.step.textContent='iPhone kamerası ilə QR kodu oxut';u.instruction.textContent='Telefonu kompüterlə eyni Wi-Fi şəbəkəsinə qoş. Keçidi Safari-də açıq saxla.'}
  else if(!ok){u.step.textContent='Telefon bağlantısını sına';u.instruction.textContent='“MQTT-ni yoxla” düyməsinə bas. Sınaq səs yaratmır, telefona yoxlama mesajı göndərir.'}
  else if(!active){u.step.textContent='Telefonla əlaqə yoxlanıldı';u.instruction.textContent=paired?'Lövhəni enerji mənbəyinə qoş və “Wi-Fi ilə başlat” düyməsinə bas.':'İndi “Wi-Fi-ı qur” düyməsinə bas. İlk dəfə USB kabeli lazımdır.'}
  else {u.step.textContent='Telefon hazırdır';u.instruction.textContent='“Zəngi səsləndir” düyməsi ilə canlı sınaq et. Safari açıq qalsın.'}
  u.wireInfo.textContent=network==='usb'&&active?'USB ilə dinlənilir':!paired?'ESP8266 · ilk quraşdırma':st.air.board?'ESP8266 · '+st.air.board:'ESP8266 · cütləşdirilib';
  u.wireHelp.textContent=airError||(network==='usb'&&active?'Wi-Fi-a qayıtmaq üçün USB-ni dayandır və lövhəni yenidən işə sal.':!paired?'Wi-Fi ayarlarını lövhəyə bir dəfə USB ilə yaz.':active?'Səs Wi-Fi ilə gəlir. Telefon ekranında bildirişləri yoxla.':st.air.board?'Lövhə şəbəkədədir. Mikrofonu başlat.':'Adapteri və 2,4 GHz şəbəkəsini yoxla. Lövhənin açılması bir qədər vaxt ala bilər.');
  if(!airError&&paired&&!st.air.board&&!(network==='usb'&&active)){
   const details={
    route:'ESP tanındı, amma başqa adapterdən cavab gedir. Terminalı bağla və SEBEKE.cmd ilə Wi-Fi ünvanını seç.',
    unverified:'Tanıtma paketi gəldi, lakin açar uyğun gəlmədi. Eyni Windows hesabını və cütləşdirməni yoxla.'
   };
   u.wireHelp.textContent=details[st.air.diagnosis]||'UDP 4210 · ESP-dən təsdiqlənmiş paket gözlənilir. Enerjini və 2,4 GHz Wi-Fi şəbəkəsini yoxla.';
  }
  u.configure.textContent=paired?'Wi-Fi ayarları':'Wi-Fi-ı qur';
  u.receipt.className=st.last&&st.seen===st.last?'ok':'';
  u.receipt.textContent=st.last?names[st.label]+' · '+(st.seen===st.last?'Telefon ekranında göstərildi':'MQTT qəbul etdi, ekran təsdiqi gəlməyib'):'Canlı səs hadisəsi gözlənilir';
 }catch(e){
  if(n<lastUpdate)return;lastUpdate=n;
  u.ping.disabled=true;u.mq.className='off';u.mq.textContent='Əlaqə kəsildi';u.phoneState.textContent='Telefon əlaqəsi yoxlanmır';u.phoneState.className='';
  u.step.textContent='BASLA.cmd pəncərəsini yoxla';u.instruction.textContent='Bağlanıbsa, terminalı yenidən aç və yeni QR kodu oxut.';
 }finally{if(!ev)busyPoll=false}
}
u.ping.onclick=async()=>{
 pinging=true;u.ping.disabled=true;u.testResult.className='';requestedPing=0;pingTime=Date.now();u.testResult.textContent='Sınaq göndərilir…';
 try{
  const res=await fetch('ping',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(2600)});
  if(!res.ok)throw Error();
  requestedPing=(await res.json()).seq;
 }catch{u.testResult.textContent='MQTT sınağı alınmadı. Bir az sonra təkrarla.'}
 finally{pinging=false;syncPhone()}
};
u.wifi.onclick=async()=>{
 if(mode==='live'&&network==='wifi'){setMode('closing');ctrl.abort();return}
 if(mode!=='idle'||!paired)return;
 let failed=false;
 try{
  network='wifi';pairBeat=-Infinity;reset('INMP441 · Wi-Fi');ctrl=new AbortController();setMode('live');state('Wi-Fi gözlənilir','');
  hint('Lövhə axtarılır. ESP8266 enerji mənbəyinə qoşulu olmalıdır.');
  await wireless({signal:ctrl.signal,onFrame:frame,onGap,onWait:t=>{hint(t,true);state('Wi-Fi gözlənilir','')}});
 }catch(e){failed=true;fail(e.message)}
 finally{run++;ctrl=null;u.tone.pause();bellAt=0;setMode('idle');pairBeat=-Infinity;
 if(!failed){state('Wi-Fi dayandı','');hint('Dinləmə dayandı. Son nəticə ekranda saxlanılıb.')}}
};
setInterval(()=>syncPhone(),650); syncPhone();

load();
