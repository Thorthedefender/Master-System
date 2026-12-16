# PR36 workstream 02 — Blocked ingest recovery

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-051 | Blocked inventory taxonomy | every blocked artifact has a technical or policy category |
| PR36-052 | Block reason receipt schema | stable code, stage and retry eligibility persisted |
| PR36-053 | Distinguish quarantine from transient failure | policy-held rows never auto-retry |
| PR36-054 | Block age and escalation report | oldest and overdue blocks derived from persisted timestamps |
| PR36-055 | Dependency availability probe | read-only health distinguishes unavailable from unauthorized endpoint |
| PR36-056 | Storage headroom preflight | low disk blocks before any partial materialization |
| PR36-057 | Permissions preflight | unwritable target produces explicit error without broad permission change |
| PR36-058 | Missing staged file detection | absence reported without generating substitute content |
| PR36-059 | Source checksum validation | changed source held for authorized re-ingest |
| PR36-060 | Corrupt archive isolation | one corrupt package does not stop unrelated jobs |
| PR36-061 | Interrupted upload resume | verified offset and digest prevent appended duplicate bytes |
| PR36-062 | Upload session expiry | expired session cleanup preserves accepted artifact |
| PR36-063 | Archive member limit recovery | oversize package stays quarantined with bounded remediation guidance |
| PR36-064 | Malformed nested archive handling | recursion cap produces specific terminal technical reason |
| PR36-065 | Unsupported encoding recovery | authorized parser retry preserves original source bytes |
| PR36-066 | Password-protected archive retry | temporary owner-provided secret never enters logs or durable receipts |
| PR36-067 | Decryption expiry cleanup | expired secret cannot be reused and staging residue handled safely |
| PR36-068 | Temporary file cleanup journal | interruption leaves identifiable owned files for recovery |
| PR36-069 | Staging transaction integrity | partial write cannot mark artifact ready |
| PR36-070 | Atomic staging rename | crash before rename leaves no published partial artifact |
| PR36-071 | Retry reason allowlist | only transient technical codes enter automatic retry lane |
| PR36-072 | Bounded exponential backoff | clock-controlled tests prove retry ceiling and jitter bounds |
| PR36-073 | Retry budget persistence | process restart does not reset attempt count |
| PR36-074 | Retry lease ownership | two workers cannot retry same operation simultaneously |
| PR36-075 | Expired lease recovery | stale work reclaimed once after configured deadline |
| PR36-076 | Idempotent retry request | same operation key returns existing attempt |
| PR36-077 | Retry cancellation | owner cancellation stops future attempts at safe boundary |
| PR36-078 | Dead-letter queue | exhausted attempts retain evidence and actionable reason |
| PR36-079 | Dead-letter replay preview | scope, checksum and retry policy checked before replay |
| PR36-080 | Dead-letter replay authorization | explicit approved replay appends receipt without erasing failure |
| PR36-081 | Circuit breaker per destination | failed endpoint isolated while healthy lanes continue |
| PR36-082 | Circuit breaker recovery | half-open probe allows bounded work only after health returns |
| PR36-083 | HTTP status classification | 401/403 held, 429/5xx bounded retries, invalid 4xx explicit review |
| PR36-084 | Rate-limit header handling | valid retry-after respected and malformed value bounded |
| PR36-085 | Timeout phase distinction | connect, upload and receipt timeout categorized separately |
| PR36-086 | Unknown delivery outcome reconciliation | query prior receipt before any resend |
| PR36-087 | Checksum conflict handling | same key with different payload rejected |
| PR36-088 | Reroute recovery preview | owner sees existing route and permitted alternate owner |
| PR36-089 | Reroute recovery commit | authorized route revision preserves original classification and history |
| PR36-090 | Job-level partial recovery | successful siblings not replayed when one artifact fails |
| PR36-091 | Blocked-to-ready transition guard | required technical checks completed before release |
| PR36-092 | Blocked-to-retired transition | explicit disposition retains audit trail |
| PR36-093 | Cross-restart recovery scanner | scans bounded pages and does not reschedule terminal rows |
| PR36-094 | Recovery queue fairness | large failing job cannot starve unrelated ready work |
| PR36-095 | Recovery telemetry | attempt count, age, outcome and reason aggregate reconcile |
| PR36-096 | Operator action contract | retry, hold and dismiss permissions tested independently |
| PR36-097 | Legacy blocked-row upgrade | historical failure data preserved and unknowns fail closed |
| PR36-098 | Fault injection recovery suite | network, storage and crash fixtures recover or hold correctly |
| PR36-099 | Large blocked-queue benchmark | bounded batch size and restart progress demonstrated |
| PR36-100 | Blocked ingest acceptance report | historical 17-block baseline compared only with current verified sample |
