# PR #41 — Full system audit and repair

Status: **Expanded objectives and staged planning (2026-12-25); runtime implementation and acceptance not yet established.**

## Original approved scope

- Audit every node, fabric, database, API, UI surface, workflow, and handoff
- Audit engines, decoders, adapters, persistence, restart behavior, automation, permissions, and approval paths
- Find orphaned or duplicate components, dead code, shells, and unfinished wiring
- Run end-to-end acceptance testing and repair remaining system-wide issues

## Dependency and baseline gate

PR41 is a gated whole-system audit after accepted PR37–40 work. The reserved branch is pre-PR36 `1d5db6a`; audit an exact reviewed successor snapshot, never the current live deployment. A local test pass is not host certification. Keep all work in this existing PR branch. No new PRs, no advancing `main`, no merge/release/deployment authorization, no intentional GitHub Actions trigger or dispatch. Preserve prior source and state. No force-push. All tests must use synthetic/disposable data and isolate external effects.

## Observed source inventory

- Actual repository entrypoints `server.py`, `server_integrated.py`, `server_attention_integrated.py`, `server_runtime.py`, Docker/Unraid packaging, `apps/master-system/route-contracts`, browser assets, native Android/Windows projects, `services/`, `config/`, `ops/` and `tests/`.
- Existing PR37 ledger checker and local validation/rollback harness can seed new evidence, not replace full audit. Independently inspect active route registration, ownership, persistent stores, workers, notification/connector and deployment boundaries.

## Executable objectives

| ID | Objective | Engineering deliverable | Minimum acceptance and failure proof | Status |
|---|---|---|---|---|
| PR41-01 | Exact audit snapshot | Pin accepted all-upstream heads and tree, package/dependency manifest, generated inventory and known exclusions. | Changed head, stale manifest, dirty/unreviewed checkout stops validation; source and evidence hash reproducible. | OPEN |
| PR41-02 | Node, fabric and engine graph | Trace entrypoints, service ownership, data and call dependency across all runtime components. | Every declared node labeled real adapter, intentionally unavailable, orphan or unknown; cycles and dangling targets surfaced. | OPEN |
| PR41-03 | API and route contract cross-check | Enumerate actual registered endpoints, methods, schemas, authorization, UI client requests and route docs. | Real runtime tests prove matching contracts, missing handlers, wrong method/unknown route and unauthorized requests. | OPEN |
| PR41-04 | Store ownership and lifecycle | Inventory SQLite and other data stores, schema versions, migrations, ownership, backup and restore paths. | Synthetic store migration/order/restart tests; schema/reference/ownership mismatches hold. No production database reads. | OPEN |
| PR41-05 | Auth and access audit | Trace session, identity, role, device/key, grant, approval and revocation at authoritative boundaries. | Wrong tenant/person, revoked session/grant, changed operation/target and replay deny; redacted logs and data isolation. | OPEN |
| PR41-06 | Workflow and job state audit | Check scheduler, ingress, dispatch, review/approval, idempotency, durable outcome and unknown state reconciliation. | Crash before/after acknowledgement, duplicate event, cancellation/pause/resume, stale lease, lost response and replay test. | OPEN |
| PR41-07 | External boundary inventory | Identify all network/financial/message/connector/tool integration paths, declared permissions, disabled states and resource caps. | No external request from synthetic fixtures without separately approved adapter; wrong scope/rate/budget denies; no arbitrary shell. | OPEN |
| PR41-08 | Browser and native UI audit | Trace every view/button/status to actual authorized runtime handler or clearly held capability. | Role/expired session, slow/offline response, accessibility, focus and responsive navigation tests; no fake success. | OPEN |
| PR41-09 | Handoff/decoder/adapter provenance audit | Trace event contracts, codecs, parser limits, content validation and loss/duplication behavior. | Malformed/oversize payload, duplicate authority fields, invalid schema, wrong source/version, stale mapping and retry denied. | OPEN |
| PR41-10 | Recovery and update audit | Rehearse exact signed/synthetic candidate, schema migration, legacy start, failed health, rollback and restored integrity. | Preserved data and prior startup with exact readback; no rollback clearing highwater or invented state. | OPEN |
| PR41-11 | Fault and resource audit | Measure bounded startup, workload throughput and resource usage locally; exercise dependency and disk/network/process faults. | Independent expected thresholds labeled synthetic, typed degraded state and no unrelated service failure hidden by summary. | OPEN |
| PR41-12 | Dead-shell and duplicate-code review | Record reachability and callers; retain historically needed compatibility until replacement or explicit removal review. | No automatic deletion; replacement carries negative/positive tests, deprecation record and rollback path. | OPEN |
| PR41-13 | Cross-client parity and end-to-end matrix | Exercise representative owner workflows from browser, desktop portable and Android test lanes; actual unavailable physical clients explicitly separate. | Per-route/case exact source/build and pass/fail/blocked evidence, independent denial and recovery paths. | OPEN |
| PR41-14 | Repair disposition and release gate | Prioritize reproducible blockers, apply reviewed cohesive fixes on PR41 and retest affected + regression suites. | Evidence ledger differentiates unresolved/partial and accepted; no 'all healthy' claim without comparable test evidence; PR42 blocked on unreviewed critical issues. | OPEN |

## Execution and evidence rules

- Start with a verified accepted upstream baseline and source inventory. Retain exact branch/commit/tree and each declared test entrypoint; identify any mismatch as a blocker rather than overwriting branch history.
- Work in small cohesive implementation commits in this existing PR. Use local unit, integration and fault tests first; include positive, denial, interrupted/retry and recovery cases. All planned items are OPEN; an implementation submission is not formal product or host acceptance.
- For each item record source/receipt pins, changed paths, actual local command and result, unresolved scope, impact, rollback and owner decision required if any. No placeholders marked complete. Update the existing status table only with evidence.
- Separate actual physical/live-system acceptance and deployment. Never dispatch or knowingly trigger GitHub Actions absent separate approval; do not change workflow triggers as a workaround. Any destructive, real-data, external communication, financial, production, or release-affecting action needs independent explicit authorization.
