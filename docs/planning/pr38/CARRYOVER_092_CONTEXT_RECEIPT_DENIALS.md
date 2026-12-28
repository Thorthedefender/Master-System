# PR37-092 — mandatory context receipt integrity

Status: LOCAL ENGINEERING CLOSED for the existing deterministic receipt wrapper only. Three reproduced defects: nested Boolean counts accepted as integer counts, inconsistent receipt type silently equated, and malformed constraints caused generic exception. Require canonical type-sensitive receipt comparison and explicit mandatory container checks. Seven prior checks (including 12 seeded retained-constraint fixture variants) and three new tests pass (10/10). No changes to selection limits, context retrieval, actual reasoning or autonomy; preservation is not semantic comprehension or permission. Tests pure, no network/subprocess/SQLite.

Actual native and host/owner acceptance pending. No publication, CI or deployment.
