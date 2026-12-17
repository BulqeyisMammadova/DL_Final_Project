import {connectFlash,backupFlash,programFlash,closeFlash} from './flash.js';
const ui=Object.fromEntries([...document.querySelectorAll('[id]')].map(e=>[e.id,e]));
const nav=[...document.querySelectorAll('nav span')];
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const hex=bytes=>Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
const sha=async bytes=>hex(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)));
const oldSHA='61e7128cce7d5ee6a25920b89573fab010fc1d0c567a637d0310b6f4f675023a';
const image=Uint8Array.from(atob("__FIRMWARE__"),c=>c.charCodeAt(0));
let port,session,busy=false,writing=false,backupHash='',stage=0;
function step(i,status,title,description,note,sense='ok'){
 stage=i;
 nav.forEach((el,j)=>{el.className=j<i?'done':j===i?'active':'';el.querySelector('b').textContent=j<i?'✓':j+1});
 ui.status.textContent=status;ui.status.className=sense;
 ui.title.textContent=title;ui.description.textContent=description;
 ui.note.textContent=note;ui.note.className=sense==='bad'?'warn':'';
 ui.detail.textContent=ui.password.value=ui.ssid.value=ui.invalid.textContent='';
 for(const id of ['bar','confirm','network','finish','back','main'])ui[id].hidden=true;
 ui.main.className='primary';
 ui.approve.checked=false;ui.approve.onchange=null;
}
function action(el,label,fn){
 el.hidden=false;el.disabled=false;el.textContent=label;
 el.onclick=()=>run(fn);
}
function guarded(label,check,fn){
 ui.confirm.hidden=false;ui.consent.textContent=check;
 action(ui.main,label,fn);ui.main.disabled=true;
 ui.approve.onchange=()=>{ui.main.disabled=!ui.approve.checked||busy};
}
async function dropSession(){
 const s=session;session=null;
 if(s)await closeFlash(s);
}
async function run(fn){
 if(busy)return;
 busy=true;
 ui.main.disabled=ui.back.disabled=ui.backlink.hidden=true;
 try{await fn()}
 catch(e){
  const flashError=writing;
  await dropSession().catch(()=>{});
  let msg=e.name==='AbortError'||e.name==='NotFoundError'?'Seçim ləğv edildi.':e.message;
  if(/failed to open serial|already open|access denied/i.test(msg))msg='COM portu açılmadı. Digər USB pəncərələrini bağla.';
  if(e.name==='SecurityError')msg='Chrome port və ya fayl icazəsi vermədi.';
  step(stage,'Diqqət',flashError?'Yazma tam təsdiqlənmədi':'Bu addım başa çatmadı',msg,
    flashError?'Ehtiyat nüsxəni saxla. Xəta mətnini paylaşa bilərsən, .bin faylını paylaşma.':
    'USB kabelini və portu yoxla. Wi-Fi ayarlarını yenidən daxil etmək üçün bu lövhəni seç.','bad');
  action(ui.main,'Portu yenidən seç',connect);
 }finally{busy=false;writing=false;ui.backlink.hidden=Boolean(session)||!ui.finish.hidden}
}
function progress(n,message){
 ui.bar.hidden=false;ui.bar.value=Math.max(0,Math.min(n,1));
 ui.detail.textContent=message+'   ·   '+Math.round(100*ui.bar.value)+'%';
}
function home(){
 step(0,'İlk quraşdırma','Mikrofonu USB ilə qoş','Arduino IDE-ni, qrafiki və əvvəlki W3 səhifəsini bağla. NodeMCU üçün CP2102 portunu seç. Səndə bu port əvvəllər COM6 idi.',
 'Əvvəlcə lövhədəki proqram yoxlanır. Yeni proqram lazımdırsa, ehtiyat nüsxədən və sənin təsdiqindən sonra yazılacaq. Wi-Fi qurulandan sonra lövhə ayrıca qidalanma ilə işləyəcək.','');
 action(ui.main,'COM portunu seç',connect);
}
async function disconnect(){await dropSession();port=null;home()}
const encoder=new TextEncoder();
async function serial(fn){
 let r,w,buffer='',opened=false;
 const decoder=new TextDecoder();
 async function read(re,ms){
  const stop=performance.now()+ms;
  for(;;){
   const nl=buffer.indexOf('\n');
   if(nl>=0){
    const line=buffer.slice(0,nl).trim();buffer=buffer.slice(nl+1);
    if(line.startsWith('HS_ERROR'))throw Error('Lövhə əməliyyatı təsdiqləmədi. 2,4 GHz şəbəkəni, adı və parolu yoxla.');
    const match=line.match(re);if(match)return match;
    continue;
   }
   if(buffer.length>1024)buffer=buffer.slice(-1024);
   const left=stop-performance.now();
   if(left<1)return null;
   let timer;
   try{
    const part=await Promise.race([r.read(),new Promise(resolve=>{timer=setTimeout(()=>resolve(null),left)})]);
    if(!part)return null;
    if(part.done)throw Error('USB bağlantısı kəsildi.');
    buffer+=decoder.decode(part.value,{stream:true});
   }finally{clearTimeout(timer)}
  }
 }
 async function write(line){
  const bytes=encoder.encode(line+'\n');
  try{await w.write(bytes)}finally{bytes.fill(0)}
 }
 try{
  await port.open({baudRate:921600,bufferSize:65536,flowControl:'none'});opened=true;
  await port.setSignals({dataTerminalReady:false,requestToSend:false}).catch(()=>{});
  await sleep(1450);
  w=port.writable.getWriter();
  for(let attempt=0;;attempt++){
   if(!port.readable)throw Error('USB bağlantısı kəsildi.');
   r=port.readable.getReader();
   try{
    await write('Q');
    if(!await read(/HS_IDLE$/,4000))throw Error('W4 cavabı alınmadı. Düzgün lövhə seçildiyini yoxla. Yaddaş dəyişməyib.');
    break;
   }catch(e){
    if(attempt>=2||!['FramingError','ParityError','BreakError','BufferOverrunError'].includes(e.name))throw e;
    r.releaseLock();r=null;buffer='';await sleep(130);
   }
  }
  await write('V');
  const info=await read(/^HS_W5 (READY|EMPTY)$/,1500);
  return await fn(info?.[1]??'W4',write,read);
 }finally{
  if(r){try{await r.cancel()}catch{}r.releaseLock()}
  if(w)w.releaseLock();
  if(opened&&(port.readable||port.writable))await port.close();
 }
}
async function connect(){
 port=await navigator.serial.requestPort({filters:[{usbVendorId:0x10c4}]});
 if(port.getInfo().usbVendorId!==0x10c4)throw Error('CP2102 portu seçilməyib.');
 step(0,'Port seçildi','Lövhə yoxlanır…','HomeSound proqramının versiyası yoxlanır.','USB-ni qoşulu saxla. Bu, bir neçə saniyə çəkə bilər.');
 if(await sha(image)!=='__IMAGE_SHA__')throw Error('Proqramın yoxlama kodu uyğun gəlmir.');
 const state=await serial(state=>state);
 if(state!=='W4')return network(state==='READY');
 step(1,'W4 tapıldı','Ehtiyat nüsxəni saxla','W4 proqramı hər açılışda USB əmri gözləyir. Avtomatik Wi-Fi üçün əvvəlcə cari 4 MB yaddaşı yeni fayla köçürək.',
 'Şəxsi qovluqda yeni fayl adını saxla. Nüsxə bir neçə dəqiqəyə hazır ola bilər. Əvvəlki ehtiyat nüsxələrini saxla.');
 action(ui.main,'Nüsxəni saxla',saveBackup);action(ui.back,'Portu burax',disconnect);
}
async function saveBackup(){
 if(!window.showSaveFilePicker)throw Error('Nüsxəni diskdə saxlamaq üçün Windows-da Google Chrome ilə aç.');
 const filename='HomeSound_W4_'+new Date().toISOString().replace(/\D/g,'').slice(0,14)+'.bin';
 const target=await window.showSaveFilePicker({suggestedName:filename});
 if((await target.getFile()).size!==0)throw Error('Mövcud faylın üstünə yazılmadı. Nüsxəyə yeni ad ver.');
 step(1,'Nüsxə çıxarılır','Yaddaş oxunur…','ESP8266EX və 4 MB yaddaş yoxlanır. Göstəricinin yavaş irəliləməsi normaldır.',
 'Bu pəncərəni açıq saxla. Kabeli ayırma və RST düyməsinə basma.');
 session=await connectFlash(port,(n,s)=>progress(.03*n,s));
 const bytes=await backupFlash(session,(n,s)=>progress(.03+.93*n,s));
 if(bytes.length!==4194304)throw Error('Yaddaş tam oxunmadı.');
 if(await sha(bytes.subarray(0,282560))!==oldSHA)throw Error('Yaddaşdakı proqram gözlənilən W4 versiyasına uyğun gəlmir. Heç nə yazılmadı.');
 progress(.98,'Nüsxə diskdə yoxlanır');
 backupHash=await sha(bytes);
 if((await target.getFile()).size!==0)throw Error('Seçilən fayl dəyişib. Nüsxə yazılmadı.');
 const sink=await target.createWritable();
 try{await sink.write(bytes);await sink.close()}catch(e){await sink.abort().catch(()=>{});throw e}
 const saved=await target.getFile();
 if(saved.size!==bytes.length||await sha(await saved.arrayBuffer())!==backupHash) throw Error('Diskdəki ehtiyat nüsxə təsdiqlənmədi.');
 step(2,'4 MB nüsxə yoxlanıldı','Wi-Fi proqramını yaz','W4 nüsxəsi saxlandı. '+saved.name+' faylını paylaşma.',
 'Wi-Fi proqramı lövhədəki W4-ü əvəz edəcək. W3 ilə USB səs sınağı da qalır. Naqilləri dəyişmə.');
 ui.detail.textContent='SHA-256 · '+backupHash;
 guarded('Proqramı yaz','Mənim 4 MB-lıq ESP8266 lövhəmdə W4 proqramını HomeSound Wi-Fi ilə əvəz etməyə razıyam.',flash);
 action(ui.back,'Yazmadan çıx',disconnect);
}
async function flash(){
 if(!ui.approve.checked||!session||!backupHash)throw Error('Yazma təsdiqlənməyib.');
 step(2,'Wi-Fi','Proqram yazılır…','Yazıldıqdan sonra lövhədəki proqram yoxlanacaq.','Kabeli ayırma, pəncərəni bağlama və RST düyməsinə basma.');
 ui.note.className='warn';writing=true;
 await programFlash(session,image,progress);
 await dropSession();writing=false;
 await sleep(1400);
 const state=await serial(state=>state);
 if(state==='W4')throw Error('Proqram yazıldı, lakin Wi-Fi versiyasının cavabı gəlmədi. RST düyməsinə bir dəfə bas və portu yenidən seç.');
 network(state==='READY');
}
function network(saved){
 step(3,saved?'Wi-Fi proqramı · Ayarlar var':'Wi-Fi proqramı hazırdır',saved?'Wi-Fi ayarlarını yenilə':'Ev Wi-Fi şəbəkəsinə qoş',
 'Kompüter və iPhone eyni ev şəbəkəsində olmalıdır. Lövhə üçün 2,4 GHz Wi-Fi adını və parolunu yaz.',
 'Wi-Fi adı və parolu yalnız USB ilə lövhəyə ötürülür və onun yaddaşında açıq saxlanılır. Kompüterdəki xidmət ayrıca qoşulma açarını saxlayır.'+(saved?' Yeniləsən, əvvəlki qoşulma açarı dəyişəcək.':''));
 ui.network.hidden=false;
 action(ui.main,'Wi-Fi-a qoş və saxla',pair);
 if(saved)action(ui.back,'Ayarları sil',forgetPrompt);
 else action(ui.back,'İmtina et',disconnect);
}
async function submit(endpoint,payload){
 try{
  const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',redirect:'error',signal:AbortSignal.timeout(6000),body:JSON.stringify(payload)});
  if(!res.ok||(await res.json()).ok!==true)throw Error();
 }catch(e){
  throw Error(endpoint==='pair'?'Lövhə qoşuldu, amma kompüter qoşulma açarını saxlaya bilmədi. BASLA.cmd-ni yenidən aç və eyni Wi-Fi ayarlarını təkrar daxil et.':'Lövhədə ayarlar silindi. Kompüterdə açarın silinməsi təsdiqlənmədi.');
 }
}
async function pair(){
 const ssid=encoder.encode(ui.ssid.value),password=encoder.encode(ui.password.value);
 if(ssid.length<1||ssid.length>32||password.length<8||password.length>63||ssid.includes(0)||password.includes(0)){
  ui.invalid.textContent='Wi-Fi adı 1–32, parol 8–63 bayt olmalıdır. Azərbaycan hərfləri bir neçə bayt tuta bilər.';
  ssid.fill(0);password.fill(0);ui.main.disabled=ui.back.disabled=false;return;
 }
 const key=crypto.getRandomValues(new Uint8Array(32));
 step(3,'Wi-Fi','Şəbəkəyə qoşulur…','USB-ni hələ çıxarma. Yoxlama təxminən 30 saniyə çəkə bilər.','Lövhənin Wi-Fi şəbəkəsinə qoşulmasını və ayarların saxlanmasını gözlə.');
 try{
  const ip=await serial(async (state,write,read)=>{
   if(state==='W4')throw Error('Wi-Fi proqramı cavab vermədi. Heç bir parol göndərilmədi.');
   await write('P '+hex(ssid)+' '+hex(password)+' '+hex(key));ssid.fill(0);password.fill(0);
   if(!await read(/^HS_JOIN$/,4000))throw Error('Qoşulma cavabı alınmadı. Şəbəkəni və portu yoxla.');
   const reply=await read(/^HS_SAVED ((?:\d{1,3}\.){3}\d{1,3})$/,35000);
   if(!reply)throw Error('Wi-Fi ayarlarının saxlanması təsdiqlənmədi. Şəbəkəni yoxla.');
   return reply[1];
  });
  await submit('pair',{key:hex(key)});
  step(4,'Wi-Fi qoşuldu · '+ip,'Ayarlar saxlandı','Artıq USB-ni kompüterdən çıxara bilərsən. Lövhəyə micro-USB girişindən adapter və ya enerji bankı ilə enerji ver.',
   'Əsas səhifəyə qayıt və Wi-Fi ilə dinləməni başlat. Gələn dəfə lövhə enerji alanda bu şəbəkəyə özü qoşulacaq.');
  ui.finish.hidden=false;
 }finally{ssid.fill(0);password.fill(0);key.fill(0)}
}
function forgetPrompt(){
 step(3,'Ayarların silinməsi','Şəbəkə məlumatlarını silmək istəyirsən?','Lövhədəki Wi-Fi adı, parol və qoşulma açarı silinəcək. Bu kompüterdəki qoşulma açarı da silinəcək.',
 'Proqram lövhədə qalır. Yenidən qoşulmaq üçün USB ilə şəbəkə ayarlarını daxil etməlisən.','bad');
 guarded('Ayarları sil','Bu lövhənin Wi-Fi məlumatlarını və qoşulma açarını silmək istəyirəm.',forget);
 ui.main.className='primary risk';action(ui.back,'İmtina et',()=>network(true));
}
async function forget(){
 if(!ui.approve.checked)throw Error('Silinmə təsdiqlənməyib.');
 step(3,'Wi-Fi','Ayarlar silinir…','Lövhədən təsdiq gözlənilir.','USB-ni qoşulu saxla.');
 await serial(async (state,write,read)=>{
  if(state!=='READY')throw Error('Ayarları olan Wi-Fi lövhəsi təsdiqlənmədi.');
  await write('F');
  if(!await read(/^HS_CLEAR$/,5000))throw Error('Ayarların silinməsi təsdiqlənmədi.');
 });
 await submit('forget',{});
 step(4,'Silindi','Wi-Fi ayarları silindi','USB portu sərbəstdir.','Şəbəkəyə yenidən qoşmaq üçün yeni ayarları daxil et.');
 action(ui.main,'Yeni şəbəkə seç',()=>network(false));ui.finish.hidden=false;
}
window.addEventListener('beforeunload',e=>{if(busy||session){e.preventDefault();e.returnValue=true}});
window.addEventListener('pagehide',()=>{ui.password.value=ui.ssid.value=''});
if(window.isSecureContext&&navigator.serial&&window.top===window.self&&location.hostname==='127.0.0.1')home();
else step(0,'Chrome lazımdır','Kompüterdə BASLA.cmd faylını aç','Açılan Chrome səhifəsindən Wi-Fi ayarlarına keç.','Bu səhifəyə yalnız kompüterdəki yerli ünvanla daxil olmaq olar.','bad');
