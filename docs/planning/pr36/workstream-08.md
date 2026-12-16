# PR36 workstream 08 — Learning review overload

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-351 | Learning baseline reconciliation | active review count separated from retired and accepted observations |
| PR36-352 | Learning queue age profile | timestamp fixtures verify oldest, median and p95 age |
| PR36-353 | Learning reason taxonomy | technical error, ambiguity, policy and owner review distinguished |
| PR36-354 | Learning source permission registry | unauthorized source cannot submit learning candidate |
| PR36-355 | Learning eligibility contract | allowed technical lessons and configuration suggestions explicitly defined |
| PR36-356 | Prohibited inference boundary | no covert person profiling or sensitive behavioral prediction |
| PR36-357 | Candidate provenance completeness | source revision and evidence receipt required |
| PR36-358 | Learning scope isolation | lesson cannot escape authorized source or project scope |
| PR36-359 | Learning candidate fingerprint | identical scoped lesson deduplicated across retries |
| PR36-360 | Duplicate observation consolidation | multiple occurrences retained without multiplying review entries |
| PR36-361 | Confidence validation | invalid or missing score held rather than normalized to high confidence |
| PR36-362 | Confidence calibration test | synthetic technical fixture reports reliability by score bin |
| PR36-363 | Learning impact classification | read-only advice separated from consequential configuration change |
| PR36-364 | Low-risk automation allowlist | only owner-authorized deterministic technical changes qualify |
| PR36-365 | Protected approval precedence | explicit review or consequential change cannot be auto-approved |
| PR36-366 | Default abstention | unknown impact or evidence quality results in hold |
| PR36-367 | Learning source conflict detection | contradictory explicit lessons require resolution |
| PR36-368 | Learning drift detection | aggregate model or rule changes measured against technical fixtures |
| PR36-369 | Candidate revision tracking | updated evidence leaves prior observation history intact |
| PR36-370 | Stale candidate detection | outdated input versions held pending revalidation |
| PR36-371 | Learning proposal preview | shows intended technical effect and affected scope |
| PR36-372 | Learning approval authorization | only authorized role can commit applicable change |
| PR36-373 | Learning batch review preview | eligible and excluded counts match current snapshot |
| PR36-374 | Batch review stale-version guard | concurrent changes prevent stale batch application |
| PR36-375 | Review action idempotency | repeated request does not duplicate approval or learning effect |
| PR36-376 | Rejection and hold semantics | declined item cannot silently reappear without changed evidence |
| PR36-377 | Learning review priority | age and operator-set urgency cannot override approval requirements |
| PR36-378 | Review queue cursor | static large queue paginates without missing candidates |
| PR36-379 | Learning notification deduplication | same pending state does not flood notifications |
| PR36-380 | Configuration change validation | unsupported parameter or out-of-range value rejected |
| PR36-381 | Configuration transaction | approved technical config and audit receipt commit together |
| PR36-382 | Configuration rollback preview | affected version and intended reversal shown before action |
| PR36-383 | Configuration rollback verification | authorized reversal restores known version with receipt |
| PR36-384 | Learning sandbox evaluation | candidate change tested against synthetic fixture before approval |
| PR36-385 | Regression comparison | baseline and candidate metrics reported using same fixture version |
| PR36-386 | Outcome feedback provenance | explicit feedback linked to technical change and source |
| PR36-387 | Learning feedback idempotency | same outcome receipt does not duplicate lesson |
| PR36-388 | Automatic rule disable switch | operator can stop permitted automation without deleting queue |
| PR36-389 | Retry budget for technical failures | restart preserves bounded attempt history |
| PR36-390 | Dead-letter learning observations | exhausted technical errors retain actionable reason |
| PR36-391 | Learning projection reconciliation | accepted observations and visible active state agree |
| PR36-392 | Learning audit export | aggregate counts and redacted reason codes only by default |
| PR36-393 | Learning UI empty and blocked states | unavailable source and zero queue shown distinctly |
| PR36-394 | Learning schema migration | legacy decisions retained and unknown eligibility held |
| PR36-395 | Learning access regression suite | cross-scope, sensitive inference and unauthorized changes denied |
| PR36-396 | Learning fault injection suite | failed config and interrupted review leave coherent state |
| PR36-397 | Large review queue benchmark | bounded query latency and memory with synthetic load |
| PR36-398 | Learning quality acceptance fixtures | safe technical improvements distinguishable from unsupported changes |
| PR36-399 | Unattended learning soak | permitted routine work advances while protected review remains queued |
| PR36-400 | Learning review acceptance report | historical 843 review items compared to fresh eligible and protected counts |
