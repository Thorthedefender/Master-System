'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const {test} = require('node:test');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/calendar.js'),'utf8');
const localWrites=['create_calendar','create_event','register_candidate','review_candidate','review_ingest_candidate','record_reminder','record_dependency'];
function catalog(){return {schema:'MSC-CALENDAR-CAPABILITIES-1.0',grant_verified:false,automatic_external_actions:false,operations:[
 ...['view_calendar_state','view_person_timeline'].map(id=>({id,status:'implemented',authority:'existing_read_boundary'})),
 ...localWrites.map(id=>({id,status:'implemented',authority:'existing_owner_review_boundary'})),
 ...['external_calendar_sync','send_invitations','deliver_external_reminders'].map(id=>({id,status:'unavailable',authority:'none'}))
]};}
function snapshot(inventory){return {ok:true,person_id:null,summary:{calendars:0,events:0,pending_candidates:0},calendars:[],events:[],candidates:[],capability_inventory:inventory};}
async function app(inventory){
 const nodes=new Map();const calls=[];let state=snapshot(inventory);
 const node=id=>{if(!nodes.has(id))nodes.set(id,{value:'',textContent:'',innerHTML:'',disabled:false,selectedOptions:[]});return nodes.get(id)};
 const context={document:{getElementById:node,querySelectorAll:()=>[]},fetch:async (url,opts)=>{
   calls.push([url,opts?.method||'GET']);
   if(opts?.method==='POST')throw Error('Synthetic fixture: POST not permitted');
   if(url==='/api/identity/state')return {ok:true,json:async()=>({ok:true,people:[]})};
   if(url.startsWith('/api/calendar/state'))return {ok:true,json:async()=>state};
   throw Error('Unexpected fixture request');
 }};
 vm.runInNewContext(source,context);
 await new Promise(resolve=>setImmediate(resolve));
 return {node,calls,setState(v){state=v}};
}
test('current exact inventory displays local and unavailable external operations',async()=>{
 const a=await app(catalog());
 assert.equal(a.node('calendar-add').disabled,false);
 assert.equal(a.node('event-add').disabled,false);
 assert.match(a.node('calendar-capabilities').textContent,/Unavailable: external calendar sync/);
 assert.equal(a.node('m-events').textContent,0);
 assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
});
for(const [title,mutate] of [
 ['missing inventory',()=>undefined],
 ['unsupported schema',x=>({...x,schema:'unknown'})],
 ['duplicate operation',x=>({...x,operations:x.operations.map((r,i)=>i===1?x.operations[0]:r)})],
 ['false authority assertion',x=>({...x,grant_verified:true})],
 ['external action incorrectly advertised',x=>({...x,operations:x.operations.map(r=>r.id==='external_calendar_sync'?{...r,status:'implemented'}:r)})]
]){
 test(title+' holds direct write requests',async()=>{
   const a=await app(mutate(catalog()));
   assert.equal(a.node('calendar-add').disabled,true);
   assert.equal(a.node('event-add').disabled,true);
   a.node('calendar-person').value='fixture';
   a.node('calendar-name').value='Training';
   a.node('calendar-timezone').value='UTC';
   await a.node('calendar-add').onclick();
   await a.node('event-add').onclick();
   assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
   assert.match(a.node('calendar-result').textContent,/no request sent/);
   assert.match(a.node('event-result').textContent,/no request sent/);
   assert.equal(a.node('m-events').textContent,0);
 });
}
test('refresh clears previous inventory and refuses writes before new response',async()=>{
 const a=await app(catalog());
 a.setState(snapshot(undefined));
 const refreshing=a.node('refresh').onclick();
 assert.equal(a.node('calendar-add').disabled,true);
 await a.node('calendar-add').onclick();
 await refreshing;
 assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
 assert.equal(a.node('calendar-add').disabled,true);
});
test('real store fixture inventory renders through the exact Calendar Node entrypoint',async()=>{
 const state=process.env.MSC_TEST_CALENDAR_STATE;
 // The actual native-store payload is supplied by the scoped fixture command.
 // An ordinary standalone JS run uses only the equivalent synthetic contract.
 const inventory=state ? JSON.parse(state).capability_inventory : catalog();
 const a=await app(inventory);
 assert.equal(a.node('calendar-add').disabled,false);
 assert.match(a.node('calendar-capabilities').textContent,/external calendar sync/);
 assert.equal(a.calls.filter(c=>c[1]==='POST').length,0);
});
