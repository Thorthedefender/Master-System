/* Pure rendering checks: load only the view function, never the app bootstrap. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = readFileSync(path.join(__dirname, '../apps/master-system/web/assets/brain.js'), 'utf8');
const escapeLine = source.split('\n').find(line => line.startsWith('  const esc ='));
const start = source.indexOf('  function renderDecisionTimeline(t){');
const end = source.indexOf('  function renderStoredCycle(id)', start);
assert.ok(escapeLine && start >= 0 && end > start, 'expected isolated renderer boundaries');
const render = vm.runInNewContext(
  escapeLine + '\n' + source.slice(start, end) + '\nrenderDecisionTimeline',
  Object.create(null),
  { timeout: 1000 }
);

function snapshot(overrides = {}) {
  return {
    schema: 'MSC-DECISION-TIMELINE-1.0',
    current_local_snapshot: true,
    execution_allowed: false,
    actual_outcome_verified: false,
    status: 'review_held',
    local_snapshot_atomic: true,
    current_source_revalidated: false,
    reviewer_authenticated_now: false,
    review_record_count: 1,
    configured_unexpired_review_count: 1,
    revoked_review_count: 0,
    grants_authority: false,
    native_verified_completed_count: 0,
    steps: [{number: 1, mandatory: true, status: 'not_verified', prerequisites: []}],
    revision_sha256: 'a'.repeat(64),
    validity: 'within_window',
    deferred_status: 'waiting',
    pause_generation: 3,
    local_source_withdrawal_status: 'no_local_withdrawal_detected',
    ...overrides,
  };
}

test('ordinary local-only view shows readable typed values and hold', () => {
  const output = render(snapshot());
  assert.match(output, /HOLD · review held/);
  assert.match(output, /Revision a{16} · proposal validity within window/);
  assert.match(output, /Deferred queue: waiting · pause generation: 3/);
  assert.match(output, /Verified native completion: 0\. Execution not authorized\./);
  assert.match(output, /Step 1 · mandatory/);
});

test('null queue and pause are explicitly distinguished from unavailable', () => {
  const output = render(snapshot({deferred_status: null, pause_generation: null}));
  assert.match(output, /Deferred queue: none recorded · pause generation: none recorded/);
});

test('missing values display unavailable rather than pretending no records', () => {
  const output = render(snapshot({
    revision_sha256: undefined, validity: undefined, deferred_status: undefined, pause_generation: undefined
  }));
  assert.match(output, /Revision unavailable · proposal validity unavailable/);
  assert.match(output, /Deferred queue: unavailable · pause generation: unavailable/);
});

test('an unknown display vocabulary is not shown as current status', () => {
  const output = render(snapshot({
    revision_sha256: 'pending revision', validity: 'future state',
    deferred_status: 'future queue', pause_generation: 'unconfirmed'
  }));
  assert.doesNotMatch(output, /pending revision|future state|future queue|unconfirmed/);
  assert.match(output, /Revision unavailable · proposal validity unavailable/);
  assert.match(output, /Deferred queue: unavailable · pause generation: unavailable/);
});

test('negative and noninteger pause values are unavailable', () => {
  for (const pause_generation of [-1, 1.5]) {
    assert.match(render(snapshot({pause_generation})), /pause generation: unavailable/);
  }
});

test('explicit known validity/queue states are readable', () => {
  const output = render(snapshot({validity: 'explicit_plan_missing', deferred_status: 'review_requested'}));
  assert.match(output, /proposal validity explicit plan missing/);
  assert.match(output, /Deferred queue: review requested/);
});

test('stale local snapshot stays on the existing unavailable hold card', () => {
  assert.match(render(snapshot({current_local_snapshot: false})), /HOLD · current decision status unavailable/);
  assert.match(render(null), /Historical candidate is not proof of current approval or completion/);
});

test('same revision prefix can be distinguished by exact reviewed digest', () => {
  const prefix='a'.repeat(16),first=prefix+'b'.repeat(48),second=prefix+'c'.repeat(48);
  const a=render(snapshot({revision_sha256:first})),b=render(snapshot({revision_sha256:second}));
  assert.match(a, /<summary>Full reported revision SHA-256<\/summary>/);
  assert.ok(a.includes(first));
  assert.ok(b.includes(second));
  assert.ok(!a.includes(second)&&!b.includes(first));
  assert.match(a,/Execution not authorized/);
});

test('invalid or historical revision is not exposed as a current exact digest', () => {
  const value='<invalid untrusted revision>';
  const invalid=render(snapshot({revision_sha256:value}));
  assert.doesNotMatch(invalid,/Full reported revision SHA-256|invalid untrusted revision/);
  const historical=render(snapshot({current_local_snapshot:false,revision_sha256:'b'.repeat(64)}));
  assert.doesNotMatch(historical,/Full reported revision SHA-256|b{64}/);
});

test('local dependency summary describes held steps without implying completion', () => {
  const output=render(snapshot({steps:[
    {number:1,mandatory:true,status:'reconciliation_held',prerequisites:[]},
    {number:2,mandatory:true,status:'not_verified',prerequisites:[1]},
    {number:3,mandatory:false,status:'reconciliation_held',prerequisites:[1,2]}
  ]}));
  assert.match(output,/Recorded steps: 3 · mandatory: 2 · optional: 1 · reconciliation holds: 2/);
  assert.match(output,/Prerequisites: 1, 2 · reconciliation held/);
  assert.match(output,/Verified native completion: 0/);
});
