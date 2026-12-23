# Local PR37 validation and isolated repairs — 2026-12-23

Exact reviewed input: PR37 branch head
`8dc94e116096b873c9cc4514ce8186fc7ea91d8f`.
This is an isolated follow-up slice for the active PR37 development branch;
it does not merge, deploy, launch GitHub Actions, approve transactions,
grant authority, or certify live host/production behavior.

## Reproduced failures and fixes

1. The local PR37-root suite ran 1,822 tests; 1,820 passed and two planning
   profile regressions failed. They still asserted the older first-N
   singleton pruning policy even though PR37-104 now enumerates bounded
   optional combinations and ranks exact dependency-closed variants.
   Precompute topological dependency bitsets once and preserve current
   candidate selection, conditional exclusions, ranking, cap, audit
   candidates, receipt digests/contents and deny-by-default authority.
   Beyond ten optional steps, consider bounded singleton closures, not
   exponential combinations. Tests now check an independent set-based
   reference for the current reviewed enumeration policy and the actual
   closure-work budget.
2. The canonical ledger regex found 505 rows: five historical repeated
   repair-list lines (141, 142, 144, 145 and 149) duplicated the canonical
   table. Convert those historical notes to ordinary bullets, preserving
   their text and all transaction statuses. Add a read-only explicit
   frontier checker; it verifies exactly 500 sequential unique IDs and
   agreement with all ten detail workstreams.
3. Hosted PR37 workflow still targets transactions 001–150 and asserts
   151–500 OPEN, although the submitted frontier is now 184. That workflow
   is intentionally **not edited**: changing its file on PR37 launches
   validation. Any workflow update/run requires Thor's separate approval.
   Local scope checker accepts explicit submitted frontier 184 and rejects
   stale 150; no action dispatch and no automatic acceptance.

## Actual local results

- Python 3.12, existing declared connector/ingest dependencies
  (cryptography 45.0.7, pyzipper 0.3.6).
- Static: source and test Python compile, four server entrypoints compile,
  JavaScript syntax check and 63 route-contract JSON files parse.
- Canonical ledger after historical-note cleanup: exactly 500 ordered
  rows; 120 implemented-validation-pending, 64 partial-validation-pending,
  316 OPEN; ten workstreams match. No transaction status changed.
- On the isolated repair source, all 1,825 PR37-root tests passed,
  including three explicit scope checker regressions. Targeted planning
  profile/alternatives/branches 28 tests passed. Differential check of
  143 synthetic workloads (bounded profile, seeded varied DAGs,
  capability restrictions, hard constraints, conditional branches)
  against original exact input returned byte-identical canonical
  receipts. Independent 51-case comparison also matched.
- Actual local planning lifecycle synthetic acceptance passed; planning
  profile completed all 15 fixed workloads with three repetitions,
  deterministic output and bounded candidate counts. No external
  execution, authenticated live capacity or production latency claim.
- Original exact checkout ingest suite: 278 tests run, 277 passed and
  one private Learning Thor external corpus test skipped because the
  private golden ZIP was not supplied. No private corpus or live data
  was accessed.
- Docker is unavailable on this local worker; no disposable image or
  legacy-volume startup/rollback certification. Hosted CI remains
  unrun. All actual production/live deployment, external effects and
  hardware claims remain separate owner gates.

## Reproduction

```sh
python ops/maintenance/msc_pr37_scope_check.py --through 184
python -m unittest discover -s tests -p 'test_pr37_*.py' -v
python -m services.fabric.msc_planning_acceptance
python -m services.fabric.msc_planning_profile --repeats 3
```

Do not retest using real persistent data. Use independently isolated
synthetic test stores and the repository's declared dependencies.
