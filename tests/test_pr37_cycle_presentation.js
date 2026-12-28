/* Read-only presentation checks. Stub the DOM; no handlers, browser bootstrap or requests. */
'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/brain.js'),'utf8');
const start=source.indexOf('  function reportedPercent(value){');
const stop=source.indexOf('  function renderDecisionTimeline(t){', start);
const history=source.indexOf('  function renderStoredCycle(id)');
const historyEnd=source.indexOf('\n',history);
const escapeLine=source.split('\n').find(line=>line.startsWith('  const esc ='));
assert.ok(start>=0&&stop>start&&history>=0&&historyEnd>history&&escapeLine);
function view(cycle, historical=false){
  const nodes=new Map();
  const ctx={brain:{recent:[cycle]},currentCycle:null,renderTrace(){},stamp(){return 'test stamp';},
    renderDecisionTimeline(){return 'local HOLD';},
    $(id){if(!nodes.has(id))nodes.set(id,{innerHTML:'',disabled:false,classList:{remove(){}}});return nodes.get(id);}};
  vm.runInNewContext(escapeLine+'\n'+source.slice(start,stop)+source.slice(history,historyEnd)+
    (historical?'\nrenderStoredCycle(brain.recent[0].cycle_id);':'\nrenderCycle(brain.recent[0]);'),ctx,{timeout:1000});
  return nodes.get('cycle-output').innerHTML;
}
function fixture(overrides={}){
  return {cycle_id:'test-only-0001',goal:'test only',candidate_plan:[],trace:[],...overrides};
}
test('missing current-cycle confidence, approval requirement, and risk observations are not negative claims',()=>{
  const html=view(fixture());
  assert.match(html,/confidence unavailable/);
  assert.match(html,/approval required: UNKNOWN/);
  assert.match(html,/Risk observations unavailable/);
  assert.match(html,/executable: NO/);
});
test('explicit valid values are displayed as reported, never as authorization',()=>{
  const html=view(fixture({confidence:0,action:{requires_human_approval:false,status:'candidate_only'},risks:[]}));
  assert.match(html,/confidence 0%/);
  assert.match(html,/approval required: NO \(reported\)/);
  assert.match(html,/No explicit risk flags from this pass/);
  assert.match(html,/executable: NO/);
});
test('invalid confidence and nonboolean approval do not imply certainty',()=>{
  const html=view(fixture({confidence:'0.9',action:{requires_human_approval:'false'},risks:null}));
  assert.match(html,/confidence unavailable/);
  assert.match(html,/approval required: UNKNOWN/);
  assert.match(html,/Risk observations unavailable/);
});
test('historical confidence and prediction error distinguish missing from actual zero',()=>{
  const missing=view(fixture(),true);
  assert.match(missing,/confidence unavailable/);
  assert.match(missing,/model error unavailable/);
  const actual=view(fixture({confidence:0,world_context:{summary:{average_prediction_error:0}}}),true);
  assert.match(actual,/confidence 0%/);
  assert.match(actual,/model error 0%/);
});

test('world observation absence is not a zero or a no-mutation claim',()=>{
  const missing=view(fixture());
  assert.match(missing,/unavailable entities · unavailable relations · unavailable open predictions/);
  assert.match(missing,/average prediction error unavailable · mutated by cycle: UNKNOWN/);
  const explicit=view(fixture({world_context:{summary:{entities:0,relations:2,open_predictions:0,average_prediction_error:0.25}},world_state_mutated:false}));
  assert.match(explicit,/0 entities · 2 relations · 0 open predictions/);
  assert.match(explicit,/average prediction error 25% · mutated by cycle: NO/);
});
test('reported approval requirement is not executable authority',()=>{
  const html=view(fixture({action:{requires_human_approval:true,status:'candidate_only'},confidence:0.6,risks:['synthetic observation']}));
  assert.match(html,/approval required: YES \(reported\)/);
  assert.match(html,/executable: NO/);
  assert.match(html,/confidence 60%/);
  assert.match(html,/synthetic observation/);
});
