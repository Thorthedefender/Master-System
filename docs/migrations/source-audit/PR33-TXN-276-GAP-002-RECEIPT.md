# PR #33 transaction 276 — GAP-002

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_CONFIGURATION_ACCESS_LIMITATION  
**Severity:** HIGH

Source: Learning Thor forensic audit continuation volume 02 §25 GAP-002. The historical audit could not establish full project/system instruction coverage. Recovered behaviors and artifact definitions are not proof of exact configuration or instruction text. Available interfaces in this transaction did not provide an authorized comparable capture of the source project's owner-visible configuration. Restricted or platform-internal instructions remain out of scope; no attempt to extract, reconstruct, export, or disclose them.

Recovery: obtain only owner-visible project instructions/configuration through supported authorized product controls if available, preserve original bytes locally and generate SHA-256 and byte-length claims over the same exact representation. Build two manifests with schema MSC-OWNER-VISIBLE-INSTRUCTION-MANIFEST-1.0, role AUDIT_BASELINE or OWNER_VISIBLE_CAPTURE, project_id, source_ref, records (kind OWNER_VISIBLE_PROJECT_INSTRUCTIONS or OWNER_VISIBLE_PROJECT_CONFIGURATION, content_sha256, byte_length; unknown claims null). Use `services/migrations/msc_project_instruction_reconciliation.py` reconcile_project_instructions(audit_manifest=..., owner_manifest=...). Only metadata claims are compared. Do not put private configuration or source manifests into Git. Unknown kinds, raw text, cross-project comparisons, duplicate kinds and malformed claims rejected. Matching claims do not authenticate bytes, establish complete configuration, prove behavior or close the gap.

MSC must validate independently recovered behavioral contracts through existing PAT and parallel-run acceptance without assuming unrecovered instructions. New evidence-backed differences belong in a subsequent source review. No automatic configuration installation, no source or destination state writes, no access bypass, no new runtime route. The checked transaction denotes disposition only; the gap remains open.

Validation: 12 isolated regression fixtures in `tests/test_project_instruction_reconciliation.py` authored, not executed. No GitHub Actions. Transaction 277 untouched.
