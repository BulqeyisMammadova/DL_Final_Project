import {KnockSequence} from './knock.js';
import {melPatch} from './front.js';
import {createModel} from './net/model.js';
// Only apply the correction when one distinct phase of the stream matches
// a repeated input to the W4 fixed-point DC filter. Do not infer a clock
// rate from a WAV header or silently decimate ordinary recordings.
function phase(x){
 const valid=[0,0,0,0],matches=[0,0,0,0];
 for(let k=1;k<x.length;k++){
  const v=x[k-1],u=x[k];
  if(Math.abs(v)+Math.abs(u)<16||Math.abs(v)>=32767||Math.abs(u)>=32767)continue;
  valid[k%4]++;
  if(Math.abs(u-v*255/256)<=1.05)matches[k%4]++;
 }
 const ratio=matches.map((n,i)=>valid[i]>=200?n/valid[i]:0),best=Math.max(...ratio),index=ratio.indexOf(best);
 return best>.94&&ratio.filter(r=>r>.6).length===1?index:-1;
}
const kernel=[];
for(let p=0;p<4;p++){
 const a=[];let tot=0;
 for(let j=-24;j<=24;j++){
  const x=(p*3%4)/4-j,q=Math.PI*x;
  const w=Math.abs(x)>24?0:(x===0?1:Math.sin(q)/q)*(.42+.5*Math.cos(q/24)+.08*Math.cos(q/12));
  a.push(w);tot+=w;
 }
 kernel.push(a.map(v=>v/tot));
}
function fix(x,p){
 const raw=new Int16Array(x.length*3/4),out=new Int16Array(x.length);
 for(let i=0,j=0;i<x.length;i++)if(i%4!==p)raw[j++]=x[i];
 for(let j=0;j<out.length;j++){
  const at=Math.floor(j*.75),w=kernel[j%4];let v=0;
  for(let n=-24;n<=24;n++){
    const idx=at+n;
    v+=w[n+24]*raw[idx<0?-idx:idx>=raw.length?2*raw.length-2-idx:idx];
  }
  out[j]=Math.max(-32768,Math.min(32767,Math.round(v)));
 }
 return out;
}
let model;
function makePatch(raw,use){
 const n=phase(raw);
 return {x:model.embed(melPatch(use&&n>=0?fix(raw,n):raw)),phase:n};
}
function classify(q){
 const scores=Array.from(model.predict(q.map(v=>v.x)));
 if(scores.length!==5||scores.some(s=>!Number.isFinite(s)))throw Error('Model nəticəsi düzgün alınmadı.');
 const candidate=scores.indexOf(Math.max(...scores));
 const minimum=candidate===2 ? 0.90 : (candidate===1||candidate===4) ? 0.70 : 0;
 const blocked=scores[candidate]<minimum;
 // Retain the raw scores for the meters. Never promote a runner-up.
 return {scores,label:blocked ? 0 : candidate,blocked:blocked ? candidate : 0,phase:q[2].phase};
}
let epoch=-1,idx=-1,context=[], knocks;
function examine(q,sequence,patch,use,final=false){
 const fresh=q.length ? patch.subarray(15600-7680) : patch;
 sequence.feed(fresh);
 if(final)sequence.finishAttack();
 const u=makePatch(patch,use);
 q.push(u);if(q.length>3)q.shift();
 return q.length===3 ? sequence.decide(classify(q)) : null;
}
self.onmessage=async ev=>{
 const m=ev.data;
 try{
  if(m.type==='init'){
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',m.data)),v=>v.toString(16).padStart(2,'0')).join('');
   if(hash!=='__MODELSHA__')throw Error('Model faylı tam deyil. HTML faylını yenidən endir.');
   model=await createModel(m.data);
   self.postMessage({type:'ready'});return;
  }
  if(m.type==='file'){
   const all=[],q=[], sequence=new KnockSequence(); let slots=0,corrected=0;
   for(let i=0;i+15600<=m.x.length;i+=7680){
    const result=examine(q,sequence,m.x.subarray(i,i+15600),m.fix,i+15600+80>m.x.length);
    slots++;if(q[q.length-1].phase>=0)corrected++;
    if(result)all.push({...result,at:(i+15600)/16000});
    if(slots%4===0)self.postMessage({type:'progress',epoch:m.epoch,n:slots});
   }
   // Include a final partial hop so that a late strike in a short WAV is heard.
   const end=Math.floor(m.x.length/80)*80, next=sequence.ms*16;
   if(end>next && end>=30960){
    sequence.feed(m.x.subarray(next,end));sequence.finishAttack();
    const tail=[30960,23280,15600].map(offset=>makePatch(m.x.subarray(end-offset,end-offset+15600),m.fix));
    all.push({...sequence.decide(classify(tail)),at:end/16000});
   }
   self.postMessage({type:'file',all,slots,corrected,epoch:m.epoch});return;
  }
  if(!knocks||epoch!==m.epoch||m.index!==idx+1){context=[];knocks=new KnockSequence()}
  epoch=m.epoch;idx=m.index;
  const start=performance.now();
  const result=examine(context,knocks,m.x,m.fix);
  self.postMessage({type:'live',epoch,index:idx,result,sourceTime:m.sourceTime,ms:performance.now()-start,clock:m.clock});
 }catch(e){self.postMessage({type:'error',epoch:m.epoch,message:e.message})}
}
