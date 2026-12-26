/* Read-only history view tests: synthetic data, no clicks, app bootstrap or requests. */
'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=readFileSync(path.join(__dirname,'../apps/master-system/web/assets/brain.js'),'utf8');
const begin=source.indexOf('  function renderRecent(){');
const end=source.indexOf('  function renderTrace(',begin);
const helpers=source.indexOf('  function reportedPercent(value){');
const helpersEnd=source.indexOf('  function renderCycle(cycle){',helpers);
const escapeLine=source.split('\n').find(line=>line.startsWith('  const esc ='));
assert.ok(begin>=0&&end>begin&&helpers>=0&&helpersEnd>helpers&&escapeLine);
function view(brain){
  const root={innerHTML:'',querySelectorAll(){return [];}};
  const ctx={brain,$(){return root;},stamp(){return 'reported timestamp';},
    document:{querySelectorAll(){return [];}}};
  vm.runInNewContext(escapeLine+'\n'+source.slice(helpers,helpersEnd)+source.slice(begin,end)+'\nrenderRecent();',ctx,{timeout:1000});
  return root.innerHTML;
}
const cycle={cycle_id:'synthetic-cycle',goal:'Synthetic goal',created_at:'2026-01-01T00:00:00Z'};
test('unknown history is different from actual empty history',()=>{
  assert.match(view(undefined),/Stored cycle history unavailable/);
  assert.match(view({recent:null}),/Stored cycle history unavailable/);
  assert.match(view({recent:[]}),/No stored cycles yet/);
});
test('missing metrics do not display zero',()=>{
  const html=view({recent:[cycle]});
  assert.match(html,/confidence unavailable · unavailable memories · unavailable world entities · unavailable risk note\(s\)/);
});
test('known zero values remain zero',()=>{
  const html=view({recent:[{...cycle,confidence:0,memory_recall:{count:0},world_context:{relevant_entities:[]},risks:[]}]});
  assert.match(html,/confidence 0% · 0 memories · 0 world entities · 0 risk note\(s\)/);
});
test('malformed rows do not hide valid stored history or create empty navigation IDs',()=>{
  const html=view({recent:[null,{cycle_id:null},cycle]});
  assert.match(html,/Some stored cycle entries unavailable/);
  assert.match(html,/data-cycle="synthetic-cycle"/);
  assert.doesNotMatch(html,/data-cycle="(?:null|undefined|)"/);
});

test('duplicate cycle IDs are withheld rather than presenting ambiguous history navigation',()=>{
  const html=view({recent:[cycle,{...cycle,goal:'Second copy'},{...cycle,cycle_id:'different-cycle'}]});
  assert.match(html,/Some stored cycle entries unavailable/);
  assert.doesNotMatch(html,/data-cycle="synthetic-cycle"/);
  assert.match(html,/data-cycle="different-cycle"/);
});

test('ambiguous or absent history lookup returns no current stored cycle',()=>{
  const sourceText=source.slice(helpers,helpersEnd)+'\nfindUniqueStoredCycle("synthetic-cycle")';
  const lookup=brain=>vm.runInNewContext(sourceText,{brain},{timeout:1000});
  assert.equal(lookup({recent:[cycle,cycle]}),null);
  assert.equal(lookup({recent:null}),null);
  assert.equal(lookup({recent:[null,cycle]}),cycle);
});

test('read-only history entries are native non-submit buttons with a focus style',()=>{
  const html=view({recent:[cycle]});
  assert.match(html,/<button type="button" class="recent-cycle" data-cycle="synthetic-cycle">/);
  assert.match(html,/<\/button>/);
  const route=readFileSync(path.join(__dirname,'../apps/master-system/web/routes/master/brain/index.html'),'utf8');
  assert.match(route,/\.recent-cycle:focus-visible\{[^}]*outline:/);
  assert.match(route,/id="recent-cycles"[^>]*tabindex="-1"/);
});

test('a refreshed history view retains focus by exact visible identity or its list fallback',()=>{
  const previous={dataset:{cycle:'synthetic-cycle'}};
  const chosen={dataset:{cycle:'synthetic-cycle'},focus(){focused='same';}};
  const unrelated={dataset:{cycle:'different-cycle'},focus(){focused='unrelated';}};
  let focused=null;
  const panel={innerHTML:'',contains(el){return el===previous;},querySelectorAll(){return [chosen,unrelated];},
    focus(){focused='panel';}};
  const ctx={brain:{recent:[cycle]},$(){return panel;},stamp(){return 'timestamp';},
    document:{activeElement:previous}};
  const snippet='(()=>{'+escapeLine+'\n'+source.slice(helpers,helpersEnd)+source.slice(begin,end)+'\nrenderRecent();})()';
  vm.runInNewContext(snippet,ctx,{timeout:1000});
  assert.equal(focused,'same');
  focused=null;
  ctx.brain={recent:null};
  vm.runInNewContext(snippet,ctx,{timeout:1000});
  assert.equal(focused,'panel');
  focused=null;
  ctx.document.activeElement={dataset:{cycle:'other'}};
  vm.runInNewContext(snippet,ctx,{timeout:1000});
  assert.equal(focused,null);
});
