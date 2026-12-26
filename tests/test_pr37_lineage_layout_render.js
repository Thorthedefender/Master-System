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
