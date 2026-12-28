# PR38-09 — read-only Finance–Calendar link preview

Added explicit selected person, obligation, calendar and preceding obligation-revision requirements. Both persisted records must be active and match the selected person. Missing and foreign rows return identical unavailable results; stale revision, unknown date and inactive records hold. Exact preview identifies both source revisions and hashes only minimal review facts. The Calendar-facing title is generic; payee, amount, account and source content are omitted. No actual authorization is asserted; both stores are read-only and future review must verify permissions and revisions. No event or candidate creation or financial action.

Validation: 149/149 selected synthetic local checks (four new) covering deterministic minimal preview, absent/foreign scope, stale/retired obligation and unknown due date. Verified source stores and temporal helper match the preceding candidate. Existing test fixtures unchanged; network, subprocess and SQLite/writes outside fixtures prohibited.

PARTIAL: actual granted authority, persisted candidate/idempotent review, cross-store revision/failure handling and native/UI/host acceptance pending. No publication or CI.
