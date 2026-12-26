# PR37-149 — redacted decision timeline

Existing redacted Brain Center history now includes a bounded local SQLite read snapshot of decision revision, proposal validity, matching rejection, correction/supersession, pause/cancellation, deferred status, recorded approval count and matching configured unexpired grant count. Dependency graph uses ordinal numbers instead of raw step or target identifiers. Checkpoint holds appear per step. UI shows HOLD for unavailable, historical or current-local-only information; no actual native outcome or authority is inferred. Feedback display no longer claims quarantined declared-plan feedback was learned. No new route or database schema. Partial: current source revalidation and independent actual-effect evidence are unavailable, and browser integration has not been executed. Six regression methods added, unexecuted.
## Read-only presentation repair — 2026-12-25

The existing Brain Center renderer now labels absent, unknown and recognized review-display values distinctly. It presents only the known revision format, validity vocabulary, queue state and safe integer pause generation; missing or unfamiliar values display as unavailable. A recorded hold remains a hold; no authority or outcome changes, new endpoints, database writes or network operations were added.

Local verification: `node --check apps/master-system/web/assets/brain.js` and `node --test tests/test_pr37_decision_timeline_render.js` (7/7 passed). The tests evaluate only the isolated read-only rendering function with synthetic snapshots, not the application bootstrap or network handlers. PR37-149 remains PARTIAL_VALIDATION_PENDING: browser integration, live-source verification, independent effects and formal acceptance are not demonstrated by these checks.

## Observation-summary display repair — 2026-12-25

Brain Center’s six summary tiles previously converted missing counts to zero, and the enabled-rules tile could display success styling even when no count was available. The read-only renderer now distinguishes unavailable or malformed counters from a real measured zero. Only nonnegative safe-integer counts display as numbers; activity styling is reserved for positive known counts, not a claim of live health. A partial snapshot retains its known counts.

Local reproduction: four isolated renderer cases failed against the previous version. After the change, `node --check apps/master-system/web/assets/brain.js` passed and `node --test tests/test_pr37_summary_metric_render.js tests/test_pr37_decision_timeline_render.js` passed 11/11 (four new, seven existing). Synthetic inputs only; the application, service integrations, network handlers and database were not executed. This supports truthful presentation of PR37-031/149 observations, not a new transaction or acceptance promotion.

A failed current refresh also marks the six summary tiles unavailable instead of retaining stale numeric values or green activity styling while the status says Offline. An older failed refresh cannot clear a newer view. Two additional isolated refresh-render tests use synthetic rejected promises and stubbed view callbacks (no network or application bootstrap); before the fix one failed and one passed, afterwards both passed. Combined syntax and 13/13 display tests passed, without modifying source data or request destinations.

## Decision-cycle evidence display repair — 2026-12-25

Live and historical cycle cards now distinguish a missing/invalid confidence or prediction-error value from a real zero. Missing world-model count and mutation declarations display as unavailable/unknown, rather than silently asserting zero or no mutation. No risk observation is not equivalent to a known empty list. Approval flags are rendered as reported boolean claims or UNKNOWN, never inferred from truthiness; the existing executable-NO label, decision holds and authority logic are unchanged.

Four focused presentation scenarios reproduced the earlier misleading labels. Six isolated cycle rendering cases and the previous thirteen display cases passed (19/19); syntax check passed. The tests use only synthetic data and stubbed DOM/view callbacks. No operational decision, permission, execution, network, database, or transaction status change.

## Exact local review revision and dependency display — 2026-12-25

The timeline retains its compact revision prefix but adds a native expandable full SHA-256 for a validated local snapshot so two displayed prefixes cannot be mistaken for the same revision. No digest is shown for an invalid or historical snapshot. The bounded ordinal dependency list now shows a summary of recorded mandatory/optional steps and reconciliation holds; it does not infer execution or actual outcomes. Step status labels are readable words. All existing HOLD and authority checks remain unchanged.

New tests reproduce the missing exact revision and dependency summary (two failures before the change); three new focused cases and nineteen existing presentation cases passed, 22/22 total. Node syntax check passed. Synthetic view-only tests do not establish live source or postcondition verification, browser integration, or transaction acceptance.

## Stored history list repair — 2026-12-25

The recent-cycle list distinguishes unavailable history from a known empty list and missing/invalid counters from known zero values. It retains valid rows while visibly withholding malformed or duplicate IDs, and read-only stored-cycle lookup requires a unique matching record before showing that timeline. Existing navigation and HOLD behavior remain intact; no new endpoints, grants or effects are introduced.

Three initial focused cases reproduced the old incorrect display or null-row failure, while the true-zero case was already correct. Six isolated history display/lookup cases plus twenty-two existing presentation checks passed (28/28), and JavaScript syntax passed. All inputs are synthetic; no browser bootstrap, live service or network handlers ran. PR37-149 remains partial, not a live verification or acceptance claim.

## Keyboard access to stored review history — 2026-12-25

The stored-cycle history tiles are native non-submit buttons rather than pointer-only divs, with visible focus styling and a named programmatic focus fallback. The read-only history refresh preserves an existing keyboard position by exact visible cycle identity; if that identity is no longer available, focus returns to the history group, not another cycle. Focus outside the group is not moved. The same local history-display callback is retained without new authority or requests.

The native-button regression failed against previous markup. Two new isolated markup/focus cases and twenty-eight existing presentation cases passed (30/30), syntax check passed. The tests use stubbed DOM callbacks and static markup; actual keyboard/browser acceptance still requires separate verification. PR37-149 remains partial.

### Deferred browser validation (owner-directed, 2026-12-25)

The isolated offline browser witness was prepared but not executed: the
cloud Chromium executable was missing, and the owner-approved official
Playwright browser download returned HTTP 403. No actual browser checks
passed or failed; the existing 30/30 isolated display checks remain the
only current presentation evidence. Per owner direction, defer the
browser witness until an available approved browser can run it. No
transaction acceptance, authority or live service health is inferred.
