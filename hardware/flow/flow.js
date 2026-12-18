'use strict';
// HomeSound Flow. The page only receives event metadata and never reads the phone microphone.
const $=id=>document.getElementById(id);
const kinds=[
 null,
 ['door_knock','door','Qapı döyülür','Qapı döyülür'],
 ['doorbell','bell','Qapı zəngi','Qapı zəngi çalır'],
 ['alarm','alarm','Siqnal səsi','Siqnal səslənir'],
 ['baby_cry','baby','Körpə ağlayır','Körpə ağlayır']
];
const icon=(name,size=20)=>'<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+({right:'M9 5l7 7-7 7',check:'M4 12l5 5 11-11',bars:'M3 10v4m4-8v12M12 3v18m5-15v12m4-8v4'})[name]+'"/></svg>';
const brand=document.querySelector('.brand').outerHTML;
const list=[],known=new Set(),totals=[0,0,0,0,0];
const art=(k,c='')=>'<img class="art '+c+'" src="'+k+'.webp" alt="">';
let active=null,focusTarget=null,receipt=null,pingReceipt=null;
$('sounds').innerHTML=[2,1,3,4].map(id=>{
 const [,k,name]=kinds[id];
 return '<button type="button" data-preview="'+id+'" class="cell '+k+'" aria-label="'+name+' animasiyasına bax"><span>'+name+'</span><em></em>'+art(k)+'<small id="n'+id+'">0 dəfə</small></button>';
}).join('');
function historyView(){
 for(let id=1;id<=4;id++)$('n'+id).textContent=totals[id]+' dəfə';
 $('total').textContent=totals.reduce((a,b)=>a+b)+' hadisə';
 const count=list.filter(e=>!e.read).length;
 $('unseen').textContent=count?count+' yeni':'';
 if(!list.length)return;
 $('history').className='list';
 $('history').innerHTML=list.map(e=>{
  const [,k,name]=kinds[e.id];
  return '<button class="row '+k+'" data-seq="'+e.seq+'"><span class="tile">'+art(k)+'</span><div><b>'+name+'</b><small>'+e.when+' · '+e.confidence+'</small></div>'+(e.read?'':'<i class="newdot" aria-label="Yeni"></i>')+icon('right',17)+'</button>';
 }).join('');
}
historyView();
function show(e,fresh){
 if(!active)focusTarget=document.activeElement;
 active=e;
 const [,k,,name]=kinds[e.id];
 $('base').inert=true;
 $('base').setAttribute('aria-hidden','true');
 const preview=!!e.preview;
 const source=preview?'Önizləmə':fresh?'Yeni bildiriş':'Tarixçə';
 const detail=preview?'Sınaq görüntüsü · Saata göndərilmir':e.when;
 const meta=preview?'':'<div class="hs-meter">'+icon('bars')+'Modelin balı <b>'+e.confidence+'</b></div>';
 const visual='<div class="hs-scene '+k+'"><i class="hs-orbit"></i>'+HSMotion.art(k)+'</div>';
 $('alarm').innerHTML='<section class="alert '+k+'" role="alertdialog" aria-modal="true" aria-labelledby="heading"><div class="alertBody"><div class="ahead">'+brand+'<span class="demo">'+source+'</span></div><div class="hs-center">'+visual+'<div class="event"><h1 id="heading">'+name+'</h1><p>'+detail+'</p></div>'+meta+'</div><button id="ack" class="cta ack">'+icon('check')+(preview||e.read?'Bağla':'Gördüm')+'</button></div></section>';
 $('ack').focus({preventScroll:true});
 if(fresh)requestAnimationFrame(()=>requestAnimationFrame(()=>{
  if(!document.hidden&&active===e&&!$('setupWatch').open)receipt=e.seq;
 }));
}
function closeCard(read){
 if(!active)return;
 const seq=active.seq;
 if(read)active.read=true;
 $('alarm').replaceChildren();active=null;
 $('base').inert=false;$('base').removeAttribute('aria-hidden');
 historyView();
 if(read&&focusTarget?.dataset?.seq)document.querySelector('[data-seq="'+seq+'"]')?.focus({preventScroll:true});
}
$('history').addEventListener('click',ev=>{
 const b=ev.target.closest('[data-seq]'),e=list.find(x=>x.seq===Number(b?.dataset.seq));
 if(e)show(e,false);
});
$('alarm').addEventListener('click',ev=>{if(ev.target.closest('#ack'))closeCard(true)});
$('sounds').addEventListener('click',ev=>{
 const b=ev.target.closest('[data-preview]');if(!b)return;
 const id=Number(b.dataset.preview);
 if(kinds[id])show({id,preview:true},false);
});
document.addEventListener('keydown' ,ev=>{if(ev.key==='Escape')closeCard(false)});
const statuses={
 connecting:['Qoşulur…','Kompüter yoxlanılır','Bağlantı gözlənilir'],
 offline:['Əlaqə kəsildi','Wi-Fi bağlantısını yoxla','Yenidən qoşulur…'],
 waiting:['Mikrofon gözlənilir','Kompüterdə səsi başlat','MQTT qoşulub'],
 broker:['MQTT gözlənilir','Kompüterə qoşuldu','MQTT bağlantısı yoxlanılır'],
 online:['Dinləyir','Mikrofon aktivdir','MQTT qoşulub']
};
let lastStatus='';
function status(key){
 if(lastStatus===key)return;
 lastStatus=key;
 const [title,details,link]=statuses[key];
 $('state').textContent=title;$('details').textContent=details;$('link').textContent=link;
 $('card').classList.toggle('off',key!=='online');
}
const valid=n=>Number.isSafeInteger(n)&&n>=0;
let revision=0,cursor=null,timer,controller;
function accept(data,now){
 let latest=null;
 for(const item of data.events){
  if(item?.type==='connection_check'&&item.test===true&&valid(item.seq)&&item.seq>cursor&&item.seq<=data.cursor){
   const box=$('pingResult');box.hidden=false;
   box.textContent='✓ MQTT sınağı keçdi · '+new Date().toTimeString().slice(0,8);
   requestAnimationFrame(()=>requestAnimationFrame(()=>{if(!document.hidden)pingReceipt=item.seq}));
   continue;
  }
  if(!item||!valid(item.seq)||item.seq<=cursor||item.seq>data.cursor||item.test||item.class_map_version!=='5class-v1')continue;
  const {label_id:id,event_id:uid,score}=item;
  if(!valid(id)||!kinds[id]||kinds[id][0]!==item.label||typeof uid!=='string'||!uid.trim()||uid.length>128||known.has(uid))continue;
  const at=typeof item.timestamp_utc==='string'?Date.parse(item.timestamp_utc):NaN;
  if(!Number.isFinite(at)||now-at>5000||at-now>3000||!Number.isFinite(score)||score<0||score>1)continue;
  known.add(uid);
  if(known.size>200)known.delete(known.values().next().value);
  const row={id,seq:item.seq,when:new Date(at).toTimeString().slice(0,8),confidence:(score*100).toFixed(1).replace('.',',')+'%',read:false};
  totals[id]++;list.unshift(row);
  if(!latest||row.seq>latest.seq)latest=row;
 }
 if(latest){
  if($('setupWatch').open)$('setupWatch').close();
  list.sort((a,b)=>b.seq-a.seq);if(list.length>50)list.length=50;
  historyView();show(latest,true);
 }
}
async function poll(epoch){
 if(document.hidden||revision!==epoch)return;
 const task=controller=new AbortController(),timeout=setTimeout(()=>task.abort(),2100);
 let delay=450;
 try{
  const path='events'+(cursor==null?'':'?after='+cursor+(receipt===null?'':'&seen='+receipt)+(pingReceipt===null?'':'&checked='+pingReceipt));
  const res=await fetch(path,{cache:'no-store',credentials:'omit',mode:'same-origin',redirect:'error',referrerPolicy:'no-referrer',signal:task.signal});
  if(!res.ok)throw Error();
  const data=await res.json();
  if(epoch!==revision||document.hidden)return;
  if(task.signal.aborted||!valid(data.cursor)||!Array.isArray(data.events)||typeof data.online!=='boolean'||typeof data.mqtt!=='boolean')throw Error();
  status(!data.mqtt?'broker':data.online?'online':'waiting');
  if(cursor!==null&&data.cursor>cursor&&data.mqtt){
   const clock=Date.parse(res.headers.get('Date'));
   accept(data,Number.isFinite(clock)?clock:Date.now());
  }
  cursor=data.cursor;
 }catch{
  if(epoch===revision){cursor=null;delay=1050;status('offline')}
 }finally{
  clearTimeout(timeout);
  if(epoch===revision&&!document.hidden)timer=setTimeout(()=>poll(epoch),delay);
 }
}
function reset(visible){
 revision++;clearTimeout(timer);controller?.abort();cursor=null;
 if(visible&&!document.hidden){status('connecting');poll(revision)}
 else closeCard(false);
}
document.addEventListener('visibilitychange',()=>reset(!document.hidden));
window.addEventListener('pagehide',()=>reset(false));
window.addEventListener('pageshow',e=>{if(e.persisted)reset(true)});
window.addEventListener('online',()=>reset(true));
window.addEventListener('offline',()=>{reset(false);status('offline')});
reset(true);

// This QR is generated only for the user at the Windows dashboard.
// Its fragment stays on the phone and is immediately removed from the URL.
const dialog=$('setupWatch'),field=$('watchCode');
function openSetup(){
 const data=location.hash.match(/^#watch=(hs-[0-9a-f]{32})$/);
 if(!data)return;
 history.replaceState(null,'',location.pathname);
 field.value=data[1];
 $('copyState').textContent='Kodu paylaşma. Kodu bilənlər bildirişləri oxuya və göndərə bilər.';
 if(!dialog.open)dialog.showModal();
}
$('copyCode').onclick=async()=>{
 const value=field.value;
 if(!value)return;
 let success=false;
 try{
  if(navigator.clipboard&&window.isSecureContext){
   await navigator.clipboard.writeText(value);success=true;
  }else{
   field.focus();field.select();field.setSelectionRange(0,value.length);
   success=document.execCommand('copy');
  }
 }catch{}
 $('copyState').textContent=success?'Kopyalandı. İndi ntfy-ni aç.':'Kodun üzərinə basıb saxla. Hamısını seç və kopyala.';
};
field.onclick=()=>{field.select();field.setSelectionRange(0,field.value.length)};
dialog.onclose=()=>{if(!dialog.open)field.value=''};
$('watchDone').onclick=()=>dialog.close();
window.addEventListener('hashchange',openSetup);
openSetup();
