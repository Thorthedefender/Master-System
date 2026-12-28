// PR37-388: local display, no browser/network/runtime or user data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {review, bind} = require('../apps/master-system/web/assets/recovery-evidence.js');
const receipt = JSON.parse(fs.readFileSync(require('node:path').join(__dirname,'fixtures/pr51_recovery_evidence_synthetic.json'), 'utf8'));
const now = Date.parse(receipt.completed_at_utc) + 6000;
const run = (data = receipt, clock = now) => review(JSON.stringify(data), clock);
test('actual fixture receipt displays explicitly unverified local age', () => {
  assert.deepEqual(run(), {state:'claimed_local_pass',reason:'Local fixture claims pass; origin not independently verified.',ageSeconds:6});
});
test('absent, malformed and oversized input held', () => {
  for (const raw of ['', '{', 'x'.repeat(16385)]) assert.equal(review(raw,now).state,'held');
});
test('live scope and host acceptance never inherited', () => {
  for (const k of ['live_host_verified','persistent_owner_restore_performed','restore_authorized','promotion_supported'])
    assert.equal(run({...receipt,[k]:true}).state,'held');
  assert.equal(run({...receipt,host_acceptance:{...receipt.host_acceptance,status:'passed'}}).state,'held');
});
test('missing or failed restore proof never passes', () => {
  for (const k of ['source_preserved','row_parity','schema_metadata_parity','separate_persistent_fixture_target'])
    assert.equal(run({...receipt,[k]:false}).state,'held');
  for (const k of ['source_integrity','destination_integrity','status'])
    assert.equal(run({...receipt,[k]:'held'}).state,'held');
  assert.equal(run({...receipt,manifest_sha256:'unknown'}).state,'held');
});
test('unknown, impossible, future timestamps and invalid review clock held', () => {
  for (const timestamp of [undefined, '2026-02-30T00:00:00Z','2999-01-01T00:00:00Z'])
    assert.equal(run({...receipt,completed_at_utc:timestamp}).state,'held');
  assert.equal(run(receipt,NaN).state,'held');
});
test('historical age shown but no independent readiness implied', () => {
  const result=run(receipt,now+86400000);
  assert.equal(result.ageSeconds,86406);
  assert.equal(result.state,'claimed_local_pass');
});
test('native page IDs bind and input edit/clear invalidates earlier result', () => {
  const ids=['recovery-evidence','recovery-receipt','recovery-result','recovery-clear','recovery-review'];
  const html=fs.readFileSync(require('node:path').join(__dirname,'../apps/master-system/web/routes/master/backups/index.html'),'utf8');
  const nodes=Object.fromEntries(ids.map(id=>[id,{value:'',textContent:''}]));
  for (const id of ids) assert.match(html,new RegExp('id="'+id+'"'));
  assert.match(html,/src="\/assets\/recovery-evidence\.js"/);
  bind({getElementById:id=>nodes[id]},()=>now);
  nodes['recovery-receipt'].value=JSON.stringify(receipt);
  nodes['recovery-review'].onclick();
  assert.match(nodes['recovery-result'].textContent,/6 seconds.*Host readiness held/);
  nodes['recovery-receipt'].value='invalid';
  nodes['recovery-receipt'].oninput();
  assert.match(nodes['recovery-result'].textContent,/Restore proof unknown/);
  nodes['recovery-review'].onclick();
  assert.match(nodes['recovery-result'].textContent,/Malformed receipt/);
  nodes['recovery-clear'].onclick();
  assert.equal(nodes['recovery-receipt'].value,'');
  assert.match(nodes['recovery-result'].textContent,/Restore proof unknown/);
});
