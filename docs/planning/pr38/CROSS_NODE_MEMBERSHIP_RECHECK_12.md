# PR38-12 — exact membership review recheck

Exact parent a2882e0de30e32ddf16d9540920f9f41319f0a90. Reproduced that adding an explicitly authorized synthetic participant without changing the primary subject revision left the prior reference review digest unchanged. The versioned, read-only review binding now includes the complete validated association membership and member revisions from the same existing snapshot. An optional prior digest is meaningful only alongside the exact primary subject and revision. Changed review returns held, without member labels or identifiers; unchanged explicit association replay preserves the prior review. Existing unpinned contract and grant requirements are unchanged; no new route, grant, inference or authority.

Three new synthetic checks reproduced one failure and two missing-recheck errors; after repair 35/35 selected enrollment, grant, review-page, legacy-inventory and reference tests passed. All unchanged fixture source blobs matched the parent. No real records, network, external action or downstream write. Old review fingerprints require a fresh review under the new version. Revert this candidate to restore the previous implementation.

PARTIAL: actual cross-node consumer integration, separate authentic authority, and live owner acceptance remain pending. The digest is not a write permit.
