# PR37-300 — Manual subsystem acceptance evidence matrix

Frozen scope: per-subsystem native call, permission, synthetic, fault, migration, live-host and owner-proof distinctions; missing evidence remains explicitly partial or blocked.

The new executable read-only review tool `scripts/pr51_subsystem_acceptance_review.py` builds a deterministic matrix for 12 declared subsystem domains and seven evidence categories from a bounded local JSON declaration on standard input. It separates missing and declared-unverified receipts, binds declarations to one candidate SHA-256, rejects ambiguous duplicate slots/digest reuse, foreign candidates, unknown fields and malformed/oversized input. A complete set of declarations is still blocked pending independent review, with zero verified acceptance. It neither reads the asserted receipt files nor grants authority, invokes a service, triggers a release, or checks a real host. No underlying acceptance or deployment gate was changed.

Source `203b8d79c6d1625c3b46b8c36bdaf1630437bfa4`; fixture `acee30795f4b13e2ae4137c0a3dfe398519e6af2`. Nine synthetic offline tests cover empty, mixed and complete declarations, invalid and duplicate metadata, deterministic detached results, bounded input and command output.

**PR37-300 remains partial:** actual authoritative subsystem coverage, independently authenticated native/permission/fault/migration/live-host receipts, integration with existing operator review, and owner acceptance remain pending. All 500 original IDs and 85 local closures remain unchanged.

145 evidence index and six disposition plus nine new checks, 160/160 selected, no forbidden effects or skips.
