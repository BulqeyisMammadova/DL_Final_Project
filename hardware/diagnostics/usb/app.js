import {connectFlash, backupFlash, programFlash, closeFlash} from './flash.js';
import {record} from './audio.js';
const byId=id=>document.getElementById(id);
const ui=Object.fromEntries([...document.querySelectorAll('[id]')].map(e=>[e.id,e]));
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
const imageSHA="61e7128cce7d5ee6a25920b89573fab010fc1d0c567a637d0310b6f4f675023a";
const image=Uint8Array.from(atob("__FIRMWARE__"),c=>c.charCodeAt(0));
let port,session,busy=false,writing=false,backupHash='',url='',samples=[],stage=0;
const nav=[...document.querySelectorAll('nav span')];
function step(i,status,title,description,note,sense='ok'){
 stage=i;
 nav.forEach((el,j)=>{el.className=j<i?'done':j===i?'active':'';el.querySelector('b').textContent=j<i?'✓':j+1});
 ui.status.textContent=status;ui.status.className=sense;
 ui.title.textContent=title;ui.description.textContent=description;
 ui.note.textContent=note;ui.note.className=sense==='bad'?'warn':'';
 ui.detail.textContent='';
 for(const id of ['bar','confirm','settings','recording','play','back','main','save'])ui[id].hidden=true;
 ui.approve.checked=false;
}
function action(el,label,fn){
 el.hidden=false;el.disabled=false;el.textContent=label;
 el.onclick=()=>run(fn);
}
async function dropSession(){
 const s=session;session=null;
 if(s)await closeFlash(s);
}
async function run(fn){
 if(busy)return;
 busy=true;
 ui.main.disabled=ui.back.disabled=true;
 try {await fn()}
 catch(e){
  console.warn(e);
  const flashError=writing;
  await dropSession().catch(()=>{});
  const canceled=e.name==='AbortError'||e.name==='NotFoundError';
  let msg=canceled?'Seçim ləğv edildi.':e.message||String(e);
  if(/failed to open serial|already open|access denied/i.test(msg))msg='COM portu açılmadı. Arduino IDE və PowerShell-dəki qrafiki bağla.';
  if(e.name==='SecurityError'||e.name==='SecurityErrorDOMException')msg='Chrome icazə vermədi. Faylı əvvəlcə kompüterə endir və birbaşa Chrome-da aç.';
  step(stage,canceled?'Ləğv edildi':'Diqqət',flashError?'Yazma tam təsdiqlənmədi':'Bu addım başa çatmadı',msg,
    flashError?'Ehtiyat nüsxəni saxla. Lövhəyə yenidən yazmağa çalışma. Xəta mətnini paylaş, .bin faylını paylaşma.':
     'USB kabelini yoxla və başqa proqramların portu istifadə etmədiyinə əmin ol. Lövhənin RST düyməsinə bir dəfə basıb yenidən qoşula bilərsən.','bad');
  action(ui.main,'Portu yenidən seç',connect);
 }finally{busy=false;writing=false}
}
function progress(n,message){
 ui.bar.hidden=false;ui.bar.value=Math.max(0,Math.min(n,1));
 ui.detail.textContent=message+'   ·   '+Math.round(100*ui.bar.value)+'%';
}
function home(){
 step(0,'Qoşulmayıb','Mikrofonu USB ilə qoş','PowerShell-dəki qrafiki və Arduino IDE-ni bağla. USB kabelini qoşulu saxla. Aşağıdakı düyməyə basıb siyahıdan CP2102 (COM6) portunu seç.',
 'İlk addım lövhədə hansı proqramın işlədiyini yoxlayır. W4 yalnız ehtiyat nüsxəni saxladıqdan və özün təsdiqlədikdən sonra yazılır.','');
 action(ui.main,'COM portunu seç',connect);
}
async function disconnect(){await dropSession();port=null;home()}
async function probe(w4){
 let r,w,timer,buffer='';
 try{
  await port.open({baudRate:w4?921600:115200,bufferSize:32768,flowControl:'none'});
  await port.setSignals({dataTerminalReady:false,requestToSend:false}).catch(()=>{});
  if(w4){await sleep(1250);w=port.writable.getWriter()}
  const end=performance.now()+(w4?2600:2900);
  const decoder=new TextDecoder();
  while(performance.now()<end){
   if(!port.readable)throw Error('USB bağlantısı kəsildi.');
   if(!r){r=port.readable.getReader();if(w4)await w.write(new TextEncoder().encode('Q\n'))}
   try{
    const result=await Promise.race([r.read(),new Promise(res=>{timer=setTimeout(()=>res(null),Math.max(end-performance.now(),1))})]);
    if(!result||result.done)break;
    buffer=(buffer+decoder.decode(result.value,{stream:true})).slice(-16384);
    if(w4&&buffer.includes('HS_IDLE'))return true;
    if(!w4&&(buffer.match(/Sol_RMS:\d+\s+Sag_RMS:\d+\s+Sol_Pik:\d+\s+Sag_Pik:\d+\s/g)||[]).length>=2)return true;
   }catch(e){
    if(!['FramingError','ParityError','BreakError','BufferOverrunError'].includes(e.name))throw e;
    r.releaseLock();r=null;await sleep(80);
   }finally{clearTimeout(timer)}
  }
  return false;
 }finally{
  if(r){try{await r.cancel()}catch{}r.releaseLock()}
  if(w)w.releaseLock();
  if(port.readable||port.writable)await port.close();
 }
}
async function connect(){
 port=await navigator.serial.requestPort({filters:[{usbVendorId:0x10c4}]});
 if(port.getInfo().usbVendorId!==0x10c4) throw Error('Silicon Labs CP2102 portu seçilməyib.');
 step(0,'Port seçildi','Lövhə yoxlanır…','Əvvəlcə Plotter çıxışını, sonra lazım gələrsə W4 cavabını yoxlayırıq.','USB-ni qoşulu saxla. Bu, bir neçə saniyə çəkə bilər.');
 if(await sha(image)!==imageSHA)throw Error('W4 faylının yoxlama kodu uyğun gəlmir. Proqramı yazmaq olmaz.');
 if(await probe(false)){
  step(1,'Plotter tapıldı','Ehtiyat nüsxəni saxla','USB ilə səs yazmaq üçün lövhədəki Plotter proqramını W4 ilə əvəz etmək lazımdır. Əvvəl cari yaddaşın 4 MB-lıq nüsxəsi saxlanacaq. Yeni fayl adını saxla.','Nüsxənin çıxarılması bir neçə dəqiqə çəkə bilər. USB-ni çıxarma. Əvvəlki orijinal nüsxəyə toxunma.');
  action(ui.main,'Nüsxəni saxla',saveBackup);action(ui.back,'Portu burax',disconnect);
 }else if(await probe(true)){ready()}
 else throw Error('Plotter göstəriciləri və W4 cavabı tapılmadı. Seçilən portu yoxla. Proqram yazılmadı.');
}
async function saveBackup(){
 if(!window.showSaveFilePicker)throw Error('Nüsxəni diskdə saxlamaq üçün Windows-da Google Chrome ilə aç.');
 const filename='HomeSound_Plotter_'+new Date().toISOString().replace(/\D/g,'').slice(0,14)+'.bin';
 const target=await window.showSaveFilePicker({suggestedName:filename});
 if((await target.getFile()).size!==0)throw Error('Mövcud faylın üstünə yazılmadı. Nüsxəyə yeni ad ver.');
 step(1,'Nüsxə çıxarılır','Yaddaş oxunur…','ESP8266EX və 4 MB yaddaş yoxlanır. Göstəricinin yavaş irəliləməsi normaldır.',
 'Bu pəncərəni açıq saxla. Kabeli ayırma və RST düyməsinə basma.');
 session=await connectFlash(port,(n,s)=>progress(.03*n,s));
 const bytes=await backupFlash(session,(n,s)=>progress(.03+.93*n,s));
 if(bytes.length!==4194304)throw Error('Yaddaş tam oxunmadı.');
 progress(.98,'Nüsxə diskdə yoxlanır');
 backupHash=await sha(bytes);
 if((await target.getFile()).size!==0)throw Error('Seçilən fayl dəyişib. Nüsxə yazılmadı.');
 const sink=await target.createWritable();
 try{await sink.write(bytes);await sink.close()}catch(e){await sink.abort().catch(()=>{});throw e}
 const saved=await target.getFile();
 if(saved.size!==bytes.length||await sha(await saved.arrayBuffer())!==backupHash) throw Error('Diskdəki ehtiyat nüsxə təsdiqlənmədi.');
 step(2,'4 MB nüsxə yoxlanıldı','W4 proqramına keçid','Nüsxə saxlandı. '+saved.name+' faylını şəxsi qovluğunda saxla.',
 'Bu addım lövhədəki Plotter-i əvəz edəcək. Əvvəlki PowerShell qrafiki W4 rejimində işləməyəcək. Kompüterdəki layihə və GitHub dəyişməyəcək.');
 ui.detail.textContent='SHA-256 · '+backupHash;
 ui.confirm.hidden=false;
 action(ui.main,'W4-ü lövhəyə yaz',flash);ui.main.disabled=true;
 ui.approve.onchange=()=>{ui.main.disabled=!ui.approve.checked||busy};
 action(ui.back,'Yazmadan çıx',disconnect);
}
async function flash(){
 if(!ui.approve.checked||!session||!backupHash)throw Error('Yazma təsdiqlənməyib.');
 step(2,'W4','Proqram yazılır…','Yazıldıqdan sonra proqramın lövhədəki nüsxəsi yoxlanacaq.','Kabeli ayırma, pəncərəni bağlama və RST düyməsinə basma.');
 ui.note.className='warn';
 writing=true;
 await programFlash(session,image,progress);
 await dropSession();writing=false;
 await sleep(1300);
 ready();
}
function ready(){
 step(3,'W4 · USB','10 saniyəlik səs yaz','Yazı başlayanda bir cümlə de, iki dəfə əl çal və sonra sakit qal.','Səs yalnız INMP441-dən gəlir. Kompüterin öz mikrofonu istifadə edilmir.');
 ui.settings.hidden=false;action(ui.main,'Yazını başlat',capture);action(ui.back,'Portu burax',disconnect);
}
function paint(){
 const canvas=ui.scope,dpr=window.devicePixelRatio||1;
 const w=canvas.width=Math.round(canvas.clientWidth*dpr),h=canvas.height=Math.round(canvas.clientHeight*dpr);
 const g=canvas.getContext('2d');
 for(let i=1;i<10;i++){g.fillStyle='#254852';g.fillRect(w*i/10,0,dpr,h)}
 g.fillStyle='#4a686f';g.fillRect(0,h/2,w,1);
 const m=Math.max(800,...samples.map(s=>s.peak));
 for(let i=0;i<samples.length;i++){
  for(const k of ['peak','rms']){
   g.fillStyle=k==='peak'?'#388c8c':'#8df4d3';
   const v=samples[i][k]/m*h*.45;
   g.fillRect(i*w/500,h/2-v,Math.max(w/500,1),2*v+1);
  }
 }
}
function metric(items){
 ui.stats.replaceChildren();
 for(const [key,value] of Object.entries(items)){
  const div=document.createElement('div'),b=document.createElement('b');
  div.textContent=key;b.textContent=value;div.append(b);ui.stats.append(div);
 }
}
async function capture(){
 const gain=+ui.gain.value,slot=+ui.lane.value;
 ui.audio.pause();
 step(3,'W4 · USB','Mikrofon hazırlanır…','“Danış” yazısını gözlə.','Yazı yalnız USB ilə bu kompüterdə işlənir.');
 ui.recording.hidden=false;samples=[];paint();
 const {wav,stats:s}=await record(port,{gain,slot,onFrame:f=>{
  if(f.count===1){ui.title.textContent='İndi danış';ui.description.textContent='Bir cümlə de, iki dəfə əl çal və sonra sakit qal.'}
  samples.push(f);
  if(f.count===1||f.count%4===0){
   paint();progress(f.count/500,(f.count/50).toFixed(1)+' / 10 s');
   metric({'Paket':f.count,'İtki':f.lost,'Pik':f.peak,'Kanal':f.lane});
  }
 }});
 if(url)URL.revokeObjectURL(url);
 url=URL.createObjectURL(wav);
 const flags=[];
 if(s.peak<16||s.zero>400)flags.push('Siqnal zəifdir. Ayrı kanalları sına.');
 if(s.clipped>1600)flags.push('Səs kəsilə bilər. Gücləndirməni 2-yə endir.');
 if(Math.abs(s.deliveredHz-16000)>800||s.lost||s.invalid||s.repeated)flags.push('Ötürmə sürətində və ya paketlərdə problem ola bilər.');
 step(3,'WAV · 16 kHz · mono','Yazını dinlə','Oynat düyməsini bas. Sözlər aydın eşidilirmi? Danışıq sürətin normaldırmı?',flags.join(' ')||'Səsin aydınlığına dinləyərək qərar ver. Faylı saxlamaq üçün WAV-ı saxla düyməsinə bas.',flags.length?'bad':'ok');
 ui.recording.hidden=ui.settings.hidden=ui.play.hidden=ui.save.hidden=false;
 paint();metric({'Paket':s.frames,'İtki':s.lost,'Sürət':Math.round(s.deliveredHz)+' Hz','Kanal':s.lane});
 ui.detail.textContent='Pik '+s.peak+'  ·  Kəsilmiş nümunə '+s.clipped+'  ·  Sıfır paket '+s.zero+'  ·  Vaxt xəbərdarlığı '+s.timingWarnings;
 ui.audio.src=ui.save.href=url;ui.save.download='HomeSound_'+Date.now()+'.wav';
 action(ui.main,'Yenidən yaz',capture);action(ui.back,'Portu burax',disconnect);
}
window.addEventListener('beforeunload',e=>{if(busy||session){e.preventDefault();e.returnValue=true}});
window.addEventListener('resize',()=>{if(!ui.recording.hidden)paint()});
if(window.isSecureContext&&navigator.serial&&window.top===window.self)home();
else step(0,'Chrome lazımdır','Faylı kompüterə endir','Faylı birbaşa kompüterdəki Google Chrome ilə aç.','Önizləmədə USB-yə çıxış olmaya bilər.','bad');
