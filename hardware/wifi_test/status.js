const netHint = document.querySelector('#wifiStatus');
async function checkWifi(){
 let msg='Yerli proqramla əlaqə kəsildi. BASLA.cmd faylını yenidən aç.', found=false;
 try{
 const res=await fetch('wifi',{cache:'no-store',signal:AbortSignal.timeout(3000)});
 if(!res.ok)throw Error();
 const x=await res.json();found=!!x.board;
 msg=found?'✓ ESP Wi-Fi ilə görünür · '+x.board+' · USB portunu seçməyə ehtiyac yoxdur.':x.paired?'ESP-dən Wi-Fi siqnalı gözlənilir…':'Wi-Fi cütləşməsi üçün əvvəl USB portunu seç.';
 }catch{}
 if(netHint.textContent!==msg)netHint.textContent=msg;
 netHint.style.background=found?'#d6f6e4':'white';
 netHint.style.color=found?'#045e42':'#344e5c';
 setTimeout(checkWifi,1200);
}
checkWifi();
