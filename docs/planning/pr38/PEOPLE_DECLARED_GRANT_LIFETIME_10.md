# PR38-10 — declared enrollment-grant lifetime

Enforce explicitly declared not-before and expiry instants and revocation in owner-configured enrollment grant admission. Reject malformed, naive and inverted time declarations; check expiry when scope authorizes an action. Bind declared normalized validity windows into review/idempotency fingerprints. Existing grants with no declared window retain compatibility; they do not constitute proof of real-world consent. Revocation is checked when a request reauthorizes; this is not a new live revocation service.

Validation: 154/154 selected synthetic local checks, five new fixtures with synthetic grant declarations covering valid, inactive, malformed and expiry-at-use cases plus compatibility. No actual grants, enrollment, private data or external service accessed. No new authorization path or privilege; only restrictive behavior.

PARTIAL: full existing native HTTP regression, actual authority and enrollment/withdrawal acceptance, consent provisioning policy and owner review remain pending. No CI, publication, deployment or merge.
