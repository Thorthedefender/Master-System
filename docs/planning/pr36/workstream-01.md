# PR36 workstream 01 — Ingest review overload

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-001 | Historical vs active queue counters | approved and retired rows never inflate active backlog |
| PR36-002 | Reason taxonomy | every known reason maps to a stable code and unknowns remain visible |
| PR36-003 | Reconcile artifact and job counts | distinct-job totals agree with fixture inventory |
| PR36-004 | Queue age distribution | oldest age and p50/p95 match timestamp fixtures |
| PR36-005 | Backlog arrival and clearance rates | hourly counts reconcile to transition receipts |
| PR36-006 | Domain queue breakdown | each active item counted once per domain including unknown |
| PR36-007 | Source format breakdown | counts match synthetic archive, text, and binary fixtures |
| PR36-008 | Confidence distribution | bins include null and invalid scores without coercing them |
| PR36-009 | Review gate classification | protected review and technical failure are separate categories |
| PR36-010 | Baseline comparison report | timestamped fresh sample compares with September without claiming parity |
| PR36-011 | Classification contract versioning | old classification receipts remain readable after upgrade |
| PR36-012 | Structured reason propagation | machine reason code survives classifier to store to API |
| PR36-013 | Unknown format disposition | unknown files retain original bytes and explicit review reason |
| PR36-014 | MIME signature validation | mismatched extension and magic bytes do not auto-route |
| PR36-015 | Safe archive member preflight | traversal, expansion limit and symlink cases rejected before extraction |
| PR36-016 | Malformed manifest isolation | bad fields produce specific error without losing valid source |
| PR36-017 | Manifest trust boundary | untrusted route hints cannot bypass required review |
| PR36-018 | Explicit review precedence | manifest request wins over automatic staging eligibility |
| PR36-019 | Confidence calibration harness | synthetic labeled fixtures produce reproducible calibration report |
| PR36-020 | Threshold policy versioning | changes require authorized configuration and leave historical receipts intact |
| PR36-021 | Deterministic routing precedence | conflicting technical hints yield explicit unresolved status |
| PR36-022 | Unknown destination validation | unsupported destination rejected without silent fallback |
| PR36-023 | Route capability registry | each supported route has a validated owner contract |
| PR36-024 | Route provenance trace | receipt explains rule and evidence version without exposing raw content |
| PR36-025 | Content extraction coverage | unsupported parser capability visible separately from review |
| PR36-026 | Text decoding fallback | invalid encoding produces bounded recoverable error |
| PR36-027 | Structured document parsing | valid JSON/CSV fixtures extracted without implicit person attribution |
| PR36-028 | Binary metadata normalization | safe file metadata normalized with size and parser version |
| PR36-029 | Unassigned neutral staging | non-person-scoped files can stage without inferred identities |
| PR36-030 | Duplicate content review consolidation | identical permitted artifacts share review context but retain occurrence receipts |
| PR36-031 | Batch review preview | read-only preview counts eligible and excluded artifacts exactly |
| PR36-032 | Batch review authorization | each item requires applicable scope and explicit owner decision |
| PR36-033 | Stale decision concurrency | revision mismatch blocks outdated batch actions |
| PR36-034 | Review decision idempotency | repeated request produces one effective decision |
| PR36-035 | Review queue cursor pagination | stable sort prevents lost or repeated rows on static fixture |
| PR36-036 | Queue filter and search contract | status, age, reason and domain filters match totals |
| PR36-037 | Review priority rules | technical age and owner-set priority cannot override mandatory gates |
| PR36-038 | Review detail load budget | large fixture pages avoid per-row database query amplification |
| PR36-039 | Guided reroute validation | preview displays destination constraints before commitment |
| PR36-040 | Review rejection recovery | explicit authorized reconsideration preserves prior decision |
| PR36-041 | Read-only queue export | aggregate export contains no raw sensitive fields by default |
| PR36-042 | Review notification deduplication | one notification per unresolved review state and window |
| PR36-043 | Review action audit | each authorized action records actor, version and outcome |
| PR36-044 | Classification regression corpus | synthetic format fixtures cover every documented disposition |
| PR36-045 | Legacy schema upgrade | existing decisions retained across two startup cycles |
| PR36-046 | Fault-injected queue reconciliation | interrupted reconciliation resumes without duplicate decisions |
| PR36-047 | Load test review inventory | bounded response latency and memory measured at 100k synthetic rows |
| PR36-048 | Review dashboard consistency | displayed active and historical totals match API snapshot |
| PR36-049 | Review clearance metric guard | approval rate excludes quarantined and retired work |
| PR36-050 | Ingest review acceptance report | before/after counts, safety gate fixtures and outstanding blockers recorded |
