# PR #38 — Calendar, Finances, and People fixes and updates

Status: **Expanded objectives and staged planning (2026-12-25); runtime implementation and acceptance not yet established.**

## Original approved scope

- Calendar fixes, bugs, workflow repairs, UI cleanup, and updates
- Finances fixes, bugs, workflow repairs, UI cleanup, and updates
- People fixes, bugs, workflow repairs, UI cleanup, and updates
- Repair missing or broken integrations and data flows across these domains

## Dependency and baseline gate

PR36 deployed by owner report; PR37 is still in local integration/acceptance. The existing PR38 branch descends from `1d5db6ae2878581fd979dabe2152e6d8f5df353c`, not the post-PR36 baseline. The following observed route/store surfaces were inspected at the isolated PR37 repair candidate; recheck on the approved successor baseline before changing behavior. Keep all work in this existing PR branch. No new PRs, no advancing `main`, no merge/release/deployment authorization, no intentional GitHub Actions trigger or dispatch. Preserve prior source and state. No force-push. All tests must use synthetic/disposable data and isolate external effects.

## Observed source inventory

- Calendar: `services/calendar/msc_calendar_store.py`, `apps/master-system/route-contracts/calendar-route.json`, `apps/master-system/web/assets/calendar.js`, `tests/test_calendar_store.py`, `tests/test_calendar_runtime.py`.
- Finances: `services/financial/msc_financial_store.py`, `apps/master-system/route-contracts/financial-route.json`, `apps/master-system/web/assets/financial.js`, `tests/test_financial_store.py`, `tests/test_financial_runtime.py`.
- People/identity: `services/identity/msc_identity_store.py`, `msc_identity_enrollment.py`, `msc_identity_enrollment_api.py`, `services/ingest/msc_ingest_people.py`, `people-route.json`, `people.js`, store/runtime/enrollment tests. Current contract deliberately holds legacy profile UI pending authorization migration.
- `server_runtime.py` is the shared runtime entrypoint; verify each API through that runtime. These are existing source paths, not a certification that each planned workflow works.

## Executable objectives

| ID | Objective | Engineering deliverable | Minimum acceptance and failure proof | Status |
|---|---|---|---|---|
| PR38-01 | Baseline and inventory | Pin accepted PR37 input; enumerate routes, API handlers, tables, schemas, UI state, and tests for each node. | Emit deterministic inventory and reproduce at least one fixture path per node; stale or mismatched source stops work. | OPEN |
| PR38-02 | Calendar candidate lifecycle | Preserve provenance and explicit owner/person authorization on extracted dates, candidate review, and event creation. | Synthetic duplicate source/review replay yields one event; wrong person, stale revision, revoked grant and conflicting approval deny. | OPEN |
| PR38-03 | Temporal normalization | Support explicit time zone, all-day, local time ambiguity, recurrence expansion and bounded windows without silently guessing unclear dates. | DST gap/fold, overnight, leap day and malformed recurrence tests; ambiguous time remains held for review. | OPEN |
| PR38-04 | Calendar corrections and dependencies | Keep superseded event lineage, reminders and dependencies separate; handle cancellation and conflicts with reversible preview. | Original event remains readable; stale edit and dependency cycle deny; no reminder or invitation sent during tests. | OPEN |
| PR38-05 | Calendar workflow UX | Give candidate, review, accepted, superseded, blocked and unavailable states clear labels; accessible date/time entry and timeline pagination. | Browser fixture drives actual review API, reconnect/expired session and empty/error state; no unauthorized data renders. | OPEN |
| PR38-06 | Financial store invariants | Validate signed integer minor units, currency, source IDs, account ownership and overflow; reconcile corrections append-only. | Synthetic zero/negative/large amounts, separate currencies, duplicate imported reference and wrong person cases; no float rounding or cross-person mutation. | OPEN |
| PR38-07 | Financial reconciliation | Develop observable statement and transfer matching as reviewed proposals; preserve unmatched/conflicting evidence and exact balances. | Double import is idempotent; partial transfer never fabricated; reconciliation totals and unmatched reasons are independently checked. | OPEN |
| PR38-08 | Obligations and forecasts | Make budget/category/obligation workflows explicit with source provenance, deadlines, currency and forecast uncertainty. | Due dates and totals reconcile on fixtures; edited or cancelled obligation supersedes old proposal; no bank action or financial advice as a fact. | OPEN |
| PR38-09 | Finance–Calendar link | Project confirmed obligations into scoped calendar candidates, not automatically confirmed events. | Exact source ID/revision pins, idempotent projection, cancellation/supersession and no cross-person leak; explicit owner review remains required. | OPEN |
| PR38-10 | Consent-scoped People workflow | Recheck enrollment candidate review, exact grant/project/source scoping, aliases, mention resolution and withdrawal. | Real local API accepts correct grant and denies wrong subject/project/expired/revoked/stale grant; no automatic identity inference. | OPEN |
| PR38-11 | Legacy People boundary | Inventory old profile/API access and historical reference migration; only re-enable a path after explicit authorization and migration tests. | Legacy path remains unavailable where authorization is missing; synthetic historical source, withdrawal, migration rollback and no invented backfill. | OPEN |
| PR38-12 | Cross-node reference integrity | Define person-scoped opaque references and provenance contracts with identity as authority; stale state never rewrites another store. | Two synthetic people with similar names keep separate events/accounts; corrected/withdrawn reference triggers hold not silent reassignment. | OPEN |
| PR38-13 | Filtered and pageable read surfaces | Reconcile counts, page ordering, scope filtering, redaction, and access boundaries across all three UIs/APIs. | Stable pagination under retries/mutations, exact counts, unauthorized scope denial; logs and response bodies exclude secrets. | OPEN |
| PR38-14 | Migration and fault rehearsal | Test additive schema upgrade using previously pinned synthetic copies, backup, rollback/restart, duplicate requests and interrupted writes. | Same original rows and immutable lineage on denied update; integrity/rollback proof with exact commits and store hashes. | OPEN |
| PR38-15 | Three-node acceptance | Run actual local runtime with representative Calendar, Finance, and People user workflows; accessibility, offline/error state and recovery checks. | Retain per-case command/result and failed/blocked cases; no external connectors, financial movement, invitation, or live data changes. | OPEN |

## Execution and evidence rules

- Start with a verified accepted upstream baseline and source inventory. Retain exact branch/commit/tree and each declared test entrypoint; identify any mismatch as a blocker rather than overwriting branch history.
- Work in small cohesive implementation commits in this existing PR. Use local unit, integration and fault tests first; include positive, denial, interrupted/retry and recovery cases. All planned items are OPEN; an implementation submission is not formal product or host acceptance.
- For each item record source/receipt pins, changed paths, actual local command and result, unresolved scope, impact, rollback and owner decision required if any. No placeholders marked complete. Update the existing status table only with evidence.
- Separate actual physical/live-system acceptance and deployment. Never dispatch or knowingly trigger GitHub Actions absent separate approval; do not change workflow triggers as a workaround. Any destructive, real-data, external communication, financial, production, or release-affecting action needs independent explicit authorization.
