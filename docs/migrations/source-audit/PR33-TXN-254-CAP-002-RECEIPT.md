# PR33 Transaction 254 — LT-AUDIT-MIG-002 / CAP-002 Morning-Start Alias

**Disposition:** IMPLEMENTED_EXPLICIT_FULL_RUN_ALIAS / DAY_WINDOW_AMBIGUITY_HELD / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C01/C02; Volume 01 CMD-002 and CMD-003; Volume 02 CAP-002 and OC-001–006.

## Reconciled behavior and authority

The source distinguishes CMD-002 `Good morning start the daily growth engine` (full native Growth Engine morning run and fresh daily tracker) from CMD-003 `morning` / `start the day` (open daily observation window). CAP-002's shorthand list also mentions `good morning`; without source context this cannot safely certify a complete engine invocation. This transaction implements **only** unambiguous full-run morning phrases, with a required bound relation and explicit positive operator acknowledgement. Bare greetings and day-window requests return a nonexecuting context-required state; they **do not** cause full analytics, arbitrary source updates or automatic EOD closing. The smaller observation-window command remains separate follow-up/parity work; its meaning is not silently substituted.

`POST /api/relational/runtime/morning-start/execute` accepts exactly `command`, `relation_id`, `confirm_execute: true`. Allowed normalized complete-run phrases are `good morning start the daily growth engine` (including a comma or exclamation after `morning`), `start daily engine`, `start daily growth engine` and `start the daily growth engine`. Existing relational role-policy enforcement applies before invoking. An ambiguous `morning`, `good morning` or `start the day` returns HTTP 409 `morning_intent_requires_context`; unsupported/EOD/other commands fail. No aliases are applied to the CAP-001 exact-command endpoint. Neither endpoint can accept caller-supplied date, metadata, evidence, feature states, boot receipts or mutation mode.

The shared `services/system/msc_growth_engine_native_run.py` preserves native boot/analytics/persistence/writeback/readback authority for both CAP-001 and CAP-002. Morning invocation provenance persists in native run metadata with `source_capability=CAP-002`, exact audit unit, normalized invoked phrase and distinct morning mode. Date comes from America/Chicago and the native DayRolloverManager/CurrentHeadResolver handles prior formal close and daily state; the alias never synthesizes its own prior close, today's evidence, dashboard or daily tracker. A PASS requires the native status, day/relation/run binding, durable boot and writeback receipt IDs and native consistency PASS. Underlying feature UNKNOWN/NO_OP/PARTIAL statuses and source horizons remain available through the original run readback route.

Eleven isolated mocked/nonexecuting tests added at `tests/test_morning_start_alias.py`. These and the retained CAP-001 suite have **not been executed** in this transaction. No GitHub Actions launched.

## Acceptance still held

Source C01/C02 private fixture parity, actual host cold start/run on current evidence, full dashboard and tracker semantics, independent owner authentication, broad natural-language greeting disambiguation, CMD-003 day-window-only implementation, and full 00–255 verification remain **UNVERIFIED**. Earlier verification #14 is FAILED; CAP-224 frontend trajectory issue is separate.

**Next:** transaction 255 — LT-AUDIT-MIG-003 EOD-close alias. Stop after 254.
