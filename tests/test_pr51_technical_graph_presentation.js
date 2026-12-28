'use strict';
const assert=require('node:assert/strict');
const test=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/people.js'),'utf8');
class Element {
  constructor(){this.children=[];this.textContent='';this.value='';this.hidden=false;this.disabled=false;}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
}
const opaque=(n)=>'tech-'+String(n).padStart(64,'0');
const row=(n=1,overrides={})=>({edge_id:opaque(n),ontology:'MSC-TECHNICAL-ONTOLOGY-1.0',
  predicate:'depends_on',from_id:'service-'+n,to_id:'target-'+n,from_kind:'service',to_kind:'service',
  grounding:{status:'accepted_declared_edge',scope_checked:true,source_truth_verified:false,inference_performed:false,grants_authority:false},
  provenance:[{source_id:'fixture-source',occurrence_id:'occurrence-'+n,source_revision:'v1',
    assertion_status:'active',polarity:'positive',valid_from:null,valid_to:null,retain_until:null}],...overrides});
const page=(items,next=null)=>({schema:'MSC-TECHNICAL-RELATIONSHIP-1.0',items,next,
  relationship_grounding:'scoped_declared_edges_only',inference_performed:false,complete_graph_verified:false,grants_authority:false});
const strings=el=>[el.textContent,...el.children.flatMap(strings)].join(' ');
async function session(pages){
  const ids=['technical-open','technical-edges','technical-status','technical-token','technical-more','technical-refresh','technical-project','technical-clear'];
  const els=Object.fromEntries(ids.map(id=>[id,new Element()]));
  let requests=0;
  const context={document:{getElementById:id=>els[id]??null,createElement:()=>new Element()},
    window:{addEventListener(){},confirm(){throw Error('unexpected operation');},prompt(){throw Error('unexpected operation');}},
    URLSearchParams,fetch:async(url,opts)=>{
      assert.ok(!opts.method||opts.method==='GET');
      assert.ok(url.startsWith('/api/identity/enrollment/technical/page?'));
      const result=pages[requests++];
      if(!result)throw Error('unexpected request');
      return {ok:true,json:async()=>({ok:true,result})};
    }};
  vm.runInNewContext(source,context);
  els['technical-project'].value='fixture-project';els['technical-token'].value='x'.repeat(32);
  const settle=async()=>{for(let i=0;i<12;i++)await Promise.resolve();};
  els['technical-open'].onclick();await settle();
  return {root:els['technical-edges'],status:els['technical-status'],more:els['technical-more'],
    next:async()=>{els['technical-more'].onclick();await settle();},count:()=>requests};
}
test('malformed provenance holds only the affected row',async()=>{
  const s=await session([page([row(1),row(2,{provenance:null}),row(3)])]);
  assert.equal(s.root.children.length,2);
  assert.match(strings(s.root),/service-1/);
  assert.match(strings(s.root),/service-3/);
  assert.doesNotMatch(strings(s.root),/service-2/);
  assert.match(s.status.textContent,/1.*held/i);
});
test('invalid predicate, incompatible type and self edge are held',async()=>{
  const s=await session([page([row(1),row(2,{predicate:'private-marker'}),row(3,{to_kind:'document'}),row(4,{to_id:'service-4'})])]);
  assert.equal(s.root.children.length,1);
  assert.doesNotMatch(strings(s.root),/private-marker|service-[234]/);
  assert.match(s.status.textContent,/3.*held/i);
});
test('unexpected ontology and absent declared scope evidence are held',async()=>{
  const s=await session([page([row(1),row(2,{ontology:'unknown'}),row(3,{grounding:{scope_checked:false}})])]);
  assert.equal(s.root.children.length,1);
  assert.match(s.status.textContent,/2.*held/i);
});
test('duplicate edge identity holds both copies while preserving unrelated records',async()=>{
  const s=await session([page([row(1),row(2),row(2,{from_id:'different-service'}),row(3)])]);
  assert.equal(s.root.children.length,2);
  assert.doesNotMatch(strings(s.root),/service-2|different-service/);
  assert.match(s.status.textContent,/2.*held/i);
});
test('duplicate across pages invalidates prior displayed edge, not unrelated ones',async()=>{
  const s=await session([page([row(1),row(2)],opaque(2)),page([row(2),row(3)])]);
  await s.next();
  assert.equal(s.count(),2);
  assert.equal(s.root.children.length,2);
  assert.doesNotMatch(strings(s.root),/service-2/);
  assert.match(s.status.textContent,/2.*held/i);
});
test('all held differs from genuinely empty graph',async()=>{
  const s=await session([page([row(1,{provenance:[]})])]);
  assert.equal(s.root.children.length,0);
  assert.match(s.status.textContent,/1.*held/i);
  assert.doesNotMatch(s.status.textContent,/No currently visible/);
  const empty=await session([page([])]);
  assert.equal(empty.root.children.length,0);
  assert.match(empty.status.textContent,/No currently visible/);
});
test('valid declared edges preserve existing provenance and review affordance',async()=>{
  const s=await session([page([row(1)])]);
  assert.equal(s.root.children.length,1);
  assert.match(strings(s.root),/depends_on/);
  assert.match(strings(s.root),/fixture-source/);
  assert.match(strings(s.root),/Preview authorized correction/);
  assert.doesNotMatch(s.status.textContent,/held/i);
});
test('duplicate relationship pair under different identifiers holds both rows',async()=>{
  const s=await session([page([row(1),row(2,{from_id:'service-1',to_id:'target-1'}),row(3)])]);
  assert.equal(s.root.children.length,1);
  assert.match(strings(s.root),/service-3/);
  assert.doesNotMatch(strings(s.root),/service-1/);
  assert.match(s.status.textContent,/2.*held/i);
});
test('invalid provenance identifiers, date or reused occurrence never render',async()=>{
  const bad=row(2).provenance[0];
  const s=await session([page([row(1),row(2,{provenance:[{...bad,source_id:'PRIVATE MARKER'}]}),
    row(3,{provenance:[{...bad,valid_to:'2026-02-30'}]}),
    row(4,{provenance:[bad,bad]})])]);
  assert.equal(s.root.children.length,1);
  assert.doesNotMatch(strings(s.root),/PRIVATE MARKER|2026-02-30|service-[234]/);
  assert.match(s.status.textContent,/3.*held/i);
});
test('unrecognized or claiming page evidence never renders a false graph',async()=>{
  const s=await session([{...page([row(1)]),complete_graph_verified:true}]);
  assert.equal(s.root.children.length,0);
  assert.match(s.status.textContent,/count is unknown/i);
});
test('malformed pagination cursor is not offered as a follow-up',async()=>{
  const s=await session([page([row(1)],'PRIVATE MARKER')]);
  assert.equal(s.root.children.length,1);
  assert.equal(s.more.hidden,true);
  assert.match(s.status.textContent,/Paging unavailable/);
  assert.doesNotMatch(s.status.textContent,/PRIVATE MARKER/);
});
