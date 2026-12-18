// Only the private desktop page may accept a Bark key.
export function watchPanel(u) {
  if(location.protocol!=='http:' || !['127.0.0.1','localhost','[::1]'].includes(location.hostname) || window.top!==window.self)
    return ()=>{};
  u.wsPanel.hidden=false;
  u.wsQr.src='watch.svg';
  let pending=false, connected=false, saved=false, enabled=false, canSave=false, layout=null, updated=0;
  const messages={
    off:'Söndürülüb',ready:'Aktivdir',queued:'Göndərilir…',accepted:'Bark qəbul etdi',
    failed:'Göndərilmədi',limited:'Göndəriş limiti',expired:'Vaxt bitdi'
  };
  const names=['','Qapı döyülür','Qapı zəngi çalır','Siqnal səslənir','Körpə ağlayır'];
  function explain(code) {
    const info={
      'BK-DNS':'Kompüter api.day.app ünvanını tapa bilmədi. İnternet bağlantısını yoxla.',
      'BK-TIME':'Bark vaxtında cavab vermədi.',
      'BK-CONNECT':'Bark ilə əlaqə qurulmadı və ya kəsildi. İnternet bağlantısını yoxla.',
      'BK-ACCESS':'Kompüter Bark ilə əlaqəyə icazə vermədi. Şəbəkə icazələrini yoxla.',
      'BK-CERT':'Sertifikat təsdiqlənmədi. Windows-da tarix və saatı yoxla.',
      'BK-TLS':'Bark ilə təhlükəsiz bağlantı qurulmadı.',
      'BK-REPLY':'Bark-dan gözlənilən cavab gəlmədi.',
      'BK-REJECTED':'Bark bildirişi qəbul etmədi. Tətbiqdəki açarı yoxla.',
      'BK-KEY':'Bark açarı keçərli deyil. Açarı tətbiqdən yenidən köçür.',
      'BK-HTTP-429':'Bark-ın sorğu limiti dolub. Bir qədər gözlə.'
    };
    if(Object.hasOwn(info,code))return code+' · '+info[code];
    if(/^BK-HTTP-4[0-9]{2}$/.test(code))return code+' · Bark sorğunu qəbul etmədi. Açarı yoxla.';
    if(/^BK-HTTP-[0-9]{3}$/.test(code))return code+' · Bark gözlənilməyən cavab verdi.';
    return 'BK-LOCAL · HomeSound-da xəta baş verdi. Proqramı yenidən aç.';
  }
  const menus=new Map();
  const signs=['','✊','♫','⏰','☹'],emoji=['','🚪','🔔','🚨','👶'];
  [2,1,3,4].forEach(id=>{
    const box=document.createElement('div');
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
    select.value='plain';
    menus.set(id,{line,body,select});
    select.onchange=()=>action('symbols');
    box.append(preview,select);u.wsExamples.append(box);
  });
  function showLast(last) {
    const stamp=last?.time;
    const label=names[last?.label];
    if(!label||!/^\d{2}:\d{2}:\d{2}$/.test(stamp)){
      u.wsLast.textContent='';
      return;
    }
    const result={
      accepted:'Bark qəbul etdi',uncertain:'Cavab alınmadı',no_upload:'Göndərilmədi',
      rejected:'Bark qəbul etmədi',expired:'Göndəriş vaxtı bitdi',limited:'Göndəriş limiti'
    }[last.stage]||'Nəticə məlum deyil';
    const duration=Number.isFinite(last.ms)?' · '+Math.round(last.ms)+' ms':'';
    const summary=stamp+' · '+label+' · '+result+duration;
    if(u.wsLast.textContent!==summary)u.wsLast.textContent=summary;
    u.wsLast.className=last.stage==='accepted'?'':'warn';
  }
  function reveal(show){
    u.wsKey.type=show?'text':'password';
    u.wsReveal.textContent=show?'Gizlət':'Göstər';
  }
  function resetEntry(){
    reveal(false);
    u.wsKey.value='';
    u.wsRemember.checked=u.wsAgree.checked=false;
    u.wsEnable.disabled=true;
  }
  function checkEntry(){
    u.wsEnable.disabled=enabled||!u.wsAgree.checked||!(saved||u.wsKey.value.trim());
  }
  // A poll started before a configuration change can return stale state.
  function setStatus(s,opts,started=Infinity){
    if(pending||started<updated)return;
    connected=typeof s?.enabled==='boolean';
    u.wsActions.disabled=!connected;
    if(!connected){
      u.wsStatus.textContent='Əlaqə kəsildi';
      u.wsStatus.className='warn';
      u.wsOutput.textContent='BASLA.cmd pəncərəsini yoxla.';
      return;
    }
    if(opts?.choices && layout!==opts.choices.join(',')){
      layout=opts.choices.join(',');
      u.wsStyle.value=opts.style;
      for(const [id,{line,body,select}] of menus){
        line.textContent=opts.titles[id];
        body.textContent=opts.texts[id];
        select.value=opts.choices[id-1];
      }
    }
    if(enabled!==s.enabled||saved!==(s.saved===true))resetEntry();
    enabled=s.enabled;
    saved=s.saved===true;
    canSave=s.canSave===true;
    u.wsSetup.hidden=enabled;
    u.wsPhone.hidden=!enabled;
    u.wsSaved.hidden=!saved;
    u.wsForget.textContent=enabled?'Bark-ı söndür və açarı sil':'Açarı sil';
    u.wsNewKey.hidden=saved;
    u.wsInstall.hidden=saved;
    u.wsRememberRow.hidden=!canSave;
    checkEntry();

    const last=opts?.lastSend;
    const warn=['failed','limited','expired'].includes(s.status);
    const uncertain=s.status==='failed'&&last?.stage==='uncertain';
    u.wsStatus.textContent=uncertain?'Təsdiq gəlmədi':(messages[s.status]||'Yoxlanılır…');
    u.wsStatus.className=warn?'warn':enabled?'up':'';
    u.wsOutput.className=warn?'warn':'';
    showLast(enabled&&last);
    const backoff=opts?.serverWait||0;
    const info={
      ready:'Mikrofon səsi tanıyanda bildiriş göndəriləcək. Safari-ni açıq saxlamaq lazım deyil.',
      accepted:'iPhone və saatda çatdırılma təsdiqi yoxdur.',
      queued:'Bildiriş Bark-a göndərilir…',
      limited:backoff?'Bark göndərişləri məhdudlaşdırdı. Qalan vaxt '+backoff+' s.':'Eyni səs üçün 5 saniyə fasilə var.',
      expired:'Göndəriş vaxtı bitdi. Köhnə bildiriş göndərilmədi.',
      failed:explain(s.issue)+(uncertain?' Bark-ın bildirişi qəbul edib-etmədiyi məlum deyil.':'')
    }[s.status]||'';
    if(u.wsOutput.textContent!==info)u.wsOutput.textContent=info;
  }
  async function action(action){
    if(pending||!connected||(action==='enable'&&u.wsEnable.disabled))return;
    pending=true;
    u.wsActions.disabled=true;
    u.wsError.textContent='';
    const visual=action==='style'||action==='symbols';
    if(visual)u.wsSave.textContent='';
    try {
      const msg={action};
      if(action==='enable'){
        msg.key=saved?'':u.wsKey.value.trim();
        msg.consent=u.wsAgree.checked;
        msg.remember=canSave&&!saved&&u.wsRemember.checked;
        u.wsKey.value='';
        reveal(false);
      }
      if(action==='style')msg.style=u.wsStyle.value;
      if(action==='symbols')msg.choices=[1,2,3,4].map(i=>menus.get(i).select.value);
      const r=await fetch('watch',{method:'POST',mode:'same-origin',cache:'no-store',redirect:'error',
        headers:{'Content-Type':'application/json'},body:JSON.stringify(msg),signal:AbortSignal.timeout(4000)});
      const state=await r.json();
      if(!r.ok||state.error){
        u.wsError.textContent=typeof state.error==='string'&&state.error?state.error:'Əməliyyat alınmadı. Yenidən cəhd et.';
        layout=null;
        return;
      }
      if(typeof state.enabled!=='boolean')throw Error();
      if(visual)u.wsSave.textContent='✓ Seçim saxlandı';
      else resetEntry();
      pending=false;
      setStatus(state,state);
    }catch{
      layout=null;
      u.wsError.textContent='HomeSound-dan cavab gəlmədi. BASLA.cmd pəncərəsini yoxla.';
    }finally{
      updated=performance.now();
      pending=false;
      u.wsActions.disabled=!connected;
      checkEntry();
    }
  }
  resetEntry();
  window.addEventListener('pagehide',resetEntry);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)reveal(false)});
  u.wsPanel.addEventListener('toggle',()=>{if(!u.wsPanel.open)reveal(false)});
  u.wsReveal.onclick=()=>reveal(u.wsKey.type==='password');
  u.wsStyle.onchange=()=>action('style');
  u.wsKey.oninput=()=>{u.wsError.textContent='';checkEntry()};
  u.wsAgree.onchange=checkEntry;
  u.wsKey.onkeydown=e=>{if(e.key==='Enter'&&!u.wsEnable.disabled)action('enable')};
  for(const [button,name] of [[u.wsEnable,'enable'],[u.wsDisable,'disable'],[u.wsForget,'forget']])
    button.onclick=()=>action(name);
  return setStatus;
}
