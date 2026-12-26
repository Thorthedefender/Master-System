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
    return new Promise((resolve,reject)=>calls.push({url,resolve:data=>resolve({ok:true,json:async()=>data}),reject}));
  }};
  vm.runInNewContext(isolated,context);
  return {get,calls,...context.fixture};
}
const people={people:[{person_id:'a',display_name:'A'},{person_id:'b',display_name:'B'}]};
const data=(id)=>({summary:{calendars:1,events:1,pending_candidates:0},events:[{person_id:id,title:'Event '+id,event_kind:'training',status:'confirmed'}],candidates:[],calendars:[{calendar_id:'cal-'+id,person_id:id,name:'Calendar '+id}]});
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
