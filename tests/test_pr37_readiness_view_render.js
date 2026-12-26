'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {readFileSync}=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/dashboard-readiness.js'),'utf8');
const ids=['data-people','data-memory','data-world','data-artifacts','data-medical'];
function fixture(){
 const nodes=new Map();
 const topology={dataset:{state:'offline'},querySelector(){return {textContent:'OFFLINE'};}};
 nodes.set('node-people',topology);
 const document={getElementById(id){if(!nodes.has(id))nodes.set(id,{textContent:'',innerHTML:'',className:''});return nodes.get(id);}};
 let next;
 const context=vm.createContext({document,fetch:async()=>{if(next instanceof Error)throw next;return {ok:true,json:async()=>next};}});
 // Explicitly omit automatic application initialization. The only
 // request callback is a synthetic local promise, never a real fetch.
 const body=source.replace(/\s*load\(\);\s*\}\)\(\);?\s*$/,'\n  globalThis.testLoad=load;\n})();');
 assert.notEqual(body,source);
 vm.runInContext(body,context);
 const el=id=>document.getElementById(id);
 return {topology,el,load:state=>{next=state;return context.testLoad();}};
}
test('unknown readiness does not imply populated stores, zero or no warnings',async()=>{
 const f=fixture();await f.load({});
 assert.equal(f.el('data-mode').textContent,'UNKNOWN');
 for(const id of ids)assert.equal(f.el(id).textContent,'—');
 assert.doesNotMatch(f.el('data-mode').className,/\bok\b/);
 assert.doesNotMatch(f.el('data-reasons').innerHTML,/No readiness warnings/);
});
test('reported fresh heuristic and actual zero counts remain visible',async()=>{
 const f=fixture();await f.load({fresh_install_likely:true,counts:{identity_people:0,memory_active:0,world_entities:0,ingest_artifacts:0,medical_events:0},reasons:[]});
 assert.match(f.el('data-mode').textContent,/FRESH/);
 for(const id of ids)assert.equal(String(f.el(id).textContent),'0');
 assert.match(f.el('data-reasons').innerHTML,/No readiness warnings reported/);
});
test('false fresh heuristic is not proof of population or healthy stores',async()=>{
 const f=fixture();await f.load({fresh_install_likely:false,counts:{identity_people:3},reasons:[]});
 assert.equal(f.el('data-mode').textContent,'NOT FLAGGED FRESH');
 assert.doesNotMatch(f.el('data-mode').className,/\bok\b/);
 assert.equal(String(f.el('data-people').textContent),'3');
 assert.equal(f.el('data-memory').textContent,'—');
});
test('malformed count and heuristic values are unavailable',async()=>{
 const f=fixture();await f.load({fresh_install_likely:'false',counts:{identity_people:-1,memory_active:'2',world_entities:1.5,ingest_artifacts:null,medical_events:NaN},reasons:[null]});
 assert.equal(f.el('data-mode').textContent,'UNKNOWN');
 for(const id of ids)assert.equal(f.el(id).textContent,'—');
 assert.match(f.el('data-reasons').innerHTML,/Diagnostics unavailable/);
});
test('data readiness does not override authoritative topology status even for measured zero',async()=>{
 const f=fixture();await f.load({fresh_install_likely:true,counts:{identity_people:0},reasons:[]});
 assert.equal(f.topology.dataset.state,'offline');
});
test('failed refresh clears old counts and success styling',async()=>{
 const f=fixture();await f.load({fresh_install_likely:false,counts:{identity_people:9},reasons:[]});
 await f.load(new Error('synthetic unavailable'));
 assert.equal(f.el('data-mode').textContent,'UNKNOWN');
 assert.doesNotMatch(f.el('data-mode').className,/\bok\b/);
 for(const id of ids)assert.equal(f.el(id).textContent,'—');
});
test('diagnostic text is escaped and retained',async()=>{
 const f=fixture();await f.load({fresh_install_likely:true,counts:{},reasons:['Example <warning>']});
 assert.match(f.el('data-reasons').innerHTML,/Example &lt;warning&gt;/);
});
