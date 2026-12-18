'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'pc/decision.js'),'utf8');
(async()=>{
 const {decide,scoreText}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
 for(const [id,score,live,validation] of [
   [1,.49999999,0,0],[1,.50,1,1],[1,.70,1,1],
   [2,.57,0,0],[2,.59999999,0,0],[2,.60,0,2],[2,.89999999,0,2],[2,.90,2,2],[2,.98,2,2],
   [3,.57,0,0],[3,.80,0,0],[3,.84999999,0,0],[3,.85,3,3],
   [4,.23,0,4],[4,.442,0,4],[4,.75,0,4],[4,.89999999,0,4],[4,.90,4,4],[4,.95,4,4]
 ]){
  const raw=Array(5).fill((1-score)/4);raw[id]=score;
  for(const [profile,label] of Object.entries({live,validation})){
   const result=decide(raw,profile);
   assert.equal(result.label,label);assert.equal(result.blocked,label?0:id);
   assert.equal(result.scores[id],score);
  }
 }
 for(const retired of ['free','plus','v32','unrecognised'])assert.throws(()=>decide([0,0,0,0,1],retired));
 assert.throws(()=>decide([0,0,0,0,NaN],'live'));
 assert.equal(decide([.60,.10,.10,.10,.10],'validation').label,0);
 assert.equal(decide([.35,.30,0,0,.35],'validation').label,0,'first maximum wins ties');
 assert.equal(decide([0,0,.52,0,.48],'validation').label,0,'a rejected winner never promotes the runner-up');
 assert.equal(scoreText(.49999999,1,'live'),'<50,0%');
 assert.equal(scoreText(.59999999,2,'validation'),'<60,0%');
 assert.equal(scoreText(.442,4,'live'),'44,2%');
 assert.equal(scoreText(.89999999,4,'live'),'<90,0%');
 assert.equal(scoreText(.90,4,'live'),'90,0%');
 assert.equal(scoreText(.84999999,3,'live'),'<85,0%');
 assert.equal(scoreText(.89999999,2,'live'),'<90,0%');
 assert.equal(scoreText(.57,4,'validation'),'57,0%');
 console.log('Balans+Fon live and validation threshold and display tests passed.');
 // Optional argument: Hədlər/predictions_robust_val.csv from NETICE_Modeller.zip
 if(process.argv[2]){
  const rows=fs.readFileSync(process.argv[2],'utf8').trim().split(/\r?\n/);
  assert.equal(rows.shift(),'file_id,split,true_id,pred_id,p_other,p_door_knock,p_doorbell,p_alarm,p_baby_cry');
  assert.equal(rows.length,2782);
  for(const row of rows){
   const parts=row.split(',');
   assert.equal(parts.length,9);
   assert.equal(decide(parts.slice(4).map(Number),'validation').label,+parts[3],parts[0]);
  }
  console.log('All '+rows.length+' archived Balans+Fon gate decisions match.');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
