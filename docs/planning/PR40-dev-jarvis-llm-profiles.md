# PR #40 — Dev: Jarvis node, LLM, profiles, and shell recovery

Status: **Expanded objectives and staged planning (2026-12-25); runtime implementation and acceptance not yet established.**

## Original approved scope

- Inventory and complete the Jarvis node
- Inventory and complete the LLM subsystem/integration
- Inventory and complete Profiles
- Locate remaining shell, stub, placeholder, UI-only, API-only, or partially wired implementations
- Finish runtime wiring or remove/replace dead shells where appropriate

## Dependency and baseline gate

The PR40 head currently descends from pre-PR36 `1d5db6a`. Accepted PR37–39 contracts are dependencies. Filename/source inventory did not establish a complete independent Jarvis or LLM implementation. Do not infer that a missing filename proves absence of all runtime behavior. Classify real evidence before product coding. Keep all work in this existing PR branch. No new PRs, no advancing `main`, no merge/release/deployment authorization, no intentional GitHub Actions trigger or dispatch. Preserve prior source and state. No force-push. All tests must use synthetic/disposable data and isolate external effects.

## Observed source inventory

- Master runtime composition: `server.py`, `server_integrated.py`, `server_runtime.py`, `server_attention_integrated.py`, `services/fabric/msc_cognitive_fabric.py`; existing PR37 reasoning and context-authority boundaries.
- Current user/person profile authority and held legacy UI described by `people-route.json`, `services/identity/msc_identity_enrollment*.py`, `services/identity/msc_identity_store.py`.
- Lab owns isolated experiments; this PR owns Jarvis-facing adapters and profile UX, not Lab's internal execution. Inspect existing route contracts, JS and Python handlers before classifying features.

## Executable objectives

| ID | Objective | Engineering deliverable | Minimum acceptance and failure proof | Status |
|---|---|---|---|---|
| PR40-01 | Capability and naming inventory | Trace Jarvis, LLM, Profiles and shell references across routes, services, contracts, docs and tests; distinguish missing, held, placeholder and callable. | Create deterministic source map with real handler/effect evidence and unresolved entries; don't create duplicate nodes from naming alone. | OPEN |
| PR40-02 | Jarvis interface boundary | Define input/output contract, principal and session scope, source provenance, cancellation and unsupported capability behavior aligned with Master. | Typed local requests accept bounded synthetic input; wrong user/scope/schema, revoked session, malformed data and unsupported action deny. | OPEN |
| PR40-03 | Jarvis interaction lifecycle | Make task/response status honest with separate proposal, review, approved dispatch, observable completion and unknown effects. | Replay/conflicting revision, reconnect/expired session and interrupted acknowledgement fixtures; no fabricated completion. | OPEN |
| PR40-04 | Provider adapter interface | Define versioned LLM request/response envelope, model/config selection, stream/cancel, token/time/cost bounds and redacted errors. | Deterministic local synthetic provider handles bounded fixtures; provider not configured reports unavailable; no credentials or live calls. | OPEN |
| PR40-05 | Prompt and context trust | Separate owner intent, service context, external text and untrusted output; explicit scoped source retrieval and non-executable model text. | Injected instruction in data cannot escalate permission, modify policies, disclose other person's data or make external tool calls. | OPEN |
| PR40-06 | Provider failure and cost controls | Define typed failures for timeout, unavailable, malformed response, limit exceeded and stale context; enforce configured limits before request. | Fault-injected adapter test with exact cancellation and no retry after unknown charge; no actual paid provider commitments. | OPEN |
| PR40-07 | Tool proposals and owner approval | Expose capability catalog and minimal previews; every mutation/protected action requires typed authority and idempotency at service. | Wrong/revoked grant, unauthorised external communication, duplicate dispatch and changed target held; model output alone never authorizes effects. | OPEN |
| PR40-08 | Profile data contract | Separate display/preferences, identity/person records, role scope, provider preference and sensitive credentials; establish owner-specific versioned storage. | Role separation, wrong-person attempts, migration and data minimization; profile presentation cannot change legal or identity authority. | OPEN |
| PR40-09 | Authorized profile CRUD | Implement only verified available scopes with optimistic revision checks, explicit correction/history, withdrawal and review policy. | Stale/duplicate update, concurrent conflict and reverted preference preserve history; legacy route remains held until migration is accepted. | OPEN |
| PR40-10 | Profile UI and session UX | Provide responsive browser/native relevant surfaces with clear loading/blocked/unavailable/error/read-only states and no sensitive fields in URLs. | Actual authorized API fixtures, keyboard/touch flows, timeout/sign-out, stale state and inaccessible profile denial. | OPEN |
| PR40-11 | Shell recovery workflow | Classify every scoped shell as complete with tested runtime wiring, intentionally disabled with reason, or replace after compatibility review. | No menu or API falsely indicates capability; old caller receives typed compatibility response; no unreviewed deletion. | OPEN |
| PR40-12 | Adapter wiring and startup | Check dependency ordering, ready/degraded behavior, resource ownership and restart; use explicit feature gates. | Missing adapter never starts fake worker; faulted adapter does not wedge unrelated Master features; rollback preserves stores. | OPEN |
| PR40-13 | End-to-end local rehearsal | Drive user-facing Jarvis inquiry → bounded synthetic reasoning → explicit review-only task proposal and profile preferences against actual runtime. | Record exact input/output fixture, authorization denials, timeout, result lineage and absence of external effects; no production model or live data. | OPEN |
| PR40-14 | Review and handoff | Produce tested capability inventory, open gaps, disabled paths and migration dependencies for PR41 audit. | Every declared implemented item links exact test evidence; no unsupported claim of complete Jarvis, LLM or Profiles. | OPEN |

## Execution and evidence rules

- Start with a verified accepted upstream baseline and source inventory. Retain exact branch/commit/tree and each declared test entrypoint; identify any mismatch as a blocker rather than overwriting branch history.
- Work in small cohesive implementation commits in this existing PR. Use local unit, integration and fault tests first; include positive, denial, interrupted/retry and recovery cases. All planned items are OPEN; an implementation submission is not formal product or host acceptance.
- For each item record source/receipt pins, changed paths, actual local command and result, unresolved scope, impact, rollback and owner decision required if any. No placeholders marked complete. Update the existing status table only with evidence.
- Separate actual physical/live-system acceptance and deployment. Never dispatch or knowingly trigger GitHub Actions absent separate approval; do not change workflow triggers as a workaround. Any destructive, real-data, external communication, financial, production, or release-affecting action needs independent explicit authorization.
