# PR33 Transaction 255 — LT-AUDIT-MIG-003 / CAP-003 EOD-close alias

**Disposition:** IMPLEMENTED_GUARDED_NATIVE_EOD_ALIAS / SOURCE_PARITY_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C01, Volume 01 CMD-004, EOD Close Schema 1.2; Volume 02 CAP-003 and OC-018–021.

## Owner and native authority

`POST /api/relational/eod/alias/execute` accepts exactly `command`, `relation_id`, `staged_close`, `confirm_close`, and `confirm_formal_freeze`. Both confirmations must be literal `true`. The existing relational role policy applies before routing. Recognized commands are unambiguous formal-close variants (`close the day`, `EOD`, `EOD close`, `formal EOD close`, `end of day close`, `bedtime close`, `close day`); casual `bedtime`, `good night` and `night` remain context-required and nonexecuting. Commands are bounded/casefolded; unsupported morning/simulator phrases never close.

The alias *does not synthesize a staged close from shorthand*. A caller must submit the reviewed native snapshot ID, timezone-aware current Chicago-day source horizon (no future), nonempty summary, explicit weekly goal/feature/DC observation/calibration overlay state, all explicitly enumerated decision/candidate/unresolved/open-branch lists (which may legitimately be empty), and `expected_runtime_run_id` / `expected_writeback_receipt_id` pins. Missing staging and stale or unverified native runtime receipts block invocation. No arbitrary date, actor override, simulated evidence, fabricated dashboard or feature defaults are accepted. The actor comes from the trusted request identity header if present, otherwise an explicitly unverified operator label; acknowledgement alone is **not authenticated owner acceptance**.

`services/system/msc_eod_close_alias.py` invokes `RELATIONAL_EOD.close_day` only after preflight. The native coordinator still owns runtime consistency, source horizon/feature checks, immutable freeze, branch carry, formal head promotion, next-day checkpoint and verified readback; no parallel freeze state or EOD receipts are created. A returned PASS requires native PASS, bound relation/day/run, EOD receipt ID and successful native freeze, writeback, branch persistence and checkpoint verification. Native exceptions are never relabeled PASS. Same-day dedupe is the coordinator's responsibility.

Added 14 mocked, nonexecuting boundary tests `tests/test_eod_close_alias.py`, a scoped route contract and updated PR33 ledgers. Tests **not executed** in this commit; no GitHub Actions launched.

## Outstanding acceptance

The transaction **completes the 00–255 implementation ledger**, but **does not complete 00–255 executable verification**. Private C01 parity, actual owner-authenticated target-host formal close, full cross-regression, historical source acceptance and live writeback remain UNVERIFIED. Previously owner-triggered validation #14 is FAILED and CAP-224 trajectory JS regression remains a separate debt. No migration release has been authorized.

**Next:** transaction 256 — `Run Naughty Test` command. Stop after 255.
