# PR #33 transaction 289 — GAP-015

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_VERSION_BOUND_CURSOR_ACCEPTANCE  
**Severity:** MEDIUM

The original GAP-015 audit row is retained as an earlier checkpoint, not a claim about every later source version. CAP-254 transaction 91 already provides the native Historian cursor resolver and integrity-checked persisted receipts with source cutoff 2026-09-30.

| Frozen source state | Complete through | Visible through | Next ingest |
|---|---|---|---|
| Stale pointer | 2025-10-18 EOD | 2025-10-19 ~14:52 PARTIAL | 2025-10-19 continuation |
| Superseded cursor | 2025-10-19 EOD | 2025-10-20 ~17:02 PARTIAL | 2025-10-20 continuation |
| Current primary at frozen cutoff | 2025-10-20 EOD (supplied horizon ~19:05) | 2025-10-20 ~19:05 | 2025-10-21 |

The validated Sweep-02 inventory lock registers these paths under /Learning Thor/Historical Reconstruction/: Historical Reconstruction Current Head.json (1670 bytes), Thor-Els Historical Reconstruction through 2025-10-20 PARTIAL.md (110420 bytes), and Thor-Els Historical Reconstruction CURRENT.md (121234 bytes). These are locked metadata sizes, not independently verified source-byte identities.

Targeted Library title retrieval located the CURRENT document (reported size 506593) and Current Head JSON (reported size 3346), but did not return the exact standalone PARTIAL title. CURRENT text retrieval corroborated sections 37, 41 and 45 with all three horizons above, and section 46 includes subsequent Oct21–22 coverage. The retrieved sizes differ from the frozen inventory; content snippets corroborate historical checkpoints but are not exact-byte or version identity proof. Later material is not automatically promoted into the September 30 frozen scope; this receipt does not assert that Oct20 is the newest global historical head, nor that later material is complete. The continuation beyond the locked source must be separately reconciled against exact authorized versions and source horizons.

Three added regression fixtures exercise the existing native resolver: source references and sizes against the validated lock; exact superseded partial checkpoint retained alongside the controlling frozen cursor and persisted readback; two competing current primaries rejected before persistence. The third fixture uses a synthetic conflict, not historical evidence. Existing tests cover future completeness, tamper-aware deduplication and historical/live separation. Tests authored but not executed.

Acceptance remains open for exact original byte/version verification, native ingestion and owner-reviewed source-specific readback; no source mutation, global-head promotion, new route, reconstructed missing material or change to CAP-254 authority. Transaction 290 remains untouched. No GitHub Actions.
