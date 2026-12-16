# PR #33 transaction 275 — GAP-001

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_SOURCE_ACCESS_BLOCKER  
**Severity:** CRITICAL FORENSIC COVERAGE

Source: Learning Thor forensic audit continuation volume 02 §25 and §25.1, original dossier audit-surface note. The audit used available conversation context and surviving indexed material, not exhaustive raw chat enumeration. The available tools for this transaction do not expose a first-class raw Project conversation export. No official owner-supplied export or stable raw chat ID manifest was available for comparison. This is not a claim about all product versions or external export options.

Unresolved: missing conversations, shorthand, corrections, abandoned experiments and branches may exist. No total, coverage percentage, complete raw turn order or absence claim is justified. Do not promote recovered summaries to verbatim conversation evidence. No source access or mutation attempted.

Recovery: owner obtains an authorized official export if available, verifies project membership and source bytes locally, preserves original export hash, and builds a baseline manifest from independently recovered stable conversation IDs, titles, offset-bearing creation/update times and SHA-256 of a common exact content representation. Unknown values stay null. Do not invent IDs for thematic clusters. Supply normalized manifests to `services/migrations/msc_conversation_export_reconciliation.py` via reconcile_conversation_exports(audit_manifest=..., export_manifest=...). Envelope schema MSC-CONVERSATION-COMPARISON-MANIFEST-1.0, role AUDIT_BASELINE or OWNER_SUPPLIED_EXPORT, project_id, source_ref, source_sha256, records (conversation_id, title, created_at, updated_at, content_sha256). The helper does not parse arbitrary account exports, authenticate membership or hashes, or accept raw conversation text. Compare only matching IDs and fields; output metadata differences and source digest claims; matching manifests do not close GAP-001. Keep sensitive source IDs/hashes/manifests in owner-authorized local storage, not committed source material.

Closure requires independently verified source scope, original raw-byte preservation and reconciliation of recovered missing behavior through a new evidence-backed audit. No automatic closure, no runtime route, no evidence ingestion. Transaction checklist indicates disposition only, not recovery.

Validation: 12 regression fixtures in `tests/test_conversation_export_reconciliation.py` authored, not run. No GitHub Actions. Transaction 276 untouched.
