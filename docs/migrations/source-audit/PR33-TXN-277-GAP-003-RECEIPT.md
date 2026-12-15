# PR #33 transaction 277 — GAP-003

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_DELETED_SOURCE_RECOVERY_LIMITATION  
**Severity:** HIGH

Source: Learning Thor forensic audit continuation volume 02 §25, GAP-003; companion coverage ledger row 277. Deleted conversations/files are not recoverable through the current audit surfaces. Lost material may include abandoned or superseded lineage or unique behavior. No owner-held export/backup or comparable stable-ID missing-item inventory was supplied for this transaction. Exact missing/deleted totals and unrecovered content remain UNKNOWN. Absence from a retrieval result, index or backup is not evidence of deletion.

Recovery path: use only authorized user-held original exports/backups when available. Keep private bytes and manifests local. For the same source project and same exact byte representation, supply the metadata-only schema MSC-MISSING-SOURCE-BACKUP-MANIFEST-1.0, role MISSING_REFERENCE_INVENTORY or OWNER_HELD_BACKUP, project_id, source_ref, records (kind CONVERSATION or FILE, stable item_id, content_sha256 and byte_length; unknown claims null). Use `services/migrations/msc_missing_source_backup_reconciliation.py` reconcile_missing_source_backups(missing_manifest=..., backup_manifest=...). Matching claims identify candidates only; independently verify actual bytes, provenance and source scope before native Ingest and owner review. Unknown/conflicting/unlisted references remain explicit; backup-only references require separate evidence review. Do not label any missing item deleted without independent evidence. No raw payload accepted or source bytes read, no platform deletion bypass, no automatic ingest, no source/destination mutation, no new runtime route. Never substitute synthetic recovered content or silently promote inferred behavior.

MSC must retain this gap in acceptance reconciliation; any recovered material is a subsequent evidence-backed review, preserving provenance, historical lineage and current owner gates. Checked transaction denotes formal disposition, not gap closure.

Validation: 12 isolated regression fixtures in `tests/test_missing_source_backup_reconciliation.py` authored, not executed. No GitHub Actions. Transaction 278 untouched.
