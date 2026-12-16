# PR #33 transaction 294 — GAP-020

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_ABANDONED_BRANCH_RECOVERY_LIMITATION  
**Severity:** MEDIUM

Raw Project chat enumeration is unavailable. Abandoned experiments and architecture branches that left no surviving artifact may be missing. Absence from the available Library, inventory, code or summaries is not evidence of nonexistence, abandonment or complete lineage. No newly recovered abandoned branch or authoritative exhaustive chat export was supplied.

GAP-008 transaction 282 preserves known historical version identities and missing definitions; GAP-016 transaction 290 preserves experimental status without promotion evidence. Neither is proof of a complete inventory of unnamed or artifact-less historical branches. Existing current-head, version-lineage, experimental and command authority contracts remain unchanged.

Added offline `register_abandoned_branch_recovery(manifest=...)` in `services/migrations/msc_abandoned_branch_recovery_register.py`. The owner-supplied MSC-ABANDONED-BRANCH-RECOVERY-MANIFEST-1.0 envelope contains project_id, capture_ref, capture_sha256 and claims. Each claim requires claim_id, family_id, branch_id, branch_kind (EXPERIMENT/ARCHITECTURE_BRANCH/UNKNOWN), claim_type, source_ref, source_sha256 and value. EXISTENCE_REFERENCE has null value; ARTIFACT_REFERENCE has artifact_ref and optional artifact_sha256; LIFECYCLE_DECLARATION requires explicit EXPERIMENTAL/ACTIVE/ABANDONED/SUPERSEDED; PARENT_REFERENCE names a branch within the same family. Use only owner-mapped identities and cited recoveries; never invent IDs for hypothetical missing constructs. Preserve exact authorized source bytes separately in local storage. No raw conversation text or source definitions committed.

The register groups explicit branch references without manufacturing a definition or resolving lifecycle. Differing kind/lifecycle/parent claims and conflicting same-reference artifact digests remain visible, not ordered or reconciled. Missing parents retain citation claim IDs without creating fictitious branch records. All lineage and lifecycle claims remain unverified, even where multiple supplied references agree; no graph topology or current head is selected. No artifact reference supplied is not proof of missing original bytes. Historical total and coverage stay unknown. The helper does not access accounts, search source archives, authenticate claims, infer chronology, restore a branch or authorize execution.

13 synthetic regression fixtures authored, not executed. Acceptance requires authorized recovered source, independent evidence/identity review and a new evidence-backed sweep for confirmed misses. No exhaustive lineage or promotion claim. Transaction 295 remains untouched. No GitHub Actions.
