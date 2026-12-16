# PR #33 transaction 295 — GAP-021

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_DESTINATION_EQUIVALENCE_AUDIT_LIMITATION  
**Severity:** MEDIUM MIGRATION

The original source audit did not directly inspect actual preexisting MSC equivalents. A similarly named engine, an audit mapping or a completed implementation transaction is not source parity.

Direct GitHub comparison of PR33 main base `1d5db6ae2878581fd979dabe2152e6d8f5df353c` and pre-transaction head `9294c80b51859d61b023e6c3a15db0452c935949` returned that base as the merge base, ahead 2061 / behind 0. Both refs are immutable; the current main branch is not substituted for a historical snapshot. Five representative capabilities were directly inspected using targeted source-file reads at the two refs. The detailed static observations, exact paths, symbols, line anchors and bounded dispositions are in `PR33-TXN-295-DESTINATION-BASELINE-AUDIT.json`.

| Capability | Baseline foundation | Specific destination disposition |
|---|---|---|
| CAP-056 / 23 | RelationalCalibrationStore.replay | Extend existing replay with knowledge cutoff |
| CAP-085 / 81 | RelationalHistorian.query_patterns | Extend existing Historian with dedicated negative-control search |
| CAP-254 / 91 | RelationalHistorian.query_patterns | Extend existing Historian with explicit reconstruction cursor |
| CAP-161 / 120 | RelationalCalibrationStore.add_context | New specialized candidate engine over existing store |
| CAP-001 / 253 | RelationalRuntimeController.cold_start | New exact command adapter over existing runtime |

Baseline replay directly read at line 1826 filters event ingest sequence and accepted decisions but does not have the head's knowledge_cutoff parameter. Baseline Historian module contains generic pattern queries/annotations but neither dedicated method above; both appear at head. The two specialized module paths returned 404 at the pinned baseline and were fetched at head; those exact-path observations are not evidence of global absence or a complete historical repository audit. The baseline native cold_start and context-store methods were directly observed. Head Growth Engine adapter delegates to native runtime via the shared native-run function. No original runtime is replaced.

The audit is deliberately representative, not a full mapping of all Audit-1/Sweep-02/Sweep-03 capabilities. Uninspected equivalence remains UNKNOWN. Even the five inspected mappings are static evidence only; runtime behavior, full source parity, native receipt validation and owner acceptance remain unverified. No production changes. Five regression fixtures authored to pin audit refs, ledger linkage, current checkout symbol presence and non-equivalence flags; not executed. They do not authenticate historical source bytes or fetch historical refs.

Further exact baseline mapping and source-specific fixture reconciliation are necessary before full acceptance. Transaction 297 and PAT transactions 298–309 remain open; transaction 296 untouched. No GitHub Actions.
