// Class order: other, door knock, doorbell, alarm, baby cry.
// Apply gates only to the ensemble winner. Live adds the household
// thresholds and checks for a knock sequence separately in the worker.
export const gates={
 validation:[0,.50,.60,.85,0],
 live:[0,.50,.90,.85,.90]
};
export function decide(scores,profile){
 if(!Object.hasOwn(gates,profile))throw Error('Rejim seçilməyib.');
 if(scores.length!==5||scores.some(s=>!Number.isFinite(s)))throw Error('Model nəticəsi düzgün alınmadı.');
 const candidate=scores.indexOf(Math.max(...scores));
 const blocked=scores[candidate]<gates[profile][candidate];
 return {scores,label:blocked?0:candidate,blocked:blocked?candidate:0};
}
export function scoreText(score,id,profile){
 const pct=n=>(100*n).toFixed(1).replace('.',',')+'%';
 const min=gates[profile][id];
 return score<min&&pct(score)===pct(min)?'<'+pct(min):pct(score);
}
