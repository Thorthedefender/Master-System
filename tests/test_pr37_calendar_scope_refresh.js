const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/calendar.js'),'utf8');
const end=source.indexOf("  $('refresh').onclick=refresh;");
assert.ok(end>0);
const isolated=source.slice(0,end)+"  globalThis.fixture={refresh,select:id=>{state.personId=id;},state};\n})();";
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function make(){
  const nodes=new Map(), calls=[];
  const get=id=>{if(!nodes.has(id))nodes.set(id,{textContent:'',innerHTML:'',className:'',value:'',selectedOptions:[]});return nodes.get(id);};
  const context={document:{getElementById:get,querySelectorAll:()=>[]},fetch:(url,options)=>{
    assert.equal(options.method,undefined,'read-only fixture');
    return new Promise((resolve,reject)=>calls.push({url,resolve:data=>resolve({ok:true,json:async()=>data}),reject,fail:(status,detail)=>resolve({ok:false,status,json:async()=>({detail})})}));
  }};
  vm.runInNewContext(isolated,context);
  return {get,calls,...context.fixture};
}
const people={ok:true,people:[{person_id:'a',display_name:'A'},{person_id:'b',display_name:'B'}]};
const data=(id)=>({ok:true,person_id:id,summary:{calendars:1,events:1,pending_candidates:0},events:[{event_id:'event-'+id,person_id:id,title:'Event '+id,event_kind:'training',status:'confirmed'}],candidates:[],calendars:[{calendar_id:'cal-'+id,person_id:id,name:'Calendar '+id}]});
async function begin(f,id){
 f.select(id);const start=f.calls.length;const pending=f.refresh();assert.equal(f.calls[start].url,'/api/identity/state');
 f.calls[start].resolve(people);await tick();assert.equal(f.calls[start+1].url,'/api/calendar/state?person_id='+id+'&limit=200');return {pending,call:f.calls[start+1]};
}
test('current scope resolves and renders normal calendar data',async()=>{
 const f=make(); const a=await begin(f,'a');a.call.resolve(data('a'));await a.pending;
 assert.match(f.get('events').innerHTML,/Event a/);assert.equal(f.get('mode').textContent,'LIVE');
});
test('new scope immediately withholds previously selected records and choices',async()=>{
 const f=make();const a=await begin(f,'a');a.call.resolve(data('a'));await a.pending;
 f.select('b');const p=f.refresh();assert.doesNotMatch(f.get('events').innerHTML,/Event a/);
 assert.equal(f.get('event-calendar').innerHTML,'');assert.equal(f.get('m-events').textContent,'—');
 f.calls[2].resolve(people);await tick();f.calls[3].resolve(data('b'));await p;
 assert.match(f.get('events').innerHTML,/Event b/);
});
test('older scope success cannot replace the selected scope',async()=>{
 const f=make();const a=await begin(f,'a');const b=await begin(f,'b');b.call.resolve(data('b'));await b.pending;
 a.call.resolve(data('a'));await a.pending;assert.match(f.get('events').innerHTML,/Event b/);
 assert.doesNotMatch(f.get('event-calendar').innerHTML,/cal-a/);assert.equal(f.get('mode').textContent,'LIVE');
});
test('late failure cannot change a newer successful scope status',async()=>{
 const f=make();const a=await begin(f,'a');const b=await begin(f,'b');b.call.resolve(data('b'));await b.pending;
 a.call.reject(new Error('synthetic'));await a.pending;assert.equal(f.get('mode').textContent,'LIVE');
 assert.match(f.get('events').innerHTML,/Event b/);
});
test('superseded identity response never starts a calendar read',async()=>{
 const f=make();f.select('a');const a=f.refresh();f.select('b');const b=f.refresh();
 f.calls[1].resolve(people);await tick();f.calls[2].resolve(data('b'));await b;
 f.calls[0].resolve(people);await tick();assert.equal(f.calls.length,3);
 await a;
});
test('current scope failure leaves no stale events or calendar choices',async()=>{
 const f=make();const a=await begin(f,'a');a.call.resolve(data('a'));await a.pending;
 const b=await begin(f,'b');b.call.reject(new Error('synthetic unavailable'));await b.pending;
 assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('event-calendar').innerHTML,'');
 assert.match(f.get('events').innerHTML,/scope unavailable/);assert.equal(f.get('m-events').textContent,'—');
});

test('all-people summary does not present absent timeline as a known zero',async()=>{
 const f=make(), pending=f.refresh();f.calls[0].resolve(people);await tick();
 assert.equal(f.calls[1].url,'/api/calendar/state?limit=200');
 f.calls[1].resolve({ok:true,person_id:null,summary:{calendars:1,events:5,pending_candidates:0},events:[],candidates:[],calendars:[{calendar_id:'cal-a',person_id:'a',name:'Calendar a'}]});
 await pending;assert.equal(f.get('mode').textContent,'LIVE');assert.equal(f.get('m-events').textContent,5);
 assert.equal(f.get('m-upcoming').textContent,'—');
 assert.match(f.get('events').innerHTML,/Select a person/);
});
test('missing calendar summary or list cannot report known zero or live status',async()=>{
 for(const incomplete of [{ok:true,person_id:'a'}, {...data('a'),events:undefined}, {...data('a'),summary:{calendars:1,events:'1',pending_candidates:0}}]){
  const f=make(), req=await begin(f,'a');req.call.resolve(incomplete);await req.pending;
  assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('m-events').textContent,'—');
  assert.equal(f.get('event-calendar').innerHTML,'');
 }
});
test('response from wrong person is rejected before records appear',async()=>{
 const f=make(), req=await begin(f,'a');req.call.resolve(data('b'));await req.pending;
 assert.equal(f.get('mode').textContent,'ERROR');assert.doesNotMatch(f.get('events').innerHTML,/Event b/);
 assert.equal(f.get('event-calendar').innerHTML,'');
});
test('wrong-person record in otherwise correct response is rejected',async()=>{
 const f=make(), req=await begin(f,'a');const invalid=data('a');invalid.events[0].person_id='b';
 req.call.resolve(invalid);await req.pending;
 assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('event-calendar').innerHTML,'');
});
test('invalid identity response stops calendar read and leaves counts unavailable',async()=>{
 const f=make(), pending=f.refresh();f.calls[0].resolve({ok:true});await tick();
 assert.equal(f.calls.length,1);await pending;
 assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('m-calendars').textContent,'—');
});
test('zero is retained in a complete person-scoped empty calendar',async()=>{
 const f=make(), req=await begin(f,'a');req.call.resolve({ok:true,person_id:'a',summary:{calendars:0,events:0,pending_candidates:0},calendars:[],events:[],candidates:[]});await req.pending;
 assert.equal(f.get('mode').textContent,'LIVE');assert.equal(f.get('m-events').textContent,0);assert.equal(f.get('m-upcoming').textContent,0);
});
test('selected timeline label does not claim returned past records are upcoming',()=>{
 const html=readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/calendar/index.html'),'utf8');
 assert.match(html,/>Confirmed or tentative \(shown\)<\/div>/);
 assert.doesNotMatch(html,/>Upcoming<\/div><div class="value" id="m-upcoming">/);
});
test('mismatched calendar choice or candidate from another scope is never rendered',async()=>{
 for(const kind of ['calendars','candidates']){
  const f=make(), req=await begin(f,'a'), value=data('a');
  if(kind==='calendars')value.calendars[0].person_id='b';
  else {value.candidates=[{candidate_id:'candidate-b',person_id:'b',title:'Other candidate',status:'pending'}];value.summary.pending_candidates=1;}
  req.call.resolve(value);await req.pending;
  assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('event-calendar').innerHTML,'');
  assert.doesNotMatch(f.get('candidates').innerHTML,/Other candidate/);
 }
});
test('bounded response rejects duplicate or oversized list and impossible summary',async()=>{
 for(const kind of ['duplicate','oversized','summary']){
  const f=make(), req=await begin(f,'a'), value=data('a');
  if(kind==='duplicate'){value.events.push({...value.events[0]});value.summary.events=2;}
  if(kind==='oversized'){value.events=Array.from({length:201},(_,i)=>({...value.events[0],event_id:'e'+i}));value.summary.events=201;}
  if(kind==='summary')value.summary.events=0;
  req.call.resolve(value);await req.pending;
  assert.equal(f.get('mode').textContent,'ERROR');assert.equal(f.get('m-events').textContent,'—');
 }
});
test('bounded selected timeline distinguishes total event count from shown confirmed or tentative',async()=>{
 const f=make(), req=await begin(f,'a'), value=data('a');value.summary.events=250;
 req.call.resolve(value);await req.pending;
 assert.equal(f.get('mode').textContent,'LIVE');assert.equal(f.get('m-events').textContent,250);assert.equal(f.get('m-upcoming').textContent,1);
});

test('expired session clears stale identity labels and offers explicit recovery',async()=>{
 const f=make();const a=await begin(f,'a');a.call.resolve(data('a'));await a.pending;
 const pending=f.refresh();f.calls[2].fail(401,'private-fixture-marker');await pending;
 assert.equal(f.get('mode').textContent,'SESSION REQUIRED');
 assert.match(f.get('message').textContent,/sign in/i);
 assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 assert.doesNotMatch(f.get('person').innerHTML,/value="a"/);
 assert.doesNotMatch(f.get('calendar-person').innerHTML,/value="b"/);
 assert.equal(f.get('event-calendar').innerHTML,'');
});
test('scope denial clears previously returned identity options',async()=>{
 const f=make(), req=await begin(f,'a');req.call.fail(403,'private-fixture-marker');await req.pending;
 assert.equal(f.get('mode').textContent,'ACCESS HELD');
 assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 assert.doesNotMatch(f.get('person').innerHTML,/value="a"/);
 assert.equal(f.get('m-events').textContent,'—');
});
test('transport failure never echoes arbitrary exception content',async()=>{
 const f=make(), req=await begin(f,'a');req.call.reject(new Error('private-fixture-marker'));await req.pending;
 assert.equal(f.get('mode').textContent,'ERROR');
 assert.doesNotMatch(f.get('message').textContent,/private-fixture-marker/);
 assert.match(f.get('message').textContent,/refresh/i);
});
test('successful fresh response restores only current labels after session expiry',async()=>{
 const f=make();const a=await begin(f,'a');a.call.fail(401,'fixture');await a.pending;
 assert.equal(f.get('mode').textContent,'SESSION REQUIRED');
 const b=await begin(f,'b');b.call.resolve(data('b'));await b.pending;
 assert.equal(f.get('mode').textContent,'LIVE');
 assert.match(f.get('events').innerHTML,/Event b/);
 assert.doesNotMatch(f.get('events').innerHTML,/Event a/);
});
