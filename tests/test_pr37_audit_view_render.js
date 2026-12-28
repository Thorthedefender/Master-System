'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {readFileSync}=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/audit.js'),'utf8');
function fixture(){
 const nodes=new Map();
 const document={getElementById(id){if(!nodes.has(id))nodes.set(id,{textContent:'',innerHTML:''});return nodes.get(id);}};
 const pending=[];
 // The actual request helper and automatic bootstrap are omitted. All calls
 // in the isolated presentation test resolve only synthetic promises.
 const stripped=source.replace(/^async function get\(p\).*$/m,'').replace(/^\$\('refresh'\)\.onclick=load;load\(\);?\s*$/m,'');
 assert.notEqual(stripped,source);
 const context=vm.createContext({document,get:()=>new Promise((resolve,reject)=>pending.push({resolve,reject}))});
 vm.runInContext(stripped,context);
 const el=id=>document.getElementById(id);
 const resolveAll=(offset,sets)=>sets.forEach((items,i)=>pending[offset+i].resolve(items));
 const known=()=>[{items:[{action:'example',target:'fixture'}]},{items:[]},{items:[]},{items:[{status:'open',title:'Example issue'}]}];
 const empty=()=>Array.from({length:4},()=>({items:[]}));
 return {load:()=>vm.runInContext('load()',context),el,pending,resolveAll,known,empty};
}
test('complete empty lists show known zero and recorded-empty activity',async()=>{
 const f=fixture(), p=f.load();f.resolveAll(0,f.empty());await p;
 for(const id of ['m-decisions','m-proposals','m-tasks','m-issues']) assert.equal(String(f.el(id).textContent),'0');
 assert.match(f.el('events').innerHTML,/No recorded runtime activity/);
});
test('missing list may not be shown as zero or a complete audit',async()=>{
 const f=fixture(), p=f.load();const sets=f.known();sets[1]={};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-proposals').textContent,'—');
 assert.doesNotMatch(f.el('events').innerHTML,/No recorded runtime activity/);
});
test('malformed record may not be displayed as recorded activity',async()=>{
 const f=fixture(), p=f.load();const sets=f.known();sets[2]={items:[null]};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-tasks').textContent,'—');
});
test('failed current refresh clears all prior records and counters',async()=>{
 const f=fixture(), p=f.load();f.resolveAll(0,f.known());await p;
 assert.match(f.el('events').innerHTML,/DECISION #1/);
 const q=f.load();f.pending[4].reject(new Error('Synthetic unavailable'));await q;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-decisions').textContent,'—');
 assert.doesNotMatch(f.el('events').innerHTML,/DECISION #1/);
});
test('older failed response cannot overwrite newer successful snapshot',async()=>{
 const f=fixture(), old=f.load(), newer=f.load();f.resolveAll(4,f.known());await newer;
 f.pending[0].reject(new Error('Synthetic outdated'));await old;
 assert.notEqual(f.el('status').textContent,'ERROR');
 assert.equal(String(f.el('m-decisions').textContent),'1');
});
test('older successful response cannot overwrite newer failed snapshot',async()=>{
 const f=fixture(), old=f.load(), newer=f.load();f.pending[4].reject(new Error('Synthetic unavailable'));await newer;
 f.resolveAll(0,f.known());await old;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-decisions').textContent,'—');
 assert.doesNotMatch(f.el('events').innerHTML,/DECISION #1/);
});
test('unknown issue status cannot count as a known closed issue',async()=>{
 const f=fixture(), p=f.load();const sets=f.known();sets[3]={items:[{title:'Unknown issue'}]};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-issues').textContent,'—');
});
test('snapshot labels returned counts and bounds recent displayed rows',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:Array.from({length:101},(_,i)=>({action:'Example '+i}))};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('status').textContent,'RECORDS');
 assert.equal(String(f.el('m-decisions').textContent),'101');
 assert.equal((f.el('events').innerHTML.match(/class="event"/g)||[]).length,100);
 assert.match(f.el('message').textContent,/returned records only/);
});

test('returned mixed-offset timestamps sort by actual instant, not wall-clock text',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'Earlier',created_at:'2026-12-26T10:15:00+02:00'},
  {action:'Later',created_at:'2026-12-26T09:00:00Z'}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #2')<html.indexOf('DECISION #1'));
 assert.match(html,/Created: 2026-12-26T09:00:00Z/);
});
test('undated and impossible timestamps are labeled unknown below dated rows',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'Missing time'},
  {action:'Impossible day',created_at:'2026-02-30T08:00:00Z'},
  {action:'Timezone absent',created_at:'2026-12-26T12:00:00'},
  {action:'Real time',created_at:'2024-02-29T12:00:00Z'}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #4')<html.indexOf('DECISION #1'));
 assert.ok(html.indexOf('DECISION #4')<html.indexOf('DECISION #2'));
 assert.equal((html.match(/Time unavailable/g)||[]).length,3);
 assert.match(f.el('message').textContent,/3 without a comparable timestamp/);
});
test('updated timestamp fallback is visibly identified, not mistaken for creation',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'Fallback',created_at:'invalid',updated_at:'2026-12-26T08:01:02.123456+00:00'},
  {action:'Created',created_at:'2026-12-26T08:00:00Z',updated_at:'2026-12-26T10:00:00Z'}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #1')<html.indexOf('DECISION #2'));
 assert.match(html,/Updated: 2026-12-26T08:01:02.123456\+00:00/);
 assert.match(html,/Created: 2026-12-26T08:00:00Z/);
});
test('known timestamp rows have priority under the bounded display limit',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  ...Array.from({length:100},(_,i)=>({action:'Unknown '+i,created_at:'not a timestamp'})),
  {action:'Dated row',created_at:'2026-12-26T08:00:00Z'}
 ]};
 f.resolveAll(0,sets);await p;
 assert.match(f.el('events').innerHTML,/DECISION #101 · unknown/);
 assert.equal((f.el('events').innerHTML.match(/class="event"/g)||[]).length,100);
 assert.match(f.el('message').textContent,/100 without a comparable timestamp/);
});
test('timestamp handling preserves fractional order across differing offsets',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'Early microsecond',created_at:'2026-12-26T10:00:00.123456+02:00'},
  {action:'Late microsecond',created_at:'2026-12-26T08:00:00.123457Z'}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #2')<html.indexOf('DECISION #1'));
});
test('equivalent timestamps preserve input order and no unsupported numeric epoch is guessed',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'First tied record',created_at:'2026-12-26T08:00:00Z'},
  {action:'Second tied record',created_at:'2026-12-26T10:00:00.000000+02:00'},
  {action:'Ambiguous numeric record',created_at:1798272000}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #1')<html.indexOf('DECISION #2'));
 assert.match(html,/DECISION #3 · unknown<\/strong><span>Time unavailable<\/span>/);
});
test('invalid offset and hour are not classified as dated records',async()=>{
 const f=fixture(), p=f.load(), sets=f.empty();
 sets[0]={items:[
  {action:'Invalid zone',created_at:'2026-12-26T08:00:00+25:00'},
  {action:'Invalid hour',created_at:'2026-12-26T24:00:00Z'},
  {action:'Valid zero',created_at:'1970-01-01T00:00:00Z'}
 ]};
 f.resolveAll(0,sets);await p;
 const html=f.el('events').innerHTML;
 assert.ok(html.indexOf('DECISION #3')<html.indexOf('DECISION #1'));
 assert.equal((html.match(/Time unavailable/g)||[]).length,2);
 assert.match(html,/Created: 1970-01-01T00:00:00Z/);
});

test('accountability reports exact returned proposal and decision states, not grants',async()=>{
 const f=fixture(),p=f.load(),sets=f.empty();
 sets[0]={items:[{action:'approve'},{action:'reject'},{action:'defer'},{action:'unknown marker'}]};
 sets[1]={items:['draft','approved','rejected','deferred','completed','mystery'].map(status=>({status}))};
 f.resolveAll(0,sets);await p;
 const message=f.el('accountability').textContent;
 assert.match(message,/draft 1, deferred 1, approved 1, rejected 1, completed 1, unknown 1/);
 assert.match(message,/approve 1, reject 1, defer 1, unknown 1/);
 assert.match(message,/Active grants and stop state not observed/);
 assert.match(message,/do not establish current authorization/);
 assert.match(f.el('message').textContent,/Source freshness and decision authenticity are not verified/);
});
test('accountability timeline never renders raw supplied note, target, source or title',async()=>{
 const f=fixture(),p=f.load(),sets=f.empty();
 const marker='PRIVATE-fixture-marker';
 sets[0]={items:[{action:'approve',target:marker,note:marker,source:marker}]};
 sets[1]={items:[{status:marker,title:marker,summary:marker}]};
 sets[2]={items:[{status:'done',title:marker,message:marker}]};
 sets[3]={items:[{status:'open',title:marker,message:marker}]};
 f.resolveAll(0,sets);await p;
 assert.doesNotMatch(f.el('events').innerHTML,/PRIVATE-fixture-marker/);
 assert.doesNotMatch(f.el('accountability').textContent,/PRIVATE-fixture-marker/);
 assert.match(f.el('events').innerHTML,/DECISION #1 · approve/);
 assert.match(f.el('events').innerHTML,/PROPOSAL #1 · unknown/);
});
test('failed refresh clears prior accountability summary',async()=>{
 const f=fixture(),p=f.load(),sets=f.empty();sets[1]={items:[{status:'approved'}]};
 f.resolveAll(0,sets);await p;assert.match(f.el('accountability').textContent,/approved 1/);
 const q=f.load();assert.match(f.el('accountability').textContent,/unavailable/);
 f.pending[4].reject(new Error('private fixture'));await q;
 assert.match(f.el('accountability').textContent,/unavailable/);
 assert.doesNotMatch(f.el('accountability').textContent,/approved 1|private fixture/);
});
test('unrecognized issue state holds count instead of pretending resolved',async()=>{
 const f=fixture(),p=f.load(),sets=f.empty();sets[3]={items:[{status:'typo-private'}]};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('m-issues').textContent,'—');
 assert.equal(f.el('status').textContent,'ERROR');
 assert.doesNotMatch(f.el('accountability').textContent,/typo-private/);
});
test('inventory exceeding native 200-row response bound stays unknown',async()=>{
 const f=fixture(),p=f.load(),sets=f.empty();sets[1]={items:Array.from({length:201},()=>({status:'draft'}))};
 f.resolveAll(0,sets);await p;
 assert.equal(f.el('m-proposals').textContent,'—');
 assert.match(f.el('accountability').textContent,/unavailable/);
});
test('earlier successful response cannot overwrite newer accountability data',async()=>{
 const f=fixture(),first=f.load(),last=f.load(),sets=f.empty();
 sets[1]={items:[{status:'draft'}]};f.resolveAll(4,sets);await last;
 const stale=f.empty();stale[1]={items:[{status:'approved'}]};f.resolveAll(0,stale);await first;
 assert.match(f.el('accountability').textContent,/draft 1/);
 assert.match(f.el('accountability').textContent,/approved 0/);
});
