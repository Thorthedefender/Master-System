/* Transient, manual synthetic receipt display. Does not verify receipt origin. */
(() => {
  'use strict';
  const MAX = 16384;
  const hash = /^[0-9a-f]{64}$/;
  const stamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
  const held = reason => ({ state: 'held', reason, ageSeconds: null });
  function review(raw, now) {
    if (typeof raw !== 'string' || !raw.trim() || raw.length > MAX)
      return held('No bounded local receipt reviewed.');
    let r;
    try { r = JSON.parse(raw); } catch (_) { return held('Malformed receipt.'); }
    if (!r || typeof r !== 'object' || Array.isArray(r) ||
        r.schema !== 'MSC-FIXTURE-RESTORE-DRILL-1.0' ||
        r.evidence_class !== 'synthetic_fixture' ||
        r.environment_class !== 'disposable_local_fixture' || r.workload_revision !== 1 ||
        r.live_host_verified !== false || r.persistent_owner_restore_performed !== false ||
        r.restore_authorized !== false || r.promotion_supported !== false ||
        r.host_acceptance?.status !== 'held' ||
        r.host_acceptance?.live_host_verified !== false ||
        r.host_acceptance?.host_acceptance_verified !== false ||
        r.evidence?.source !== 'fixture_restore_drill' ||
        r.evidence?.evidence_class !== 'synthetic_fixture' ||
        r.evidence?.environment_class !== 'disposable_local_fixture' ||
        r.evidence?.live_host_verified !== false)
      return held('Not a recognized synthetic-only restore receipt.');
    if (r.status !== 'passed' || r.source_integrity !== 'passed' ||
        r.destination_integrity !== 'passed' ||
        !['separate_persistent_fixture_target','source_preserved','row_parity','schema_metadata_parity']
          .every(key => r[key] === true) ||
        typeof r.archive_sha256 !== 'string' || !hash.test(r.archive_sha256) ||
        typeof r.manifest_sha256 !== 'string' || !hash.test(r.manifest_sha256))
      return held('Required local restore proof missing or not passed.');
    if (typeof r.completed_at_utc !== 'string' || !stamp.test(r.completed_at_utc) ||
        !Number.isSafeInteger(now) || now < 0)
      return held('Completion age unknown.');
    const completed = Date.parse(r.completed_at_utc);
    if (!Number.isFinite(completed) || completed > now ||
        new Date(completed).toISOString().replace('.000Z','Z') !== r.completed_at_utc)
      return held('Completion timestamp invalid or in the future.');
    return { state: 'claimed_local_pass', reason:'Local fixture claims pass; origin not independently verified.',
      ageSeconds: Math.floor((now - completed) / 1000) };
  }
  function bind(doc, clock = Date.now) {
    const get = id => doc.getElementById(id);
    if (!get('recovery-evidence')) return;
    const input = get('recovery-receipt'), result = get('recovery-result');
    function reset() { result.textContent = 'No local receipt reviewed. Restore proof unknown. Host readiness held.'; }
    input.oninput = reset;
    get('recovery-clear').onclick = () => { input.value = ''; reset(); };
    get('recovery-review').onclick = () => {
      const r = review(input.value, clock());
      result.textContent = r.reason + (r.ageSeconds === null ? '' :
        ' Claimed completion age at review: ' + r.ageSeconds + ' seconds.') + ' Host readiness held.';
    };
    reset();
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {review,bind};
  else bind(document);
})();
