# PR37-005 carryover — writer arbitration

**Local engineering closure** for the original process-local writer arbitration scope. Original acceptance: conflicting owners hold mutation and produce typed conflict. Mandatory negative scenario: race two claimants; one authoritative fixture effect. Existing native guard uses a same-storage identity and revision, with documented process-local limitation.

Defensive repair: reject malformed run and revision metadata before allocation or admission; read-only revision inspection and a failed stale unknown-scope claim no longer allocate state. Explicitly reject deferred bodies on synchronous arbitration. Existing cooperative fence, conflict receipts, scope path handling, authority denial and invalidation on operation exit remain unchanged.

Validation: 5/5 selected local checks, two exact inherited (same native-path claimants on threads, only one fixture effect; nested and failed-operation revision invalidation) plus three new (invalid metadata, inspection/failed claim nonallocation, deferred declaration rejection). Before fix synthetic invalid declaration was accepted and malformed metadata could enter; initial fixture had an assertion follow-on error, so no inflated baseline failure count. Final synthetic run zero forbidden socket/subprocess/SQLite operations. No actual store mutation, real process competition, network, broad runtime or expanded capability.

Original local acceptance is demonstrated by the existing guard and new regression fixtures. Formal/deployed multi-process ownership and actual host acceptance remain pending; no claim of distributed isolation or database-wide atomicity. Carryover snapshot remains intact. No branch publication or CI.
