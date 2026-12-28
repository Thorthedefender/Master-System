const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/calendar.js'),'utf8');
const cut=source.indexOf("  $('refresh').onclick=refresh;");
const fixture=source.slice(0,cut)+"  globalThis.fixture={refresh,render,state};\n})();";
const data={ok:true,person_id:'fixture',summary:{calendars:0,events:250,pending_candidates:0},calendars:[],candidates:[],
 events:Array.from({length:60},(_,i)=>({event_id:'evt-'+i,person_id:'fixture',status:i<30?'confirmed':'cancelled',title:'Fixture '+i+' zz'}))};
function app(){
 const nodes=new Map();
 const get=id=>{if(!nodes.has(id))nodes.set(id,{innerHTML:'',textContent:'',value:'all',disabled:false,selectedOptions:[]});return nodes.get(id);};
 const context={document:{getElementById:get,querySelectorAll:()=>[]},fetch:async(url)=>({ok:true,json:async()=>url==='/api/identity/state'?{ok:true,people:[{person_id:'fixture',display_name:'Fixture'}]}:data})};
 vm.runInNewContext(source,context);
 // Actual load completes asynchronously; allow callers to refresh explicitly.
 return {get};
}
test('bounded page and explicit returned-versus-total counts',async()=>{
 const f=app();await f.get('person').onchange({target:{value:'fixture'}});await new Promise(r=>setImmediate(r));
 assert.match(f.get('events').innerHTML,/Fixture 0 zz/);
 assert.doesNotMatch(f.get('events').innerHTML,/Fixture 25 zz/);
 assert.match(f.get('timeline-page-note').textContent,/25.*60.*250/);
 assert.equal(f.get('timeline-prev').disabled,true);
 f.get('timeline-next').onclick();
 assert.doesNotMatch(f.get('events').innerHTML,/Fixture 0 zz/);
 assert.match(f.get('events').innerHTML,/Fixture 25 zz/);
 assert.equal(f.get('timeline-prev').disabled,false);
});
test('status filter applies to returned sample and resets page',async()=>{
 const f=app();f.get('person').onchange({target:{value:'fixture'}});await new Promise(r=>setImmediate(r));
 f.get('timeline-next').onclick();f.get('timeline-filter').onchange({target:{value:'cancelled'}});
 assert.match(f.get('events').innerHTML,/Fixture 30 zz/);
 assert.doesNotMatch(f.get('events').innerHTML,/Fixture 0 zz/);
 assert.equal(f.get('timeline-prev').disabled,true);
 assert.match(f.get('timeline-page-note').textContent,/30.*60.*250/);
 assert.equal(f.get('m-upcoming').textContent,0);
});
test('refresh resets controls and never pages stale records',async()=>{
 const f=app();f.get('person').onchange({target:{value:'fixture'}});await new Promise(r=>setImmediate(r));
 f.get('timeline-next').onclick();
 f.get('refresh').onclick();
 assert.equal(f.get('timeline-next').disabled,true);
 assert.doesNotMatch(f.get('events').innerHTML,/Fixture 25 zz/);
 await new Promise(r=>setImmediate(r));
 assert.match(f.get('events').innerHTML,/Fixture 0 zz/);
});
