'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../apps/master-system/web/assets/fabric-lineage.js'),'utf8');
function fixture(raw){
 const writes=[];
 const storage={getItem:()=>raw,setItem:(...args)=>writes.push(args)};
 const context=vm.createContext({localStorage:storage});
 const a=source.indexOf('  function loadLayout(){'),b=source.indexOf('  function saveLayout(){',a);
 assert.ok(a>=0&&b>a);
 // Isolate only the layout reader. No graph data, real storage, HTTP,
 // application bootstrap, pointer handlers or operational workflow.
 vm.runInContext("const LAYOUT_KEY='fixture'; let positions=new Map();\n"+source.slice(a,b)+"\nloadLayout(); globalThis.result=JSON.stringify(Object.fromEntries(positions));",context);
 return {positions:JSON.parse(context.result),writes};
}
test('valid fractional and zero coordinates survive with no storage writes',()=>{
 const f=fixture('{"one":{"x":0,"y":-12.5},"two":{"x":123.75,"y":10}}');
 assert.deepEqual(f.positions,{one:{x:0,y:-12.5},two:{x:123.75,y:10}});
 assert.deepEqual(f.writes,[]);
});
test('malformed entry does not discard a valid sibling',()=>{
 const f=fixture('{"good":{"x":12,"y":34},"bad":null}');
 assert.deepEqual(f.positions,{good:{x:12,y:34}});
});
test('coercible strings and incomplete coordinates do not pin nodes to an artificial origin',()=>{
 const f=fixture('{"string":{"x":"4","y":8},"missing":{"x":3},"bool":{"x":false,"y":1},"valid":{"x":0,"y":0}}');
 assert.deepEqual(f.positions,{valid:{x:0,y:0}});
});
test('outlying and non-finite coordinates never enter the visible graph layout',()=>{
 const f=fixture('{"overflow":{"x":1e400,"y":2},"extreme":{"x":1e100,"y":0},"good":{"x":1,"y":2}}');
 assert.deepEqual(f.positions,{good:{x:1,y:2}});
});
test('arrays and malformed top-level storage are not node position maps',()=>{
 assert.deepEqual(fixture('[{"x":3,"y":4}]').positions,{});
 assert.deepEqual(fixture('not JSON').positions,{});
 assert.deepEqual(fixture('null').positions,{});
});
test('blank node identity is ignored and others preserved',()=>{
 assert.deepEqual(fixture('{"":{"x":1,"y":2},"ok":{"x":2,"y":3}}').positions,{ok:{x:2,y:3}});
});

// Pointer fixtures exercise only local layout/selection; no graph endpoint,
// actual browser, persistent user data or service invocation.
function pointerFixture(){
 const handlers=(dataset={})=>({dataset,events:{},classList:{add(){},remove(){}},
   addEventListener(name,fn){this.events[name]=fn;},setPointerCapture(){},
   fire(name,event){this.events[name]?.(event);}});
 const a=handlers({nodeId:'a'}),b=handlers({nodeId:'b'}),svg=handlers();
 svg.createSVGPoint=()=>({x:0,y:0,matrixTransform(){return {x:this.x,y:this.y}}});
 svg.getScreenCTM=()=>({inverse:()=>({})});
 const observed={writes:0,render:0,geometry:0,transform:0};
 const doc={querySelectorAll:q=>q.includes('[data-node-id]')?[a,b]:[a,b]};
 const context=vm.createContext({document:doc,obs:observed,svg});
 const start=source.indexOf('  function bindNodes(){'),end=source.indexOf('  function renderGeometry(){',start);
 assert.ok(start>=0&&end>start);
 vm.runInContext(`const $=()=>svg;let positions=new Map([['a',{x:10,y:20}],['b',{x:30,y:40}]]);
 let view={x:0,y:0,scale:1},pointer=null,selected=null,suppressedNodeClick=null;
 function saveLayout(){obs.writes++}function render(){obs.render++}
 function renderGeometry(){obs.geometry++}function applyTransform(){obs.transform++}
 `+source.slice(start,end)+`
 bindNodes();initInteractions();globalThis.snapshot=()=>JSON.stringify({positions:Object.fromEntries(positions),view,pointer,selected});`,context);
 const ev=(id=1,x=0,y=0,button=0,detail=1)=>({pointerId:id,clientX:x,clientY:y,button,detail,
  target:{closest:()=>null},stopPropagation(){},preventDefault(){}});
 return {a,b,svg,observed,ev,snap:()=>JSON.parse(context.snapshot())};
}
test('ordinary click selects node without writing layout',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointerup',f.ev());
 f.a.fire('click',f.ev());assert.equal(f.snap().selected,'a');assert.equal(f.observed.writes,0);
});
test('completed drag saves exactly once without selecting node',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,10,5));
 f.svg.fire('pointerup',f.ev(1,10,5));f.a.fire('click',f.ev(1,10,5));
 assert.deepEqual(f.snap().positions.a,{x:20,y:25});assert.equal(f.observed.writes,1);assert.equal(f.snap().selected,null);
});
test('a new deliberate click after drag remains usable',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,10,5));
 f.svg.fire('pointerup',f.ev(1,10,5));f.a.fire('click',f.ev());
 f.a.fire('pointerdown',f.ev());f.svg.fire('pointerup',f.ev());f.a.fire('click',f.ev());
 assert.equal(f.snap().selected,'a');assert.equal(f.observed.writes,1);
});
test('cancelled move restores prior layout without writing',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,10,5));
 f.svg.fire('pointercancel',f.ev(1,10,5));assert.deepEqual(f.snap().positions.a,{x:10,y:20});
 assert.equal(f.observed.writes,0);assert.equal(f.snap().pointer,null);
});
test('unrelated pointer moves and releases cannot alter active drag',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(2,100,100));
 f.svg.fire('pointerup',f.ev(2,100,100));assert.deepEqual(f.snap().positions.a,{x:10,y:20});
 assert.ok(f.snap().pointer);f.svg.fire('pointermove',f.ev(1,10,5));f.svg.fire('pointerup',f.ev(1));
 assert.deepEqual(f.snap().positions.a,{x:20,y:25});assert.equal(f.observed.writes,1);
});
test('secondary pointer cannot replace active node drag',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.b.fire('pointerdown',f.ev(2));
 f.svg.fire('pointermove',f.ev(1,10,5));f.svg.fire('pointerup',f.ev(1));
 assert.deepEqual(f.snap().positions.a,{x:20,y:25});assert.deepEqual(f.snap().positions.b,{x:30,y:40});
});
test('non-primary button is not a layout gesture',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev(1,0,0,2));f.svg.fire('pointermove',f.ev(1,10,5));
 f.svg.fire('pointerup',f.ev());assert.deepEqual(f.snap().positions.a,{x:10,y:20});assert.equal(f.observed.writes,0);
});
test('small pointer jitter on click does not nudge layout',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,1,1));f.svg.fire('pointerup',f.ev());
 assert.deepEqual(f.snap().positions.a,{x:10,y:20});assert.equal(f.observed.writes,0);
});
test('cancelled pan restores local transform',()=>{
 const f=pointerFixture();f.svg.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,100,50));
 f.svg.fire('pointercancel',f.ev());assert.deepEqual(f.snap().view,{x:0,y:0,scale:1});
});
test('lost pointer capture discards incomplete gesture',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,20,15));
 f.svg.fire('lostpointercapture',f.ev());assert.deepEqual(f.snap().positions.a,{x:10,y:20});assert.equal(f.snap().pointer,null);assert.equal(f.observed.writes,0);
});
test('completed pan keeps its new viewport without layout persistence',()=>{
 const f=pointerFixture();f.svg.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,100,50));f.svg.fire('pointerup',f.ev(1));
 assert.deepEqual(f.snap().view,{x:100,y:50,scale:1});assert.equal(f.observed.writes,0);assert.equal(f.snap().pointer,null);
});
test('normal pointer release followed by lost capture does not roll back or persist twice',()=>{
 const f=pointerFixture();f.a.fire('pointerdown',f.ev());f.svg.fire('pointermove',f.ev(1,10,5));
 f.svg.fire('pointerup',f.ev(1));f.svg.fire('lostpointercapture',f.ev(1));
 assert.deepEqual(f.snap().positions.a,{x:20,y:25});assert.equal(f.observed.writes,1);
});
