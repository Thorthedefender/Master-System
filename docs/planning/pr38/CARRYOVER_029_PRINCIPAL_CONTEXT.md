# PR37-029 carryover — principal context metadata and narrowing

Original acceptance: nested dispatch cannot replace or lose caller identity. Existing explicit project-scoped component path binds a freshly authorized scope, narrows action set and retains correlation ID.

Defensive repair: require bounded exact project/principal/action identifiers, immutable frozenset action scope and valid correlation metadata before binding; reject mutable scope rather than treat a frozen dataclass holding mutable values as immutable. Existing scope checks, non-authorizing receipts, narrowing and cleanup unchanged. No new authentication, dispatch, grant or capabilities.

Validation: 7/7 selected local checks (three prior scoped namespace, one unchanged PR37 principal propagation, three new malformed/worker/narrowing tests). Existing fixture verifies nested replacement denial and restoration, new tests verify no implicit worker context. Actual scoped native store fixture still passes. No real data or grants, sockets/subprocesses or SQLite outside disposable fixtures.

PARTIAL: broader native dispatch and actual deployed integration remain held; no runtime bootstrap or publication/CI.
