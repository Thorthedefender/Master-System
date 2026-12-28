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
const row=(overrides={})=>({identity_id:'fixture-id-1',kind:'person',state:'candidate',revision:2,display_label:'Fixture Label',...overrides});
const strings=el=>[el.textContent,...el.children.flatMap(strings)].join(' ');
async function rendered(items){
  const ids=['enrollment-open','enrollment-records','enrollment-status','enrollment-token','enrollment-more','enrollment-refresh','enrollment-filter','enrollment-project','enrollment-close'];
  const elements=Object.fromEntries(ids.map(id=>[id,new Element()]));
  let requests=0;
  const context={
    document:{getElementById:id=>elements[id]??null,createElement:()=>new Element()},
    window:{addEventListener(){},confirm(){throw Error('unexpected operation');}},
    URLSearchParams,
    crypto:{randomUUID(){throw Error('unexpected operation');}},
    fetch:async (url,opts)=>{
      assert.equal(opts.method,'GET');
      requests++;
      return {ok:true,json:async()=>({ok:true,result:{items,next_after:null}})};
    }
  };
  vm.runInNewContext(source,context);
  elements['enrollment-project'].value='fixture-project';
  elements['enrollment-token'].value='x'.repeat(32);
  elements['enrollment-open'].onclick();
  for(let i=0;i<8;i++)await Promise.resolve();
  assert.equal(requests,1);
  return elements['enrollment-records'];
}

test('non-active scoped records do not display stale labels or identifiers',async()=>{
  const inactive=['declined','withdrawn','retired','deleted','merged'];
  const tree=await rendered(inactive.map((state,i)=>row({state,identity_id:'private-id-'+i,display_label:'private-label-'+i})));
  assert.equal(tree.children.length,inactive.length);
  assert.doesNotMatch(strings(tree),/private-(?:id|label)/);
  for(const item of tree.children)assert.match(strings(item),/Redacted record/);
});
test('missing inactive label does not fall back to stable private identifier',async()=>{
  const tree=await rendered([row({state:'withdrawn',identity_id:'private-id',display_label:null})]);
  assert.doesNotMatch(strings(tree),/private-id/);
  assert.match(strings(tree),/withdrawn/);
});
test('unrecognized metadata is not copied into visible text',async()=>{
  const tree=await rendered([row({state:'private-state',kind:'private-kind',revision:'private-revision',display_label:'private-label',identity_id:'private-id'})]);
  assert.doesNotMatch(strings(tree),/private-/);
  assert.match(strings(tree),/unknown/);
});
test('valid active labels and necessary scoped fallback remain usable',async()=>{
  const tree=await rendered([row(),row({state:'confirmed',display_label:null,identity_id:'fixture-scoped-id'})]);
  assert.match(strings(tree),/Fixture Label/);
  assert.match(strings(tree),/fixture-scoped-id/);
  assert.match(strings(tree),/person · candidate · revision 2/);
  assert.match(strings(tree),/confirm/);
});
test('malformed active label and identifier are not displayed',async()=>{
  const tree=await rendered([row({display_label:'private-label\u0000',identity_id:'private-id / invalid'})]);
  assert.doesNotMatch(strings(tree),/private-/);
  assert.match(strings(tree),/Label unavailable/);
});
test('opaque fallback must match the entire identifier',async()=>{
  const tree=await rendered([row({display_label:null,identity_id:'private-marker\n'})]);
  assert.doesNotMatch(strings(tree),/private-marker/);
  assert.doesNotMatch(strings(tree),/confirm|withdraw/);
});
test('server-valid Unicode labels use character rather than UTF-16 counts',async()=>{
  const label='🐾'.repeat(100);
  const tree=await rendered([row({display_label:label})]);
  assert.ok(strings(tree).includes(label));
});

async function paged(pages,filter=''){
 const ids=['enrollment-open','enrollment-records','enrollment-status','enrollment-token','enrollment-more','enrollment-refresh','enrollment-filter','enrollment-project','enrollment-close'];
 const elements=Object.fromEntries(ids.map(id=>[id,new Element()]));
 const calls=[];
 const context={document:{getElementById:id=>elements[id]??null,createElement:()=>new Element()},
   window:{addEventListener(){},confirm(){throw Error('unexpected operation');}},URLSearchParams,
   crypto:{randomUUID(){throw Error('unexpected operation');}},
   fetch:async(url,opts)=>{assert.equal(opts.method,'GET');const p=pages[calls.length];calls.push(url);
     return {ok:true,json:async()=>({ok:true,result:p})};}};
 vm.runInNewContext(source,context);
 elements['enrollment-project'].value='fixture-project';elements['enrollment-token'].value='x'.repeat(32);
 elements['enrollment-filter'].value=filter;elements['enrollment-open'].onclick();
 await new Promise(r=>setImmediate(r));
 return {elements,calls,more:async()=>{await elements['enrollment-more'].onclick();await new Promise(r=>setImmediate(r));}};
}
test('duplicate identities on a later returned page hold the whole displayed sample',async()=>{
 const f=await paged([{items:[row({identity_id:'a'})],next_after:'a'},
   {items:[row({identity_id:'a',display_label:'duplicate-marker'})],next_after:null}]);
 await f.more();
 assert.equal(f.elements['enrollment-records'].children.length,0);
 assert.match(f.elements['enrollment-status'].textContent,/unknown/);
 assert.equal(f.elements['enrollment-more'].hidden,true);
});
test('malformed or mismatched cursor cannot extend the page chain',async()=>{
 for(const next_after of ['private marker','wrong-id','']){
  const f=await paged([{items:[row({identity_id:'a'})],next_after}]);
  assert.equal(f.elements['enrollment-records'].children.length,0);
  assert.equal(f.elements['enrollment-more'].hidden,true);
 }
});
test('records not matching requested state are withheld',async()=>{
 const f=await paged([{items:[row({state:'confirmed'})],next_after:null}],'candidate');
 assert.equal(f.elements['enrollment-records'].children.length,0);
 assert.match(f.elements['enrollment-status'].textContent,/unknown/);
});
test('valid next page preserves ordered distinct returned records',async()=>{
 const f=await paged([{items:[row({identity_id:'a'})],next_after:'a'},
   {items:[row({identity_id:'b'})],next_after:null}]);
 await f.more();assert.match(f.calls[1],/after=a/);
 assert.equal(f.elements['enrollment-records'].children.length,2);
 assert.match(f.elements['enrollment-status'].textContent,/2 scoped record/);
 assert.equal(f.elements['enrollment-more'].hidden,true);
});
test('oversized or reversed pages cannot be presented as reliable counts',async()=>{
 for(const items of [
   Array.from({length:51},(_,i)=>row({identity_id:'id-'+String(i).padStart(2,'0')})),
   [row({identity_id:'b'}),row({identity_id:'a'})]]){
  const f=await paged([{items,next_after:null}]);
  assert.equal(f.elements['enrollment-records'].children.length,0);
  assert.match(f.elements['enrollment-status'].textContent,/unknown/);
 }
});
