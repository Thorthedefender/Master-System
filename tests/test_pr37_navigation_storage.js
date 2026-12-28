const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../apps/master-system/web/assets/msc-nav.js'), 'utf8');
const key = 'msc-safe-nav-history-v1';
function fixture({history=[], readDenied=false, writeDenied=false, denyWriteAfter=Infinity, storageDenied=false, pathname='/master/calendar'}={}) {
  const assignments=[], handlers={}, backHandlers={};
  let stored=JSON.stringify(history), writes=0;
  const nav={
    innerHTML:'', dataset:{},
    querySelector:()=>({addEventListener:(name,fn)=>{backHandlers[name]=fn;}})
  };
  const storage={
    getItem(k){assert.equal(k,key);if(readDenied)throw new Error('storage disabled');return stored;},
    setItem(k,v){assert.equal(k,key);if(writeDenied||writes++>=denyWriteAfter)throw new Error('quota');stored=v;}
  };
  const context={
    document:{querySelector:()=>nav,addEventListener:(name,fn)=>{handlers[name]=fn;}},
    location:{pathname,search:'',assign:target=>assignments.push(target)}
  };
  Object.defineProperty(context,'sessionStorage',{get(){if(storageDenied)throw new Error('storage blocked');return storage;}});
  vm.runInNewContext(source,context);
  return {nav,assignments,history:()=>JSON.parse(stored),back:()=>backHandlers.click({preventDefault(){}}),keyboard:()=>handlers.keydown({altKey:true,key:'ArrowLeft',preventDefault(){}})};
}
test('normal history retains the previous page and Back consumes it',()=>{
  const f=fixture({history:['/master/brain']});
  assert.deepEqual(f.history(),['/master/brain','/master/calendar']);
  f.back();assert.deepEqual(f.assignments,['/master/brain']);assert.deepEqual(f.history(),[]);
});
test('blocked storage accessor does not prevent rendering or Back',()=>{
  const f=fixture({storageDenied:true});
  assert.match(f.nav.innerHTML,/Calendar/); assert.equal(f.nav.dataset.normalized,'msc-primary-v2');
  f.back();assert.deepEqual(f.assignments,['/master/dashboard']);
});
test('quota failure does not hide menu or follow stale history',()=>{
  const f=fixture({history:['/master/brain'],writeDenied:true});
  assert.match(f.nav.innerHTML,/System/);f.back();
  assert.deepEqual(f.assignments,['/master/dashboard']);
  assert.deepEqual(f.history(),['/master/brain']);
});
test('read failure alone renders navigation and falls back safely',()=>{
  const f=fixture({readDenied:true});
  assert.match(f.nav.innerHTML,/Dashboard/);f.back();
  assert.deepEqual(f.assignments,['/master/dashboard']);
});
test('keyboard Back works even when storage is blocked',()=>{
  const f=fixture({storageDenied:true});
  f.keyboard();assert.deepEqual(f.assignments,['/master/dashboard']);
});
test('storage remains bounded to forty entries',()=>{
  const entries=Array.from({length:40},(_,i)=>'/master/dashboard?fixture='+i);
  const f=fixture({history:entries});
  assert.equal(f.history().length,40);
  assert.equal(f.history()[0],entries[1]);
  assert.equal(f.history()[39],'/master/calendar');
});

test('Back returns to Dashboard if persistence fails after initial success',()=>{
  const f=fixture({history:['/master/brain'],denyWriteAfter:1});
  assert.deepEqual(f.history(),['/master/brain','/master/calendar']);
  f.back();assert.deepEqual(f.assignments,['/master/dashboard']);
  assert.deepEqual(f.history(),['/master/brain','/master/calendar']);
});
test('keyboard Back consumes previous page when storage is available',()=>{
  const f=fixture({history:['/master/brain']});
  f.keyboard();assert.deepEqual(f.assignments,['/master/brain']);assert.deepEqual(f.history(),[]);
});
