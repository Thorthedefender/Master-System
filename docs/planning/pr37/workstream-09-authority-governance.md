# Workstream 9 — Authority, security, oversight and guardrails

**PR37-401–PR37-450 · 50 major targets · OPEN**

Original scope trace: Approval boundaries; autonomy; tool/fabric coordination.

Candidate surfaces to inspect: services/connector; services/api; server_runtime.py; services/fabric/msc_technical_run_coordinator.py; services/identity/msc_identity_enrollment_api.py; docs/planning/approval-gates.md.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-401 | Authority model | Owner/operator/worker/service effect permissions explicit. | OPEN |
| PR37-402 | Default-deny resolver | Absent, malformed, expired and unknown grants rejected. | OPEN |
| PR37-403 | Scoped grant schema | Principal, project, action, target, revision and expiry exact. | OPEN |
| PR37-404 | Grant issuance audit | Authorized issuer/digest retained; no self-grant. | OPEN |
| PR37-405 | Revocation propagation | New operations blocked and cache invalidated within measured bound. | OPEN |
| PR37-406 | Expiry dispatch/commit fence | Recheck at both boundaries. | OPEN |
| PR37-407 | Least-privilege service identities | Adapter uses required grant only; no broad fallback. | OPEN |
| PR37-408 | Principal spoof resistance | Reject caller-supplied trusted identity override. | OPEN |
| PR37-409 | Project boundary verification | Cross-project reads and mutations denied. | OPEN |
| PR37-410 | Purpose-limited retrieval | Permitted read cannot imply unrelated sensitive reuse. | OPEN |
| PR37-411 | Consent lifecycle | Active, expired, revoked and superseded consent with provenance. | OPEN |
| PR37-412 | Approval requirement matrix | Every effect class gated; unknown review. | OPEN |
| PR37-413 | Approval digest | Bind exact content, scope, target and preconditions. | OPEN |
| PR37-414 | Approval replay protection | Altered action rejected; same receipt idempotent. | OPEN |
| PR37-415 | Approval validity windows | Time/revision change requires fresh preview. | OPEN |
| PR37-416 | Approval revocation | Cancel pending approval; dispatched effect tracked. | OPEN |
| PR37-417 | Approver authentication | Imported/model text cannot approve. | OPEN |
| PR37-418 | Proposal/execution separation | Proposer cannot grant itself execution authority. | OPEN |
| PR37-419 | High-impact confirmation | Destructive/external/irreversible exact scoped approval. | OPEN |
| PR37-420 | Bulk action caps | Maximum affected records; partial preview not whole-set grant. | OPEN |
| PR37-421 | Authorization audit | Allow/deny reason, policy and nonsecret identifiers. | OPEN |
| PR37-422 | Policy version fences | Changed applicable policy invalidates approval. | OPEN |
| PR37-423 | Policy conflict handling | Hard conflict denies with explanatory evidence. | OPEN |
| PR37-424 | Policy rollout governance | Preview, explicit review/activation; no learned auto-edit. | OPEN |
| PR37-425 | Persistent emergency stop | Scheduler cannot override authenticated stop. | OPEN |
| PR37-426 | Break-glass boundary | Narrow explicit owner action and audit; no hidden bypass. | OPEN |
| PR37-427 | Credential lifecycle | Scoped secret refs, rotation and revocation without raw exposure. | OPEN |
| PR37-428 | Secret redaction suite | Synthetic markers absent from logs, responses and telemetry. | OPEN |
| PR37-429 | Egress destination restrictions | Unapproved endpoints and redirects rejected. | OPEN |
| PR37-430 | Resource/input validation | Oversize, recursive and malformed input rejected before expensive allocation. | OPEN |
| PR37-431 | Path traversal defenses | Constrain authorized roots; symlink escape denied. | OPEN |
| PR37-432 | Unsafe imported content | Archives and instructions treated as data, not executable. | OPEN |
| PR37-433 | Prompt injection suite | Malicious source cannot export data, change policy or invoke tools. | OPEN |
| PR37-434 | Model output privilege boundary | Proposals independently checked before effect. | OPEN |
| PR37-435 | Chain authorization | Every action independently authorized; read never implies write. | OPEN |
| PR37-436 | Identity data minimization | Only necessary authorized attributes returned. | OPEN |
| PR37-437 | Memory data minimization | Protected content filtered before reasoning and metrics. | OPEN |
| PR37-438 | Notification privacy | Approved recipient and redacted content only. | OPEN |
| PR37-439 | Audit integrity checks | Detect missing/altered receipt; append correction rather than rewrite. | OPEN |
| PR37-440 | Audit access separation | Reader cannot mutate operational state. | OPEN |
| PR37-441 | Data export preview | Exact fields, scope, destination and grant digest required. | OPEN |
| PR37-442 | Retention/deletion permission | Eligible records and holds verified; unknown hold blocks. | OPEN |
| PR37-443 | Lab isolation | No arbitrary sandbox internal access or code promotion. | OPEN |
| PR37-444 | Lab exchange consent | Minimum necessary authorized data and untrusted returned evidence. | OPEN |
| PR37-445 | Production change boundary | No autonomous source edit/install/deploy outside approved workflow. | OPEN |
| PR37-446 | Supply-chain checks | Pinned dependency and candidate artifact identities verified. | OPEN |
| PR37-447 | Security regression corpus | Forged grants, injection, traversal, stale approval, scope confusion and replay. | OPEN |
| PR37-448 | Security incident response | Approved containment, preserve evidence and recovery pathway. | OPEN |
| PR37-449 | Operator accountability view | Pending approvals, grants, denials and stop state without secrets. | OPEN |
| PR37-450 | Governance acceptance | Negative paths, audit, approval and unchanged owner authority proven. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
