# PR37-059 carryover — working-context run isolation

**Local engineering closure for existing run-local attention scratch store.** Original scope: concurrent working context cannot cross/overwrite; expiration and exact binding. The local bridge is not authentication or an authorization grant.

Restrictive repair: require explicit bounded cycle identifier for run-scoped creation; validate stored parent run reference shape before the existing exact feedback lookup; normalize only valid aware receipt times to evaluate expiry, hold malformed timestamp. Existing per-run context check, no run overwrite, expired no-read/no-feedback and legacy same-cycle requirement unchanged. No new access path or authority.

Validation: 5/5 actual disposable AttentionFabricStore tests (three unchanged native concurrency/cross-read/expiry and legacy exact-cycle fixtures, two new missing reference/malformed time checks). Initial fixture import lacked local evidence-label dependency; rerun with exact source. Zero external socket/subprocess/DB beyond synthetic fixtures; no actual private data, execution or cross-service mutation.

Actual native coordinator/host/owner acceptance still pending. No CI, branch publication or deployment.
