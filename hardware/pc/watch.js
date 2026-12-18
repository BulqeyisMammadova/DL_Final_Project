// Optional system notifications. This UI is available only at the loopback URL.
export function watchPanel(u) {
  let topic='',pending=false,loaded=false;
  const messages={
    off:'Söndürülüb',ready:'Aktivdir',queued:'Göndərilir…',
    accepted:'ntfy qəbul etdi',failed:'Göndərilmədi',limited:'Göndəriş limiti',expired:'Vaxt keçdi'
  };
  const names=['Sınaq','Qapı döyülür','Qapı zəngi çalır','Siqnal səslənir','Körpə ağlayır'];
  function explain(code) {
    const info={
      'NT-DNS':'Kompüter ntfy.sh ünvanını tapa bilmədi. Şəbəkə bağlantısını yoxla.',
      'NT-TIME':'ntfy vaxtında cavab vermədi.',
      'NT-CONNECT':'HomeSound ilə ntfy arasında əlaqə kəsildi və ya qurulmadı.',
      'NT-ACCESS':'Windows HomeSound-un ntfy ilə bağlantısına icazə vermədi.',
      'NT-CERT':'Sertifikat təsdiqlənmədi. Windows-da tarix və saatı yoxla. Sertifikat xəbərdarlığını keçmə.',
      'NT-TLS':'ntfy ilə təhlükəsiz bağlantı qurulmadı. Şəbəkənin giriş səhifəsini yoxla.',
      'NT-REPLY':'ntfy-dən gözlənilən cavab gəlmədi.',
      'NT-HTTP-400':'Sorğu qəbul edilmədi. “Yalnız mətn” seçərək bir dəfə sına.',
      'NT-HTTP-401':'Server giriş tələb edir. ntfy abunəsini yoxla.',
      'NT-HTTP-403':'Server sorğuya icazə vermədi. Şəbəkəni və ntfy kanal icazəsini yoxla.',
      'NT-HTTP-429':'Sorğu limiti dolub. Bir qədər gözlə.'
    };
    if(info[code])return code+' · '+info[code];
    if(/^NT-HTTP-5/.test(code))return code+' · Server müvəqqəti xəta verdi. Bir az sonra sına.';
    if(/^NT-HTTP-3/.test(code))return code+' · Yönləndirmə dayandırıldı. Wi-Fi giriş tələb edə bilər.';
    if(/^NT-HTTP-\d{3}$/.test(code))return code+' · Server gözlənilməyən cavab verdi.';
    return 'NT-LOCAL · HomeSound-da daxili xəta baş verdi. Proqramı yenidən aç.';
  }
  const menus=new Map();
  const signs=['','✊','♫','⏰','☹'],emoji=['','🚪','🔔','🚨','👶'];
  const samples=[2,1,3,4].map(id=>{
    const box=document.createElement('div'),b=document.createElement('button');
    box.className='wsSound';
    const preview=document.createElement('div'),line=document.createElement('strong'),body=document.createElement('span');
    preview.className='wsPreview';
    line.textContent=names[id];body.textContent='HomeSound';
    preview.append(line,body);
    box.dataset.sound=id;
    const select=document.createElement('select');
    select.setAttribute('aria-label',names[id]+' üçün işarə');
    select.id='wsPick'+id;
    for(const [v,name] of [['symbol',signs[id]+'  Simvol başlıqda'],
    ['symbol_body',signs[id]+'  Simvol mətndə'],['simple','Qısa başlıq'],['emoji',emoji[id]+'  Emoji başlıqda'],
    ['emoji_body',emoji[id]+'  Emoji mətndə'],['plain','Yalnız mətn']])select.add(new Option(name,v));
    menus.set(id,{line,body,select});
    select.onchange=()=>action('symbols');
    b.type='button';b.disabled=true;b.dataset.sample=id;
    b.textContent='Sınaq göndər';
    b.setAttribute('aria-label',names[id]+' üçün sınaq göndər');
    b.onclick=()=>action('test',id);
    box.append(preview,select,b);u.wsExamples.append(box);
    return b;
  });
  let layout=null;
  function setStatus(s,opts){
    if(!s||pending)return;
    if(opts?.choices && layout!==opts.choices.join(',')){
      layout=opts.choices.join(',');
      u.wsStyle.value=opts.style;
      for(const [id,{line,body,select}] of menus){
        line.textContent=opts.titles[id];
        body.textContent=opts.texts[id];
        select.value=opts.choices[id-1];
      }
      u.wsTest.textContent=opts.choices.every(c=>c==='simple'||c==='plain')?'Qapı zəngini sına':'Seçimi sına';
    }
    const warn=['failed','limited','expired'].includes(s.status);
    const uncertain=s.submitted&&s.status==='failed'&&!/^NT-HTTP-[34]/.test(s.issue);
    u.wsStatus.textContent=uncertain?'Təsdiq gəlmədi':(messages[s.status]||'Yoxlanılır');
    u.wsStatus.className=warn?'warn':s.enabled?'up':'';
    u.wsOutput.className=warn?'warn':'';
    u.wsEnable.hidden=s.enabled;
    u.wsConsent.hidden=s.enabled;
    u.wsDisable.hidden=!s.enabled;
    u.wsTest.hidden=!s.enabled;
    const sec=opts?.testWait||0, backoff=opts?.serverWait||0;
    const check=opts?.health, waiting=opts?.checking, wait=Math.max(opts?.checkWait||0,backoff);
    u.wsNet.hidden=u.wsHealth.hidden=!s.enabled;
    u.wsHealth.disabled=!s.enabled||waiting||wait>0;
    u.wsHealth.textContent=waiting?'Yoxlanılır…':wait?'ntfy-ni yoxla · '+wait+' s':'ntfy-ni yoxla';
    u.wsHealthOut.className=check==='ok'?'up':check?'warn':'';
    u.wsHealthOut.textContent=!s.enabled?'':waiting?'Kompüterdən ntfy bağlantısı yoxlanılır…':
      check==='ok'?'ntfy əlçatandır. Bu yoxlama bildiriş göndərmir.':
      check?explain(check):'Kompüterin ntfy ilə əlaqəsini bildiriş göndərmədən yoxla.';
    const lock=!s.enabled||sec>0||s.status==='queued';
    u.wsTest.disabled=u.wsProbe.disabled=lock;
    u.wsProbe.textContent=sec?'Növbəti sınaq · '+sec+' s':'İki sətri sına';
    for(const b of samples)b.disabled=lock;
    u.wsExampleNote.textContent=s.enabled?'Səsə görə işarə seç. Hər sınaq arasında 15 saniyə gözlə. Dəyişiklik iPhone və saatdakı eyni bildirişə aiddir.':'Sınaq göndərmək üçün bildirişləri aktivləşdir. Seçimlər bu kompüterdə saxlanır.';
    u.wsRotate.hidden=s.enabled;
    u.wsEnable.disabled=!(u.wsAgree.checked&&topic);
    u.wsOutput.textContent=({
      ready:check==='ok'?'İndi iPhone-u kilidlə və “İki sətri sına” düyməsinə bas.':
        'Bildirişlər aktivdir. Əvvəl “ntfy-ni yoxla” düyməsinə bas.',
      off:'Saat bildirişləri bağlıdır. Telefon animasiyası işləyir.',
      accepted:(names[s.label]||'Hadisə')+' · ntfy qəbul etdi. Saata çatdığını biləyində yoxla.',
      queued:'ntfy cavabı gözlənilir…',
      limited:backoff?'NT-HTTP-429 · ntfy sorğuları məhdudlaşdırdı. Ən azı '+backoff+' s gözlə.':
        'Sınaqlar arasında 15 saniyə fasilə var. Eyni səs üçün fasilə 5 saniyədir.',
      expired:'Köhnəlmiş bildiriş buraxıldı.',
      failed:explain(s.issue)+(uncertain?' Təkrar sınamazdan əvvəl iPhone-da ntfy-ni yoxla.':'')
    })[s.status]||'';
  }
  async function action(action,sample=0){
    if(pending)return;
    pending=true;u.wsActions.disabled=true;u.wsError.textContent='';
    if(action==='style'||action==='symbols')u.wsSave.textContent='';
    try {
      const msg=action==='enable'?{action,topic,consent:u.wsAgree.checked}:{action};
      if(action==='style')msg.style=u.wsStyle.value;
      if(action==='symbols')msg.choices=[1,2,3,4].map(i=>menus.get(i).select.value);
      if(action==='test'&&sample)msg.sample=sample;
      const r=await fetch('watch',{method:'POST',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify(msg),signal:AbortSignal.timeout(4000)});
      if(!r.ok)throw Error();
      const s=await r.json();
      if(s.topic){
        topic=s.topic;loaded=true;
        u.wsQr.src='watch.svg?'+Date.now();
        u.wsQr.hidden=false;u.wsTopic.textContent=topic;
        u.wsAgree.checked=false;
      }
      if(action==='style'||action==='symbols')u.wsSave.textContent='✓ Seçim saxlandı';
      if(action==='disable')u.wsAgree.checked=false;
      pending=false;setStatus(s,s);
    }catch{
      layout=null;
      u.wsError.textContent='Əməliyyat alınmadı. Terminalı yoxla və bölməni yenidən aç.';
    }finally{pending=false;u.wsActions.disabled=false}
  }
  u.wsPanel.addEventListener('toggle',()=>{
    if(u.wsPanel.open&&!loaded)action('prepare');
  });
  u.wsProbe.onclick=()=>action('probe');
  u.wsHealth.onclick=()=>action('health');
  u.wsStyle.onchange=()=>action('style');
  u.wsAgree.onchange=()=>{u.wsEnable.disabled=!(u.wsAgree.checked&&topic)};
  for(const [b,k] of [[u.wsEnable,'enable'],[u.wsDisable,'disable'],[u.wsTest,'test']])b.onclick=()=>action(k);
  u.wsRotate.onclick=()=>{
    if(confirm('Yeni kod hazırlansın? ntfy-də yeni koda abunə olmalı və köhnə abunəni özün silməlisən.'))action('rotate');
  };
  return setStatus;
}
