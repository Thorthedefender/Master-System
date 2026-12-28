'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../apps/master-system/web/assets/notifications.js'), 'utf8');
const me = {ok:true,session:{device_id:'fixture-device',role:'fixture',device_name:'Test device',capabilities:[]}};
const rows = [
  {notification_id:'n1',created_at:100,acknowledged_at:null,severity:'warning',title:'Printer paper',body:'Desk needs paper',event_type:'desk.notice',entity_ref:'desk'},
  {notification_id:'n2',created_at:101,acknowledged_at:200,severity:'info',title:'Doors open',body:'Hall ready',event_type:'hall.notice',entity_ref:null},
  {notification_id:'n3',created_at:102,acknowledged_at:null,severity:'critical',title:'Room capacity',body:'Check hall',event_type:'hall.notice',entity_ref:'room-A'}
];
const inbox = items => ({ok:true,count:items.length,items});
const settle = () => new Promise(resolve=>setImmediate(resolve));
function harness() {
  const ids = new Map(), requests = [], posts = [], timers = [];
  function node(id) {
    if (!ids.has(id)) ids.set(id,{value:['inbox-state','inbox-severity'].includes(id)?'all':'',textContent:'',innerHTML:'',className:'',disabled:false});
    return ids.get(id);
  }
  const document = {hidden:false,getElementById:node,querySelectorAll:()=>[]};
  const fetch = (url,opts={}) => {
    if(opts.method==='POST'){posts.push(url);throw Error('POST forbidden in read-only fixture');}
    return new Promise((resolve,reject)=>requests.push({url,resolve,reject}));
  };
  const context={document,fetch,setInterval:(fn,ms)=>{timers.push({fn,ms});return timers.length;},Date,URLSearchParams,console};
  vm.runInNewContext(source,context,{filename:'notifications.js'});
  function take() {
    assert.equal(requests.length,2);
    const pair=requests.splice(0,2);
    assert.deepEqual(pair.map(x=>x.url),['/api/connector/me','/api/connector/notifications?limit=200']);
    return pair;
  }
  const resolve=(pair,who=me,box=inbox(rows))=>{pair[0].resolve({ok:true,json:async()=>who});pair[1].resolve({ok:true,json:async()=>box})};
  return {node,requests,posts,take,resolve,document,tick:()=>{assert.equal(timers.length,1);assert.equal(timers[0].ms,10000);timers[0].fn();}};
}
const check = async (name,fn) => {try{await fn();console.log('PASS '+name);return true;}catch(e){console.log('FAIL '+name+' '+e.message);return false;}};
const loaded=async()=>{const h=harness();h.resolve(h.take());await settle();return h;};
(async()=>{
 const results=[];
 results.push(await check('loaded count, unread and urgent totals',async()=>{const h=await loaded();assert.equal(h.node('m-visible').textContent,3);assert.equal(h.node('m-unread').textContent,2);assert.equal(h.node('m-urgent').textContent,2);assert.match(h.node('inbox-results').textContent,/Showing 3 of 3 loaded/);assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('case-insensitive local search across title/body/type/reference',async()=>{const h=await loaded();h.node('inbox-query').value='  PAPER ';h.node('inbox-query').oninput();assert.match(h.node('items').innerHTML,/Printer paper/);assert.doesNotMatch(h.node('items').innerHTML,/Room capacity/);h.node('inbox-query').value='room-A';h.node('inbox-query').oninput();assert.match(h.node('items').innerHTML,/Room capacity/);assert.doesNotMatch(h.node('items').innerHTML,/Printer paper/);assert.equal(h.requests.length,0);}));
 results.push(await check('state and severity intersect with search',async()=>{const h=await loaded();h.node('inbox-state').value='unread';h.node('inbox-severity').value='critical';h.node('inbox-query').value='hall';h.node('inbox-query').oninput();assert.match(h.node('items').innerHTML,/Room capacity/);assert.doesNotMatch(h.node('items').innerHTML,/Doors open|Printer paper/);assert.match(h.node('inbox-results').textContent,/Showing 1 of 3 loaded/);assert.equal(h.node('m-visible').textContent,3);}));
 results.push(await check('acknowledged filter and clear',async()=>{const h=await loaded();h.node('inbox-state').value='acked';h.node('inbox-state').onchange();assert.match(h.node('items').innerHTML,/Doors open/);assert.doesNotMatch(h.node('items').innerHTML,/Room capacity/);assert.equal(h.node('ack-all').disabled,true);h.node('inbox-clear').onclick();assert.equal(h.node('inbox-state').value,'all');assert.match(h.node('items').innerHTML,/Room capacity/);assert.equal(h.node('ack-all').disabled,false);}));
 results.push(await check('filter no-match distinguished from empty inbox',async()=>{const h=await loaded();h.node('inbox-query').value='zzz';h.node('inbox-query').oninput();assert.match(h.node('items').innerHTML,/No loaded notifications match/);assert.equal(h.node('m-visible').textContent,3);h.node('refresh').onclick();h.resolve(h.take(),me,inbox([]));await settle();assert.match(h.node('items').innerHTML,/No notifications returned/);assert.equal(h.node('m-visible').textContent,0);}));
 results.push(await check('filter blocks broad acknowledgment without POST',async()=>{const h=await loaded();h.node('inbox-severity').value='critical';h.node('inbox-severity').onchange();assert.equal(h.node('ack-all').disabled,true);await h.node('ack-all').onclick();assert.equal(h.posts.length,0);}));
 results.push(await check('loading state withholds previous data and controls',async()=>{const h=await loaded();h.node('refresh').onclick();assert.equal(h.node('status').textContent,'LOADING');assert.equal(h.node('m-visible').textContent,'—');assert.doesNotMatch(h.node('items').innerHTML,/Printer paper/);assert.equal(h.node('ack-all').disabled,true);await h.node('ack-all').onclick();assert.equal(h.posts.length,0);}));
 results.push(await check('malformed successful response not falsely empty or online',async()=>{const h=await loaded();h.node('refresh').onclick();h.resolve(h.take(),me,{ok:true,count:0});await settle();assert.equal(h.node('status').textContent,'OFFLINE');assert.equal(h.node('m-visible').textContent,'—');assert.equal(h.node('ack-all').disabled,true);}));
 results.push(await check('missing session not falsely online',async()=>{const h=harness();h.resolve(h.take(),{ok:true,session:null});await settle();assert.equal(h.node('status').textContent,'OFFLINE');assert.equal(h.node('m-visible').textContent,'—');assert.doesNotMatch(h.node('items').innerHTML,/Printer paper/);}));
 results.push(await check('duplicate record or inconsistent count rejected',async()=>{const h=harness();h.resolve(h.take(),me,inbox([rows[0],rows[0]]));await settle();assert.equal(h.node('status').textContent,'OFFLINE');h.node('refresh').onclick();h.resolve(h.take(),me,{ok:true,count:7,items:rows});await settle();assert.equal(h.node('status').textContent,'OFFLINE');assert.equal(h.node('m-unread').textContent,'—');}));
 results.push(await check('older response cannot overwrite newer result',async()=>{const h=harness();const old=h.take();h.node('refresh').onclick();h.resolve(h.take(),me,inbox([rows[2]]));await settle();h.resolve(old,me,inbox([rows[0]]));await settle();assert.match(h.node('items').innerHTML,/Room capacity/);assert.doesNotMatch(h.node('items').innerHTML,/Printer paper/);}));
 results.push(await check('older failure cannot erase newer valid result',async()=>{const h=harness();const old=h.take();h.node('refresh').onclick();h.resolve(h.take(),me,inbox([rows[2]]));await settle();old[0].reject(Error('old failure'));old[1].reject(Error('old failure'));await settle();assert.equal(h.node('status').textContent,'ONLINE');assert.match(h.node('items').innerHTML,/Room capacity/);}));
 results.push(await check('search remains local and retained on current refresh',async()=>{const h=await loaded();h.node('inbox-query').value='paper';h.node('inbox-query').oninput();h.node('refresh').onclick();h.resolve(h.take(),me,inbox(rows));await settle();assert.match(h.node('items').innerHTML,/Printer paper/);assert.doesNotMatch(h.node('items').innerHTML,/Room capacity/);assert.equal(h.node('ack-all').disabled,true);assert.equal(h.posts.length,0);}));
 results.push(await check('loaded result ceiling and invalid read state fail closed',async()=>{const h=harness();h.resolve(h.take(),me,inbox(Array.from({length:201},(_,i)=>({...rows[0],notification_id:'x'+i}))));await settle();assert.equal(h.node('status').textContent,'OFFLINE');h.node('refresh').onclick();h.resolve(h.take(),me,inbox([{...rows[0],acknowledged_at:'200'}]));await settle();assert.equal(h.node('status').textContent,'OFFLINE');}));
 results.push(await check('background timer does not duplicate in-flight refresh',async()=>{const h=harness();const original=h.take();for(let i=0;i<8;i++)h.tick();assert.equal(h.requests.length,0);h.resolve(original);await settle();assert.equal(h.node('status').textContent,'ONLINE');h.tick();h.resolve(h.take());await settle();assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('hidden page skips automatic refresh, visible page resumes',async()=>{const h=await loaded();h.document.hidden=true;h.tick();h.tick();assert.equal(h.requests.length,0);assert.equal(h.node('status').textContent,'ONLINE');h.document.hidden=false;h.tick();h.resolve(h.take());await settle();assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('timer waits for older outstanding manual refresh without losing current view',async()=>{const h=harness();const old=h.take();h.node('refresh').onclick();h.resolve(h.take(),me,inbox([rows[2]]));await settle();h.tick();assert.equal(h.requests.length,0);assert.match(h.node('items').innerHTML,/Room capacity/);h.resolve(old,me,inbox([rows[0]]));await settle();h.tick();h.resolve(h.take());await settle();assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('failed refresh releases background gate',async()=>{const h=harness();const failed=h.take();failed[0].reject(Error('fixture transport unavailable'));failed[1].reject(Error('fixture transport unavailable'));await settle();assert.equal(h.node('status').textContent,'OFFLINE');h.tick();h.resolve(h.take());await settle();assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('a single failed read does not release gate while companion read is outstanding',async()=>{const h=harness();const pair=h.take();pair[0].reject(Error('fixture session unavailable'));await settle();assert.equal(h.node('status').textContent,'OFFLINE');h.tick();assert.equal(h.requests.length,0);pair[1].resolve({ok:true,json:async()=>inbox(rows)});await settle();h.tick();h.resolve(h.take());await settle();assert.equal(h.node('status').textContent,'ONLINE');}));
 results.push(await check('HTTP error detail does not enter the operator view',async()=>{const h=harness();const pair=h.take();pair[0].resolve({ok:false,status:503,statusText:'fixture-private-status',json:async()=>({detail:'fixture-private-http-detail'})});pair[1].resolve({ok:true,json:async()=>inbox(rows)});await settle();assert.equal(h.node('status').textContent,'OFFLINE');assert.equal(h.node('message').textContent,'Notification relay unavailable.');assert.doesNotMatch(h.node('message').textContent,/fixture-private/);assert.equal(h.node('ack-all').disabled,true);}));
 results.push(await check('transport exception text does not enter the operator view',async()=>{const h=harness();const pair=h.take();pair[0].reject(Error('fixture-private-transport-detail'));pair[1].resolve({ok:true,json:async()=>inbox(rows)});await settle();assert.equal(h.node('status').textContent,'OFFLINE');assert.equal(h.node('message').textContent,'Notification relay unavailable.');assert.doesNotMatch(h.node('message').textContent,/fixture-private/);}));
 results.push(await check('malformed timestamp is unavailable rather than echoed',async()=>{const h=harness();h.resolve(h.take(),me,inbox([{...rows[0],created_at:'fixture-private-date'}]));await settle();assert.equal(h.node('status').textContent,'ONLINE');assert.doesNotMatch(h.node('items').innerHTML,/fixture-private-date/);assert.match(h.node('items').innerHTML,/—/);assert.match(h.node('items').innerHTML,/Printer paper/);assert.equal(h.posts.length,0);}));
 console.log(results.filter(Boolean).length+'/'+results.length+' passed');if(results.some(x=>!x))process.exitCode=1;
})();
