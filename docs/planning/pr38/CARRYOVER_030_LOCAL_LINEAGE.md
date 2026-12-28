# PR37-030 carryover — local annotation lineage integrity

Original acceptance: decision/task/dispatch/result share correlation and parent IDs. Existing project-component annotation path records local scope, revision, correlation and parent-linked receipt atomically. It is not an external dispatch chain.

Defensive repair: validate recorded scope, principal, component, correlation, revision, exact expected local lineage and non-authorizing flags before storing, replaying or returning any receipt. Bound stored receipt input and hold malformed/ambiguous metadata instead of disclosing it. Reconstruct only the minimal existing expected receipt after exact comparison; no new authority or execution path.

Validation: 11/11 selected local checks (7 previous namespace/principal checks, unchanged exact PR37 atomic lineage/retry/rollback fixture, 3 new intact and damaged receipt cases). Existing foreign-scope denial, atomic failed receipt write and replay are preserved; fixture damaged receipt held without exposing values or changing original revision. No network, subprocess, real grants/data, live dispatch or DB outside temporary fixtures.

PARTIAL: actual full native decision/task/dispatch/result causal chain and deployed integration remain pending. No new CI, branch publication, merge or deployment.
