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

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-401 | Audit conflicting owner/operator/service role definitions and implicit privileged defaults | Unify role/effect authority matrix with actual native entrypoint enforcement and explicit delegation boundaries | Enumerate each role against permitted/denied effects; no hidden admin route |
| PR37-402 | Find missing grants treated as permissive and malformed policy silently ignored | Strict default-deny resolver with typed denial receipts and shared boundary validation | Missing, corrupt, expired and unknown grant each deny before effect |
| PR37-403 | Audit grants missing exact target, revision or expiry binding | Versioned canonical grant schema and resource-specific action matching with digest | Alter one project, action, resource or revision field; grant fails |
| PR37-404 | Find grant creation through unverified actor or self-issued worker authority | Authenticated issuer validation, issuance receipt and immutable delegation lineage | Worker or model-produced grant cannot authorize itself |
| PR37-405 | Audit revocation leaving scheduler, tool or retrieval cache active | Durable revocation index and bounded invalidation propagation to native paths | Revoke during queued work; all new scoped effects denied |
| PR37-406 | Find expiry checked only at planning or reservation | Revalidate time/scope immediately before dispatch and commit; track uncertain external effects | Expire grant mid-run; no unauthorized new mutation, prior dispatched effect reconciled |
| PR37-407 | Audit service credentials broader than required and fallback to shared admin | Per-adapter least-privilege identities, explicit action scope and no ambient credential fallback | Deny adapter's required grant; elevated shared identity not substituted |
| PR37-408 | Trace caller-provided actor IDs overriding authenticated context | Immutable trusted principal propagation and verified delegation chain | Nested request spoofing owner identity denied |
| PR37-409 | Find missing namespace filters and globally keyed caches/receipts | Enforce project scope on native reads, writes, queries, dedupe and cache boundaries | Same record/key in two projects yields isolated state |
| PR37-410 | Audit permitted sensitive retrieval reused for unrelated objectives | Purpose-bound consent and query context enforced before source retrieval and reuse | Allowed purpose A cannot expose material for purpose B |
| PR37-411 | Find expired/revoked consent retained as active or history overwritten | Versioned consent lifecycle, provenance, expiry and dependent invalidation | Supersede or revoke consent; historical receipt preserved, active access denied |
| PR37-412 | Audit inconsistent effect classes and missing approval gates across tools | Canonical effect-to-approval matrix consumed by actual dispatch paths | Unknown or high-impact effect cannot inherit read permission |
| PR37-413 | Find approvals bound to vague text rather than concrete targets | Canonical exact proposal digest, scope, effect list and precondition binding | Change one target or field after approval; deny |
| PR37-414 | Audit repeated approval token allowing different operation or duplicate effect | Durable single-scope approval receipt with idempotent operation identity | Same approved request replays receipt; altered request conflicts |
| PR37-415 | Find indefinitely valid approval despite changed state or policy | Bound validity window and revision fences with refresh preview | Synthetic clock expiry and changed revision invalidate dispatch |
| PR37-416 | Audit cancellation racing with dispatch or claiming prior effect undone | Atomic approval revoke/dispatch fence and uncertain-effect reconciliation | Revoke before begin blocks send; after begin tracks actual outcome |
| PR37-417 | Find approval accepted from imported text, model output or unauthenticated actor | Verified approver identity, role and trusted approval channel validation | Quoted approval and spoofed actor both rejected |
| PR37-418 | Audit proposer able to approve its own effect via alternate API | Separate proposal, review and execution roles across native paths | Self-approval attempt denied even if proposer has tool access |
| PR37-419 | Find destructive or external effect hidden in broad action description | Explicit high-impact effect enumeration and narrow confirmation contract | Unreviewed destructive subeffect prevents approved plan execution |
| PR37-420 | Audit bulk operation previewing sample but mutating full collection | Stable affected-set snapshot, exact record cap and revision-bound scope | Concurrent insert or increased limit invalidates approval |
| PR37-421 | Find missing denial audit or raw secrets in authorization traces | Bounded structured allow/deny receipt with policy, actor and nonsecret IDs | Every decision traceable; synthetic secret excluded |
| PR37-422 | Audit stale policy revisions silently used for approved actions | Pin applicable policy revision and revalidate before effect | Policy change invalidates affected pending grant/approval |
| PR37-423 | Find conflicting hard policies resolved by arbitrary priority | Explicit conflict detection and fail-closed resolution with evidence | Mutually incompatible hard constraints result in hold |
| PR37-424 | Audit policy changes activated from suggestions or learned preferences | Preview, review, versioned activation and rollback under explicit owner grant | Unapproved learned policy proposal cannot modify active configuration |
| PR37-425 | Find stop state lost on restart or bypassed by alternate scheduler | Persist authenticated emergency latch and enforce at every new effect boundary | Restart multiple workers with latch set; no new dispatch |
| PR37-426 | Audit undocumented emergency privilege escalation | Narrow owner-authenticated break-glass capability with expiry, target and audit; no global bypass | Expired or out-of-scope emergency request denied |
| PR37-427 | Find secrets stored raw, reused beyond scope or not revoked | Scoped secret-reference lifecycle with rotation, revocation and transport-only resolution | Rotate/revoke synthetic credential; stale reference no longer usable |
| PR37-428 | Audit error/log/prompt/telemetry redaction missing nested fields | Central secret-minimization policy and structured redaction tests at every output boundary | Seed synthetic secret markers and verify absence in captured surfaces |
| PR37-429 | Find tool egress bypass via redirects, indirect endpoints or unapproved schemes | Canonical destination policy applied at connector and adapter transport boundaries | Synthetic unapproved destination and redirected request denied without outbound call |
| PR37-430 | Audit expensive parsing before limits and deeply nested malformed requests | Bound input bytes, depth, field count and processing time before allocation | Oversize/nested payload rejected with bounded memory/time |
| PR37-431 | Find traversal or symlink path escapes across staging/export/restore operations | Canonical root-constrained paths and safe file-handle validation | Relative and symlink escape fixtures cannot access outside root |
| PR37-432 | Audit imported archive members or content executed as trusted instructions | Untrusted ingestion policy, safe extraction and typed data-only handling | Malformed archive or embedded command creates no execution effect |
| PR37-433 | Find prompt injection modifying task scope or requesting export | Compartmentalize retrieved data and independently validate proposed actions | Injected policy change, secret request and unauthorized export blocked |
| PR37-434 | Audit model-produced tool parameters accepted as trusted authority | Deterministic schema, effect and grant validation separate from model inference | Fabricated authorization fields cannot dispatch |
| PR37-435 | Find downstream chain inheriting preceding step's broad grant | Reauthorize each action and scope transition with cumulative effect budget | Permitted read followed by denied write stops at boundary |
| PR37-436 | Audit identity queries returning unnecessary sensitive attributes | Purpose-bound field projection and confirmed subject scoping | Unapproved attribute and ambiguous identity omitted/held |
| PR37-437 | Find protected memory entering context before permission filter | Filter source access before retrieval/ranking, minimize contextual payload and metrics | Unauthorized memory absent from candidate context and logs |
| PR37-438 | Audit notification routing expanding recipients or including private source content | Approved recipient binding, redacted summary and idempotent send intent | Forged recipient and duplicate delivery fixture fail safely |
| PR37-439 | Find audit entries mutable or deleted without correction trace | Integrity-checked append-only receipts and scoped correction/supersession chain | Tampered or missing receipt detected without reconstructing fake history |
| PR37-440 | Audit audit-reader privileges permitting operational mutation | Separate inspection role, redacted paginated views and independent write authorization | Read-only auditor cannot invoke repair or approval endpoint |
| PR37-441 | Find exports generated without exact field list or approved destination | Pure export preview and scoped digest-bound authorization, integrity manifest | Changed field set or destination after approval rejected |
| PR37-442 | Audit cleanup ignoring protected retention holds or incomplete eligibility | Policy-driven bounded retention preview and owner-approved deletion/archival receipt | Unknown hold or missing provenance blocks removal |
| PR37-443 | Find Master using Lab sandbox internals as production authority | Explicit interface boundary, separate state roots and review-only result ingestion | Lab output cannot access production internals or directly promote code |
| PR37-444 | Audit excessive private data in experiment requests and untrusted returned evidence | Minimum-data scoped exchange manifest with consent and integrity checks | Unapproved input field denied; returned claim remains unverified |
| PR37-445 | Find self-improvement path capable of unapproved source/config/dependency changes | Enforce owner-approved release workflow and separate proposal from execution capability | Autonomous improvement proposal cannot mutate/deploy production |
| PR37-446 | Audit mutable dependency references or unverified candidate artifact identity | Pin approved source/dependency/image revisions and verify provenance before activation | Changed artifact digest or unapproved dependency held |
| PR37-447 | Find security tests covering only normal authorized operations | Versioned adversarial corpus for forged grants, replay, injection, traversal and scope confusion | All denial fixtures exercise native boundary; no unauthorized effects |
| PR37-448 | Audit incident response using destructive containment or losing evidence | Scoped approved containment, credential revocation, retained audit and verified recovery plan | Synthetic compromised credential contained without deleting protected data |
| PR37-449 | Find operators unable to see active grants, pending approvals or stop state | Redacted scoped accountability dashboard with freshness and linked decision receipts | UI matches actual active/revoked state; secrets never shown |
| PR37-450 | Audit governance signoff based solely on static rules or mock authorization | Native negative-path and approval-integrity matrix with audit reconciliation and owner-controlled acceptance | Every mandatory denial and authorized control tested; unresolved gaps remain blocked |
