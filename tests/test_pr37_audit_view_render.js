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
 assert.match(f.el('events').innerHTML,/example/);
 const q=f.load();f.pending[4].reject(new Error('Synthetic unavailable'));await q;
 assert.equal(f.el('status').textContent,'ERROR');
 assert.equal(f.el('m-decisions').textContent,'—');
 assert.doesNotMatch(f.el('events').innerHTML,/example/);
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
 assert.doesNotMatch(f.el('events').innerHTML,/example/);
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
