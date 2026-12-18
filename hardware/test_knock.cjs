// Unit-level energy and decision inputs only. Never opens a port or writes a recording.
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const read=name=>fs.readFileSync(path.join(__dirname,'pc',name),'utf8');
const KnockSequence=vm.runInNewContext(read('knock.js').replace('export class','class')+'\nKnockSequence;');
const w=read('worker.js');
const examine=vm.runInNewContext(read('decision.js').replaceAll('export ','')+'\n'+w.slice(w.indexOf('function classify('),w.indexOf('self.onmessage='))+'\nexamine;',{
  makePatch:()=>({phase:-1,x:[]}),model:{predict:()=>[.01,.96,.01,.01,.01]}
});
function trial(attacks, seconds=7, steady=false, profile='live') {
  const raw=new Int16Array(seconds*16000);
  for(const ms of attacks)raw.fill(2000,ms*16,(ms+15)*16);
  if(steady)raw.fill(2000);
  const gate=new KnockSequence(),q=[],out=[];
  for(let i=0;i+15600<=raw.length;i+=7680){
    const decision=examine(q,gate,raw.subarray(i,i+15600),false,profile);
    assert.equal(gate.ms,(i+15600)/16,'overlap counted twice');
    if(decision?.label===1)out.push(decision.knock);
  }
  return out;
}
assert.equal(trial([]).length,0);
assert.equal(trial([],7,false,'validation').length,11,'validation mode passes every strong model vote before cooldown');
assert.equal(trial([],7,true).length,0);
assert.equal(trial([600]).length,0,'one impact, even under repeated strong votes');
assert.equal(trial([450,1050]).length,0,'two strikes are insufficient');
assert.equal(trial([300,450,650]).length,1,'a quick triple');
assert.equal(trial([250,700,1100,1550]).length,1,'four knocks make one event');
assert.equal(trial([100,1300,2605]).length,0,'five ms outside the window');
assert.equal(trial([100,550,2150]).length,0,'long interruption');
assert.equal(trial([400,500,800]).length,0,'echo inside 150 ms');
const edge=trial([100,1100,2600]);
assert.equal(edge.length,1);
assert.equal(edge[0].spanMs,2500);
assert.equal(edge[0].hits,3);
const rolling=trial([100,1500,2700,2900]);
assert.equal(rolling.length,1,'a rolling triple');
assert.equal(rolling[0].spanMs,1400);
assert.equal(trial(Array.from({length:60},(_,i)=>200*i),13).length,1,'continuous series');
assert.equal(trial([100,1100,2600,7000,8100,9500],12).length,2,'separate series');
const gate=new KnockSequence();
for(const label of [0,2,3,4])assert.equal(gate.decide({label}).label,label);
console.log('Passed echo, repeated vote, triple, four, 2.5 s window, pause and re-arm checks.');
