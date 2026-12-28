# PR33 Transaction 269 — LT-AUDIT-MIG-017 / CAP-017 Source-trace command

**Disposition:** GUARDED_NATIVE_SOURCE_TRACE_AND_CORRECTION_LINEAGE_INSPECTION / SEMANTIC_CLAIM_PROOF_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-19

## Native scope and contract

Learning Thor forensic C03/C04; Volume 01 CMD-018 (`where did that come from?`); Volume 02 CAP-017. The original statement is an *interpretation to audit*; a decision-to-event pointer is a registered native association, not proof that the decision or the user's free-text statement accurately reflects the raw observation.

Exact owner-role-guarded `POST /api/relational/evidence/source-trace` with command, relation, verbatim claim, `target_kind=event|decision`, `target_id` and optional timezone-aware `knowledge_cutoff`.

- Native scoped event identity/revision/evidence unit/tier/modality/origin and EventTime/AvailableToEngineAt/IngestedAt are read in place. Source ref is never disclosed, only hashes. As-known-at queries withhold events available or actually ingested after requested cutoff and derived decisions created later.
- Native `evidence_text_payloads` SHA-256 and stored UTF-8 byte length are recomputed within a bounded payload. Missing or conflicting exact-text hash is explicitly UNKNOWN/CONFLICT; an internally matching stored hash still **does not authenticate the external original** or prove that the claimed interpretation is true. No private raw text or full source locations are emitted.
- Existing derived decision references and decision payload/source/prestate SHA hashes remain derived references, not source evidence. Existing native user and text correction sequences are displayed as bounded, relation-scoped correction lineage (not semantic truth, consent, or completeness). Native user correction writeback is NOT invoked: `RelationalCalibrationStore.record_user_correction` requires a separate independently validated source recheck and owner decision, preserves original raw source, and records correction lineage.
- No screenshot decoder, source ingestion, event rewriting, decision creation, automatic correction, wall/live/formal/historical state, EOD, consent, gate, calibration, Growth Engine, provenance rewrite, or GitHub Actions.

## Files and pending acceptance

Added `services/system/msc_source_trace_command.py`, `tests/test_source_trace_command.py` with 19 isolated SQLite fixture tests **written, not executed**, guarded POST, contract v1.216.0, build and repair ledger updates. Source-project representative private claim/source/correction semantic parity, original external artifact integrity verification, native correction approval, full 00–255 validation and owner acceptance remain pending.

**Next transaction: 270 — LT-AUDIT-MIG-018 — Contextual continuation.**
