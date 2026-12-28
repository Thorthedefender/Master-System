# PR38-04 — dependency review, retry and graph integrity

**PARTIAL**. PR38-02/03 repaired local store pieces remain integration-gated; this is the next independent Calendar repair. Exact parent 0feb8cb6d36476433947fff4b0a9fca4d238921c.

Four ordinary synthetic cases exposed missing behavior before repair: longer dependency cycle, cancelled-event admission, duplicate submit, and a missing read-only preview; interruption rollback was already correct. The implementation now evaluates a bounded dependency graph inside a consistent snapshot, holds cancelled/superseded or inconsistent dependency evidence, rejects cyclic additions, and returns the original row for exact repeat requests without a duplicate audit. A read-only preview grants no authority; the write independently rechecks under the writer transaction. The bound is 512 visited records/2048 edges and an exceeded bound holds. Shared acyclic prerequisites remain valid. No existing edge or event is automatically rewritten, removed or repaired.

**7/7** dependency fixture checks passed (including ordinary concurrent requests, shared prerequisite, prior rollback, retry and preview). **101/101 total selected local checks**, including the previous ninety-four. Disposable synthetic stores only; audited fixture permits only local read-only SQLite URI in fixture root, no external network/subprocess/database or writes beyond fixture root. No inherited tests modified.

Remaining: reviewable event cancellation/correction and reminder behavior, native API/authorization and owner acceptance. The preview is an internal store primitive, not a new external service or automatic workflow. No production data, new migration, external actions, CI dispatch or deployment. No closure of PR38-04 or broader inherited deliverables.
