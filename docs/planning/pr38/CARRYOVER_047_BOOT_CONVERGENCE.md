# PR37-047 carryover — isolated bootstrap convergence

**Local engineering closure.** Acceptance: repeated isolated boot from same state yields equivalent stable snapshot. Existing offline comparator intentionally projects bounded master.db data, not the whole system or live host. Immutable exclusion map/tuple values and independent report copies now prevent a caller mutating the exclusion configuration or suppressing later drift.

Validation: exact original four synthetic shared-bootstrap tests plus one new exclusion policy/report independence test, 5/5. Actual startup migration, local lifecycle, lease and readiness logic with fake HTTP server only; two separate fixture copies and restart converge, original bytes preserved, changed settings detected without raw value, unknown/missing and budget-limited states held. First fixture guard incorrectly excluded in-memory SQLite and exact rw/rwc file URI modes within approved temp fixture; corrected only those local fixture modes and retained outside-root restriction. Final no socket/subprocess/actual runtime HTTP attempts or live state. No user data. No claim of full system/production convergence; separate actual host acceptance.

No CI, publication, merge or deployment.
