// Run with node tests/ingest/test_pr36_dashboard_counts.js.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.resolve(__dirname, '../../apps/master-system/web/assets/ingest.js'), 'utf8');
const start = source.indexOf('  function renderCounts() {');
const end = source.indexOf('  function workflowLabel', start);
assert(start >= 0 && end > start, 'dashboard renderCounts contract missing');
const elements = new Map();
const state = {summary:{},ready:[],deliveries:[]};
const $ = id => {
  if (!elements.has(id)) elements.set(id,{});
  return elements.get(id);
};
const n = (...keys) => {
  for (const key of keys) if (state.summary[key] !== undefined) return Number(state.summary[key]) || 0;
  return 0;
};
const render = vm.runInNewContext(source.slice(start,end) + '\nrenderCounts', {state,$,n});

state.summary={artifacts_active_review_required:2,artifacts_active_quarantine:3,artifacts_review_required:1493};
render();
assert.equal($('review-total').textContent,'2');
assert.equal($('quarantine-total').textContent,'3');
assert.equal($('historical-review-total').textContent,'1493');

state.summary={artifacts_review_required:1493};
render();
assert.equal($('review-total').textContent,'—');
assert.equal($('quarantine-total').textContent,'—');
assert.equal($('historical-review-total').textContent,'1493');

state.summary={artifacts_active_review_required:0,artifacts_active_quarantine:-2,artifacts_review_required:'999'};
render();
assert.equal($('review-total').textContent,'0');
assert.equal($('quarantine-total').textContent,'—');
assert.equal($('historical-review-total').textContent,'—');

console.log('3 dashboard count fixtures passed');
