'use strict';
// Run the production decision code on boundary scores. No audio or hardware.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const text = fs.readFileSync(path.join(__dirname, 'pc/worker.js'), 'utf8');
const decide = vm.runInNewContext('(model,q) => {'+
  text.slice(text.indexOf('function classify('), text.indexOf('let epoch='))+
  'return classify(q)}');
for (const [id,score,expected] of [[2,.57,0],[2,.89999999,0],[2,.90,2],[2,.98,2],
    [1,.69,0],[1,.70,1],[3,.57,3],[4,.57,0],[4,.69999999,0],[4,.70,4],[4,.95,4]]) {
  const raw=[0,0,0,0,0];
  raw[id]=score;
  raw[id===2||id===4?3:0]=1-score;
  const decision=decide({predict:()=>raw}, [{},{},{phase:-1}]);
  assert.equal(decision.label,expected);
  assert.equal(decision.blocked,expected ? 0 : id);
  assert.equal(decision.scores[id],score);
}
const app = fs.readFileSync(path.join(__dirname, 'pc/app.js'), 'utf8');
const display = vm.runInNewContext('(() => {'+
  app.slice(app.indexOf('const pct='), app.indexOf('const meters='))+
  'return scoreText})()');
assert.equal(display(.69999999,4),'<70,0%');
assert.equal(display(.70,4),'70,0%');
assert.equal(display(.89999999,2),'<90,0%');
assert.equal(display(.57,3),'57,0%');
console.log('Passed raw score, threshold, runner-up and other class checks.');
