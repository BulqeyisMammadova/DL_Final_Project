// Motion geometry is local. The alert name is always live text outside this SVG.
window.HSMotion=(()=>{
 const themes={
  bell:['#ffcb68','#ff9609','#b24c02','#6a2a00'],
  alarm:['#ff807e','#ff393c','#b51129','#580a20'],
  door:['#81ceff','#3987fa','#2b4bbb','#132f83'],
  baby:['#eca8fb','#b681fc','#6934da','#392073']
 };
 function art(key,suffix='main'){
  const id='hs'+suffix, [a,b,c,d]=themes[key];
  const g=(name,colors,x=1,y=1)=>'<linearGradient id="'+id+name+'" x1="0" y1="0" x2="'+x+'" y2="'+y+'">'+colors.map((col,i)=>'<stop offset="'+i/(colors.length-1)+'" stop-color="'+col+'"/>').join('')+'</linearGradient>';
  const paint=n=>'url(#'+id+n+')';
  const light=paint('light'),body=paint('body'),edge=paint('edge'),shadow=paint('shadow'),pearl=paint('pearl'),gold=paint('gold');
  const defs=g('light',['#fff',a,b])+g('body',['#fff',a,b,c],.86,.78)+g('edge',[a,b,c,d],.45,.96)+g('shadow',[c,d])+g('pearl',['#fff','#eff9ff','#c6d5ed','#6c80a7'],.42,1)+g('gold',['#fff1ab','#ffd052','#ee8810','#b53207'])+g('metal',[c,b,a,'#fff',a,b,c],1,.22);
  let design='';
  if(key==='bell')design=`
   <g class="hs-waves" fill="none" stroke="${a}" stroke-linecap="round" stroke-width="7">
    <path d="M72 103q-18 16-19 40M248 103q18 16 19 40"/>
    <path class="hs-echo" opacity=".65" d="M52 81Q25 105 23 141M268 81q27 24 29 60"/></g>
   <g class="hs-ring">
    <circle cx="160" cy="80" r="21" fill="none" stroke="${edge}" stroke-width="12"/>
    <path d="M145 80a15 15 0 0 1 22-14" fill="none" stroke="${a}" stroke-width="4" stroke-linecap="round"/>
    <circle class="hs-clapper" cx="160" cy="218" r="26" fill="${body}" stroke="${c}" stroke-width="2"/>
    <path d="M75 204C75 190 96 192 96 154 C96 106 115 80 160 80 S224 106 224 154C224 192 245 190 245 204Z" fill="${edge}" transform="translate(0 7)"/>
    <path d="M76 204C76 190 96 192 96 154C96 106 116 80 160 80S224 106 224 154C224 192 244 190 244 204Z" fill="${body}"/>
    <path d="M117 146q2-36 30-45" stroke="#fff" stroke-opacity=".7" stroke-width="9" stroke-linecap="round" fill="none"/>
    <path d="M199 119c11 32-3 48 16 76" stroke="${c}" stroke-opacity=".4" stroke-width="11" stroke-linecap="round" fill="none"/>
    <rect x="68" y="196" width="184" height="27" rx="13.5" fill="${edge}"/>
    <rect x="68" y="193" width="184" height="24" rx="12" fill="${paint('metal')}"/>
    <rect x="79" y="195" width="160" height="5" rx="2.5" fill="white" opacity=".56"/>
   </g>`;
  if(key==='door')design=`
   <g transform="translate(0 3)"><rect x="82" y="46" width="156" height="218" rx="19" fill="${shadow}"/>
   <rect x="82" y="44" width="156" height="211" rx="17" fill="${pearl}"/>
   <rect x="93" y="55" width="134" height="204" rx="11" fill="${shadow}"/>
   <g class="hs-panel">
    <rect x="97" y="59" width="126" height="197" rx="8" fill="${body}"/>
    <rect x="111" y="74" width="98" height="77" rx="7" fill="${edge}" stroke="${a}" stroke-width="3"/>
    <rect x="117" y="80" width="86" height="65" rx="4" fill="${body}"/>
    <rect x="111" y="183" width="98" height="58" rx="7" fill="${edge}" stroke="${a}" stroke-width="3"/>
    <rect x="117" y="189" width="86" height="46" rx="4" fill="${body}"/>
    <circle cx="203" cy="168" r="11" fill="${shadow}"/><circle cx="203" cy="164" r="10" fill="${gold}"/>
    <path d="M180 164h23" stroke="${gold}" stroke-width="8" stroke-linecap="round"/>
   </g>
   <rect x="68" y="253" width="184" height="13" rx="6" fill="${pearl}"/></g>
   <g fill="none" stroke-width="5" stroke="white">
    <circle class="hs-hit" cx="149" cy="122" r="49"/><circle class="hs-hit second" cx="149" cy="122" r="49"/><circle class="hs-hit third" cx="149" cy="122" r="49"/>
   </g>
   <g class="hs-ticks" stroke="${a}" fill="none" stroke-width="7" stroke-linecap="round"><path d="M60 89L43 75M56 119H29M60 149l-17 14 M260 89l17-14M264 119h27M260 149l17 14"/></g>`;
  if(key==='alarm')design=`
   <g class="hs-rays" fill="none" stroke="${a}" stroke-linecap="round" stroke-width="8">
    <path d="M160 29V49M89 49l12 19M38 105l23 10M259 115l23-10M219 68l12-19"/>
   </g>
   <path d="M80 212L91 138Q98 81 160 81T229 138L240 212Z" fill="${body}"/>
   <path d="M90 208L101 140Q107 91 160 91T219 140L230 208Z" fill="${edge}"/>
   <g class="hs-beacon">
    <ellipse cx="160" cy="155" rx="43" ry="50" fill="${a}" opacity=".7"/>
    <ellipse cx="160" cy="152" rx="26" ry="36" fill="#ffe9ac"/>
    <path d="M157 131v27m0 12v1" stroke="${c}" stroke-linecap="round" stroke-width="9"/>
   </g>
   <path d="M105 173l6-39q4-22 26-30" fill="none" stroke="white" stroke-opacity=".66" stroke-width="9" stroke-linecap="round"/>
   <path d="M204 134l9 55" fill="none" stroke="#ffd4c4" stroke-width="7" stroke-linecap="round" opacity=".46"/>
   <rect x="67" y="201" width="186" height="40" rx="15" fill="${shadow}"/>
   <rect x="65" y="198" width="190" height="34" rx="15" fill="${pearl}"/>
   <rect x="77" y="207" width="166" height="16" rx="8" fill="${shadow}"/>
   <path d="M92 214h136" stroke="${b}" stroke-width="5" stroke-linecap="round"/>
   <path d="M141 214h38" stroke="#fff" stroke-width="5" stroke-linecap="round"/>`;
  if(key==='baby')design=`
   <g fill="none" stroke="${a}" stroke-width="5" stroke-linecap="round">
    <circle class="hs-bubble" cx="251" cy="150" r="10"/><circle class="hs-bubble second" cx="70" cy="188" r="7"/>
    <path class="hs-spark" d="M73 75v29M59 89h29M251 72v18m-9-9h18"/></g>
   <g class="hs-soothe"><g transform="rotate(-20 160 160)">
    <path d="M133 142V99C92 54 147 32 171 45S204 82 185 99V142Z" fill="${pearl}"/>
    <path d="M142 77Q139 62 160 60" fill="none" stroke="white" stroke-width="8" stroke-linecap="round"/>
    <path d="M160 112C229 77 272 142 229 179Q160 229 91 179C48 142 91 77 160 112Z" fill="${edge}"/>
    <path d="M160 106C229 71 272 136 229 173Q160 219 91 173C48 136 91 71 160 106Z" fill="${body}"/>
    <circle cx="107" cy="139" r="10" fill="${shadow}"/><circle cx="213" cy="139" r="10" fill="${shadow}"/>
    <g class="hs-loop"><circle cx="160" cy="208" r="47" fill="none" stroke="${edge}" stroke-width="22"/>
    <circle cx="160" cy="204" r="47" stroke="${pearl}" fill="none" stroke-width="15"/></g>
    <circle cx="160" cy="154" r="37" fill="${shadow}"/><circle cx="160" cy="149" r="34" fill="${light}"/>
    <path d="M160 165Q130 143 148 137Q155 134 160 141Q165 134 172 137Q190 143 160 165Z" fill="white"/></g></g>`;
  return `<svg class="hs-emblem" viewBox="0 0 320 320" fill="none" aria-hidden="true"><defs>${defs}</defs>${design}</svg>`;
 }
 return {art};
})();
