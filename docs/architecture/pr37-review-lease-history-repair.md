# PR37-160/162: independent review-lease history
The local review lease head was self-sealed: replacing its holder/token digest or
extending a one-second lease to thirty seconds and recomputing its unkeyed hash
could pass the reservation checks. Retired attempt receipts also had only a
generic upper-bound lifetime instead of the actual claim window.

New claims append an independent, generation-keyed copy of their exact receipt
inside the same savepoint as reservation and head publication. The head must
match this retained evidence and its generation sequence. Attempt readback
checks the original claim even after a subsequent claim replaces the head.
Stop, resume and dead-letter evidence inventories include the new history.

The change adds a table without modifying existing tables. Pre-upgrade lease
rows have no trustworthy independent claim evidence, so they fail closed rather
than being silently backfilled from the potentially altered head. An operator
must review and reconcile these records before adopting the change on an
existing persistent environment. Back up and test the migration before any
deployment; rollback remains a separate operator decision. Fresh and
no-lease databases retain normal functionality. No production database or
worker dispatch is enabled. The journal detects inconsistent local records,
not coordinated modification by a principal with unrestricted database write
access. Native authenticated worker identity and external effect verification
remain outside this repair.

Regression coverage includes resealed holder/token and short expiry, history
deletion, historical attempt identity, additive legacy schema migration, and
atomic rollback when the journal insert fails.

An offline, hash-pinned read-only reconciliation preflight is now available;
see [local migration diagnostic](../planning/pr37/LOCAL_LEASE_MIGRATION_PREFLIGHT_2026-12-25.md).
It gives bounded operational hold reasons and never manufactures missing
history, modifies a store, or authorizes a deployment.
