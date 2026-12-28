# PR33 Transaction 262 — LT-AUDIT-MIG-010 / CAP-010 Packet Auto-Ingest Shorthand

**Disposition:** IMPLEMENTED_BOUNDED_EXACT_SOURCE_INTAKE / AUTO_DECODER_CHAIN_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C04, Volume 01 CMD-011, Volume 02 CAP-010/CO-010.

## Source and native boundary

Learning Thor CMD-011 handles submitted screenshots/messages by exact-source archive, decoding, temporal/source attribution, duplicate control, domain updates and source cursor advancement. Existing MSC has upstream ingest upload/scan, Master source and provenance projections, and native relational domain owner-review candidates. Capturing a generic upstream ingest job is **not** the same as establishing relationship-specific decoded evidence, nor does a candidate prove person or channel attribution.

Transaction 262 adds a guarded request adapter for staging—not falsely claiming—this broader workflow. It accepts POST /api/relational/ingest/packet/shorthand with an exact source envelope and literal confirm_capture=true, through the existing relational device-role authorization. Supported commands: ingest packet, ingest this packet, packet submitted. It offers two exclusive modes:

- exact_text: an explicitly proposed relation, unique request ID and nonempty source text limited to 65,536 UTF-8 bytes. The original text is durably stored *verbatim* in the relational store's cap010_packet_intakes table, hashed with SHA-256, not copied into the response and not normalized into invented events.
- captured_artifact: the original attachment must **already** be archived in native ingest. Both artifact_id and job_id must match an active upstream artifact, with complete required core projections, source SHA-256 and relational domain. The native relational candidate for that job must be pending, active, matching artifact/job/hash, and owner-review-required. This command links only the proven artifact and pending candidate, without copying bytes, inventing OCR, decoding or approving the candidate.

Existing request IDs cannot be reused for changed sources; duplicate exact-content/source references do not acquire new evidence credit or new intake records. The supplied relation is a scope *proposal*, not independent proof of which actors appear in a screenshot or transcript. Neither pathway invokes event classification, temporal inference, calibration, gates, live/formal wall, Growth Engine, EOD or cursor mutation. Responses expressly state PACKET_INTAKE_STAGED_REVIEW_REQUIRED and native_decoder_executed=false.

## Files and acceptance limitations

- services/system/msc_packet_auto_ingest_shorthand.py — new guarded intake adapter and idempotent native SQLite intake storage.
- tests/test_packet_auto_ingest_shorthand.py — 19 isolated mocked/SQLite fixture methods, **written but not run**.
- server_runtime.py — new relational handler; no bypass of existing owner/developer device role policy.
- apps/master-system/route-contracts/relational-route.json — contract schema v1.209.0.
- This receipt, the PR33 build ledger and validation repair register.

No GitHub Actions launched.

**Unverified:** uploaded screenshot pixels and OCR, image/transcript parser execution, source timezone/reply target, correct relation attribution and native owner approval, complete decoder-to-wall chain, bitemporal and source cursor advancement, representative private Learning Thor C04 parity, duplicate race testing, local Python execution, end-to-end 00–255 validation and release/owner acceptance. This is a *bounded source intake* transaction, **not** a claim of completed source semantics auto-ingestion.

**Next:** Transaction 263 — LT-AUDIT-MIG-011 — Save/update/integrate command.
