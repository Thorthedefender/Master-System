const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {test}=require('node:test');
const text=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/calendar.js'),'utf8');
const end=text.indexOf("  $('refresh').onclick=refresh;");
const isolated=text.slice(0,end)+"  globalThis.fixture={refresh,reviewCandidate,state,render};\n})();";
const inventory={schema:'MSC-CALENDAR-CAPABILITIES-1.0',grant_verified:false,automatic_external_actions:false,operations:[
 ...['create_calendar','create_event','register_candidate','review_candidate','review_ingest_candidate','record_reminder','record_dependency'].map(id=>({id,status:'implemented',authority:'existing_owner_review_boundary'})),
 ...['view_calendar_state','view_person_timeline'].map(id=>({id,status:'implemented',authority:'existing_read_boundary'})),
 ...['external_calendar_sync','send_invitations','deliver_external_reminders'].map(id=>({id,status:'unavailable',authority:'none'}))
]};
const candidate={candidate_id:'fixture-candidate',person_id:'fixture-a',title:'Fixture',status:'pending'};
function make(){
 const nodes=new Map(),posts=[],targets=[{dataset:{id:candidate.candidate_id},value:'',disabled:false}];
 const buttons=[{dataset:{id:candidate.candidate_id,candidateAction:'approved'},disabled:false}];
 const get=id=>{if(!nodes.has(id))nodes.set(id,{value:'',innerHTML:'',textContent:'',className:'',selectedOptions:[]});return nodes.get(id);};
 const source={ok:true,person_id:null,calendars:[{calendar_id:'cal-one',person_id:'fixture-a',name:'One'},{calendar_id:'cal-two',person_id:'fixture-a',name:'Two'}],events:[],candidates:[candidate],summary:{calendars:2,events:0,pending_candidates:1},capability_inventory:inventory};
 const context={document:{getElementById:get,querySelectorAll:sel=>sel==='[data-candidate-target]'?targets:sel==='[data-candidate-action]'?buttons:[]},
 fetch:(url,opts)=>{if(opts?.method==='POST')return new Promise(resolve=>posts.push({url,body:JSON.parse(opts.body),resolve}));
 return Promise.resolve({ok:true,json:async()=>url==='/api/identity/state'?{ok:true,people:[{person_id:'fixture-a',display_name:'Fixture'}]}:source});}};
 vm.runInNewContext(isolated,context);
 const f=context.fixture;
 f.state.calendar=source;f.state.people=[{person_id:'fixture-a',display_name:'Fixture'}];f.render();
 return {...f,get,posts,targets,buttons};
}
test('approval without an explicitly selected target sends no request',async()=>{
 const f=make(); const pending=f.reviewCandidate(candidate.candidate_id,'approved'); for(const p of f.posts)p.resolve({ok:true,json:async()=>({ok:true,candidate:{candidate_id:'fixture-candidate',status:'approved'}})}); await pending;
 assert.equal(f.posts.length,0);
 assert.match(f.get('message').textContent,/choose|select/i);
});
test('explicit second calendar is used; duplicate in-flight click is held',async()=>{
 const f=make(); f.targets[0].value='cal-two';
 const first=f.reviewCandidate(candidate.candidate_id,'approved');
 const second=f.reviewCandidate(candidate.candidate_id,'approved');
 const observed=f.posts.map(p=>p.body);for(const p of f.posts)p.resolve({ok:true,json:async()=>({ok:true,candidate:{candidate_id:'fixture-candidate',status:'approved'}})});
 await Promise.all([first,second]);assert.equal(observed.length,1);assert.equal(observed[0].calendar_id,'cal-two');assert.equal(observed[0].person_id,'fixture-a');
});
test('unavailable target sends no approval request',async()=>{
 const f=make();f.targets[0].value='not-in-current-list';const pending=f.reviewCandidate(candidate.candidate_id,'approved');for(const p of f.posts)p.resolve({ok:true,json:async()=>({ok:true,candidate:{candidate_id:'fixture-candidate',status:'approved'}})});await pending;
 assert.equal(f.posts.length,0);
});
test('candidate markup exposes an explicit labeled calendar selection',()=>{
 const f=make();assert.match(f.get('candidates').innerHTML,/Choose calendar/);assert.match(f.get('candidates').innerHTML,/data-candidate-target/);
 assert.match(f.get('candidates').innerHTML,/cal-two/);
});

test('uncertain result disables further review until new scope evidence',async()=>{
 const f=make();f.targets[0].value='cal-two';const pending=f.reviewCandidate(candidate.candidate_id,'approved');
 f.posts[0].resolve({ok:true,json:async()=>({ok:true})});await pending;
 assert.equal(f.state.calendar,null);assert.match(f.get('message').textContent,/not confirmed/);
 await f.reviewCandidate(candidate.candidate_id,'approved');assert.equal(f.posts.length,1);
});
test('late approval response cannot overwrite selected scope feedback',async()=>{
 const f=make();f.targets[0].value='cal-two';const pending=f.reviewCandidate(candidate.candidate_id,'approved');
 f.state.personId='new-fixture';f.get('message').textContent='New scope selected';
 f.posts[0].resolve({ok:true,json:async()=>({ok:true,candidate:{candidate_id:'fixture-candidate',status:'approved'}})});
 await pending;assert.equal(f.get('message').textContent,'New scope selected');
});
test('rejection is explicit without an approval target',async()=>{
 const f=make();const pending=f.reviewCandidate(candidate.candidate_id,'rejected');
 assert.equal(f.posts.length,1);assert.equal(f.posts[0].body.action,'rejected');assert.equal(f.posts[0].body.calendar_id,undefined);
 f.posts[0].resolve({ok:true,json:async()=>({ok:true,candidate:{candidate_id:'fixture-candidate',status:'rejected'}})});
 await pending;
});
test('failed review gives static recovery guidance without reflecting server detail',async()=>{
 const f=make();f.targets[0].value='cal-two';
 const pending=f.reviewCandidate(candidate.candidate_id,'approved');
 f.posts[0].resolve({ok:false,status:403,json:async()=>({detail:'private-fixture-marker'})});
 await pending;
 assert.equal(f.state.calendar,null);
 assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 assert.match(f.get('message').textContent,/Refresh before retrying/);
});
