'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const check=require('../apps/master-system/web/assets/learning-evidence-summary.js');
const success=[];
const test=(name,f)=>{f();success.push(name);};
const row=(id,confidence)=>({observation_id:id,confidence});
function fixture(){
  const observations=[row('p1',0),row('p2',.5)],trainingObservations=[row('t1',1)];
  return {summary:{sources:4,approved:2,pending:3,training_pending:1},observations,
    observationInventory:{total:3,observations},trainingObservations,
    trainingInventory:{total:1,observations:trainingObservations}};
}
function dom(){
  const elements=new Map();
  return {getElementById(id){if(!elements.has(id))elements.set(id,{textContent:''});return elements.get(id);},elements};
}
test('missing summary and receipts are not zero',()=>{
 const d=dom();check.render(d,{});
 for(const id of ['m-sources','m-pending','m-approved','m-training','quality-missing-confidence'])
  assert.equal(d.getElementById(id).textContent,'Unknown');
});
test('confirmed empty receipt is zero',()=>{
 const empty={summary:{sources:0,approved:0,pending:0,training_pending:0},observations:[],
 observationInventory:{total:0,observations:[]},trainingObservations:[],trainingInventory:{total:0,observations:[]}};
 const p=check.projection(empty);
 assert.equal(p.pending,0);assert.equal(p.training,0);assert.equal(p.pendingWindow.missingConfidence,0);
});
test('returned sample separate from declared total',()=>{
 const p=check.projection(fixture());
 assert.equal(p.pending,3);assert.equal(p.pendingWindow.returned,2);
 assert.equal(p.trainingWindow.returned,1);assert.equal(p.pendingWindow.missingConfidence,0);
});
test('unknown and nonnumeric counters never coerce',()=>{
 for(const value of ['3',true,-1,NaN,Infinity,3.5,Number.MAX_SAFE_INTEGER+1]){
  const s=fixture();s.summary.approved=value;s.summary.pending=value;
  const p=check.projection(s);assert.equal(p.approved,null);assert.equal(p.pending,null);
 }
});
test('conflicting aggregate remains unknown while sample stays labeled',()=>{
 const s=fixture();s.summary.pending=9;
 const p=check.projection(s);
 assert.equal(p.pending,null);assert.equal(p.pendingWindow.returned,2);
});
test('missing summary may use valid returned receipt only',()=>{
 const s=fixture();delete s.summary.pending;
 assert.equal(check.projection(s).pending,3);
 delete s.observationInventory.observations;
 assert.equal(check.projection(s).pending,null);
});
test('missing or invalid confidence is counted without private echo',()=>{
 const s=fixture();
 s.observations=[row('p1',null),row('p2','private-marker'),row('p3',0)];
 s.observationInventory.observations=s.observations;
 const d=dom();check.render(d,s);
 assert.equal(d.getElementById('quality-missing-confidence').textContent,'2');
 assert.ok(!JSON.stringify([...d.elements.values()]).includes('private-marker'));
});
test('invalid sample identity or count held',()=>{
 for(const rows of [[row('p1',0),row('p1',.1)],[{}],[row('p1',0),row('p2',0),row('p3',0),row('p4',0)]]){
  const s=fixture();s.observations=rows;
  assert.equal(check.projection(s).pendingWindow.returned,null);
 }
});
test('latest page is a subset of accumulated rows',()=>{
 const s=fixture();s.observations.push(row('p3',.4));s.observationInventory.observations=[row('p3',.4)];
 assert.equal(check.projection(s).pendingWindow.returned,3);
 s.observationInventory.observations=[row('different',0)];
 assert.equal(check.projection(s).pendingWindow.returned,null);
});
test('large returned window is held',()=>{
 const s=fixture();s.observations=Array.from({length:1001},(_,i)=>row(String(i),0));
 s.observationInventory={total:1001,observations:s.observations};s.summary.pending=1001;
 assert.equal(check.projection(s).pending,null);
});
test('effect and error-band proof not invented; hold clears current metrics',()=>{
 const s=fixture();s.summary.effects=1;s.summary.error_band='private-marker';
 const d=dom();check.render(d,s);
 assert.match(d.getElementById('quality-effects').textContent,/Unknown/);
 assert.match(d.getElementById('quality-error-bands').textContent,/Unknown/);
 assert.match(d.getElementById('quality-freshness').textContent,/not verified/);
 check.hold(d);assert.equal(d.getElementById('m-pending').textContent,'Unknown');
 assert.match(d.getElementById('quality-freshness').textContent,/No current/);
});
test('actual page imports renderer before client; refresh and error use hold',()=>{
 const base=path.join(__dirname,'../apps/master-system/web');
 const html=fs.readFileSync(path.join(base,'routes/master/learning/index.html'),'utf8');
 const js=fs.readFileSync(path.join(base,'assets/learning.js'),'utf8');
 const a=html.indexOf('/assets/learning-evidence-summary.js'),b=html.indexOf('/assets/learning.js');
 assert.ok(a>=0&&b>a);
 for(const id of ['quality-candidate-window','quality-training-window','quality-missing-confidence',
 'quality-training-confidence','quality-effects','quality-error-bands','quality-freshness'])
 assert.ok(html.includes('id="'+id+'"'));
 assert.ok(js.includes('MSCLearningEvidence.render(document,state)'));
 assert.ok(js.includes("MSCLearningEvidence.hold(document);"));
 assert.ok(!js.includes('s.pending??state.observationInventory?.total??0'));
});
console.log(success.length+' read-only quality display checks passed.');
