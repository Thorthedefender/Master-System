const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/calendar.js'),'utf8');
const cut=source.indexOf("  $('refresh').onclick=refresh;");
const fixture=source.slice(0,cut)+"  globalThis.fixture={addCalendar,addEvent,state};\n})();";
const inventory={schema:'MSC-CALENDAR-CAPABILITIES-1.0',grant_verified:false,automatic_external_actions:false,operations:[
 ...['create_calendar','create_event','register_candidate','review_candidate','review_ingest_candidate','record_reminder','record_dependency'].map(id=>({id,status:'implemented',authority:'existing_owner_review_boundary'})),
 ...['view_calendar_state','view_person_timeline'].map(id=>({id,status:'implemented',authority:'existing_read_boundary'})),
 ...['external_calendar_sync','send_invitations','deliver_external_reminders'].map(id=>({id,status:'unavailable',authority:'none'}))]};
function make(){
 const nodes=new Map(),posts=[];
 const get=id=>{if(!nodes.has(id))nodes.set(id,{value:'',innerHTML:'',textContent:'',className:'',disabled:false,checked:false,selectedOptions:[]});return nodes.get(id);};
 const cal={calendar_id:'fixture-cal',person_id:'fixture',timezone:'UTC',name:'Fixture',status:'active'};
 const people=[{person_id:'fixture',display_name:'Fixture'}];
 const data={ok:true,person_id:'fixture',summary:{calendars:1,events:0,pending_candidates:0},calendars:[cal],candidates:[],events:[],capability_inventory:inventory};
 const ctx={document:{getElementById:get,querySelectorAll:()=>[]},fetch:(url,opts)=>{
  if(opts.method==='POST')return new Promise(resolve=>posts.push({url,body:JSON.parse(opts.body),resolve}));
  return Promise.resolve({ok:true,json:async()=>url==='/api/identity/state'?{ok:true,people}:data});
 }};
 vm.runInNewContext(fixture,ctx);Object.assign(ctx.fixture.state,{personId:'fixture',people,calendar:data});
 get('event-calendar').value='fixture-cal';get('event-calendar').selectedOptions=[{dataset:{person:'fixture',timezone:'UTC'}}];
 get('event-title').value='Synthetic event';get('event-start').value='2027-01-15T12:00';get('event-timezone').value='UTC';get('event-kind').value='event';
 get('calendar-person').value='fixture';get('calendar-name').value='Synthetic';get('calendar-timezone').value='UTC';
 return {get,posts,...ctx.fixture};
}
function reply(p,overrides={}){
 const b=p.body;
 p.resolve({ok:true,json:async()=>({ok:true,event:{event_id:'receipt',calendar_id:b.calendar_id,person_id:b.person_id,status:'confirmed',...overrides}})});
}
test('stale and wrong-scope event choices never submit',async()=>{
 for(const variant of ['missing','foreign','closed','stale']){
  const f=make();
  if(variant==='missing')f.get('event-calendar').value='other';
  if(variant==='foreign')f.get('event-calendar').selectedOptions[0].dataset.person='other';
  if(variant==='closed')f.state.calendar.calendars[0].status='closed';
  if(variant==='stale')f.state.personId='other';
  const p=f.addEvent();for(const post of f.posts)reply(post);await p;assert.equal(f.posts.length,0,variant);
 }
});
test('invalid dates, timezone and reversed wall time do not submit',async()=>{
 for(const variant of ['date','time','zone','order']){
  const f=make();
  if(variant==='date')f.get('event-start').value='2027-02-30T12:00';
  if(variant==='time')f.get('event-start').value='2027-01-15T25:00';
  if(variant==='zone')f.get('event-timezone').value='Unknown/Zone';
  if(variant==='order')f.get('event-end').value='2027-01-15T11:00';
  const p=f.addEvent();for(const post of f.posts)reply(post);await p;assert.equal(f.posts.length,0,variant);
 }
});
test('explicit all-day date reaches the existing event request without invented time',async()=>{
 const f=make();f.get('event-all-day').checked=true;f.get('event-start').value='2027-01-15';f.get('event-end').value='2027-01-16';
 const p=f.addEvent();assert.equal(f.posts.length,1);reply(f.posts[0]);await p;
 assert.equal(f.posts[0].body.all_day,true);
 assert.equal(f.posts[0].body.start_at,'2027-01-15');assert.equal(f.posts[0].body.end_at,'2027-01-16');
});
test('duplicate manual submit shares only one in-flight request',async()=>{
 const f=make();const a=f.addEvent(),b=f.addEvent();for(const p of f.posts)reply(p);
 await Promise.all([a,b]);assert.equal(f.posts.length,1);
});
test('mismatched event receipt is not shown as confirmed',async()=>{
 const f=make(),p=f.addEvent();reply(f.posts[0],{person_id:'other-fixture'});await p;
 assert.match(f.get('event-result').textContent,/not confirmed/i);
 assert.equal(f.state.calendar,null);
});
test('calendar creation requires a current selected person',async()=>{
 const f=make();f.get('calendar-person').value='other-fixture';
 const p=f.addCalendar();for(const post of f.posts)post.resolve({ok:true,json:async()=>({ok:true,calendar:{calendar_id:'other',person_id:'other-fixture',name:'Synthetic'}})});
 await p;assert.equal(f.posts.length,0);
});
test('manual date and calendar controls have associated labels and status feedback',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/calendar/index.html'),'utf8');
 for(const id of ['calendar-person','calendar-name','calendar-timezone','event-calendar','event-title','event-kind','event-start','event-end','event-location','event-timezone','event-all-day'])
    assert.match(html,new RegExp('for="'+id+'"'));
 assert.match(html,/id="event-result"[^>]*aria-live="polite"/);
});
test('same wall time at different input precision is not falsely reversed',async()=>{
 const f=make();f.get('event-start').value='2027-01-15T12:00:00';f.get('event-end').value='2027-01-15T12:00';
 const pending=f.addEvent();assert.equal(f.posts.length,1);reply(f.posts[0]);await pending;
});
test('oversized title or undefined event kind is held before submission',async()=>{
 for(const variant of ['title','kind']){
   const f=make();if(variant==='title')f.get('event-title').value='x'.repeat(501);else f.get('event-kind').value='unknown';
   const pending=f.addEvent();for(const p of f.posts)reply(p);await pending;assert.equal(f.posts.length,0);
 }
});
test('valid selected calendar creation confirms matching receipt only',async()=>{
 const f=make(),pending=f.addCalendar();assert.equal(f.posts.length,1);
 const b=f.posts[0].body;f.posts[0].resolve({ok:true,json:async()=>({ok:true,calendar:{calendar_id:'new-cal',person_id:b.person_id,name:b.name,timezone:b.timezone}})});
 await pending;assert.match(f.get('calendar-result').textContent,/Created Synthetic/);
});
test('late event receipt cannot relabel or clear a newer scope form',async()=>{
 const f=make(),pending=f.addEvent();f.state.personId='new-fixture';
 f.get('event-title').value='New scope title';f.get('event-result').textContent='New scope feedback';
 reply(f.posts[0]);await pending;
 assert.equal(f.get('event-title').value,'New scope title');
 assert.equal(f.get('event-result').textContent,'New scope feedback');
});
