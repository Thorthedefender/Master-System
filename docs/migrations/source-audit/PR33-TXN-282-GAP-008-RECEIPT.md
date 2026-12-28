# PR #33 transaction 282 — GAP-008

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_HISTORICAL_DEFINITION_LIMITATION  
**Severity:** MEDIUM

Source: Learning Thor forensic audit continuation volume 02 §25 GAP-008; companion coverage ledger row 282. Some superseded versions are referenced by lineage without complete surviving definitions; exact old behavior cannot always be reconstructed. Preserve version references as UNKNOWN where definitions are absent. No comparable authorized complete historical definitions were supplied for this transaction. Missing historical definitions must not be inferred from newer versions, numeric version order, output examples or current-head state.

Recovery: preserve explicit source-project, family and version identities, cited lineage and supersession references, and any separately recovered definition artifact provenance. Keep private definitions and manifests local. Use metadata-only MSC-HISTORICAL-VERSION-LINEAGE-MANIFEST-1.0 with project_id, source_ref, versions (family_id, version_id, lineage_refs, definition_claim ABSENT/PARTIAL_CLAIM/COMPLETE_CLAIM/UNKNOWN, definition_ref and definition_sha256_claim, null where unavailable), and supersession_claims (family_id, older_version_id, successor_version_id, source_refs). Absent or unknown claims cannot carry definition metadata. Partial/complete claims require a source reference; hashes are optional unverified claims. Duplicate scoped identities and duplicate/self edges rejected; contradictory claims remain unverified, not resolved. A referenced endpoint without a supplied record is retained as an UNKNOWN version, with citation provenance, not a synthetic definition.

Offline helper `services/migrations/msc_historical_version_lineage_register.py` register_historical_version_lineage(manifest=...) normalizes source metadata and computes a canonical claim hash. Even a complete-definition claim is not verified completeness, actual bytes, semantics or historical behavioral parity. Do not install, interpolate, synthesize, or execute historical definitions. Keep historical behavior UNKNOWN until independently recovered, authenticated and accepted by native source/domain review. No source/destination writes, runtime route, current-head resolution, promotion or automatic ingest. The existing Current Heads adapter is unchanged.

Retain GAP-008 in acceptance reconciliation. A checked transaction is formal disposition, not gap closure; exact historical version count and parity remain UNKNOWN. GAP-009, the missing R/S calibration v0.3, is separate and untouched.

Validation: 16 isolated regression fixtures in `tests/test_historical_version_lineage_register.py` authored, not executed. No GitHub Actions.
