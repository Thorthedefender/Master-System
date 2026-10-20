# PR33 Transaction 246 — LT-AUDIT-MIG-237 / CAP-237 Evidence/Provenance Inspector

**Disposition:** IMPLEMENTED_REDACTED_INSPECTION / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Source:** Learning Thor C03/C04; native relational store evidence and audit sources  
**Date:** 2026-10-18

## Reconciled foundation and source boundary

`RELATIONAL_STORE.state(relation_id, limit=200)` already offers native, strictly relation-filtered event, text payload, correction sequence, user correction and audit inventories; their owner engines retain source and correction authority. The existing GET verifies a selected relation before taking this snapshot. This transaction does not bypass the store, launch a parallel importer or promote historical artifacts. It does not open raw private C03/C04 files in the web view.

## Implemented inspector

`services/relational/msc_evidence_provenance_inspector.py` checks verified one-relation input, rejects source rows missing the relation key or claiming another relation, rejects malformed and over-200 lists, and exports five redacted source-lane counts. An eight-field per-event presence/missing matrix and first-ten ordinal-only missing-field-name samples make missing structural provenance discoverable without outputting values, IDs, hashes, raw text or private metadata. Nine audit obligations remain unverified even when fields are present or source records claim success. Source presence is not identity proof, bitemporal authenticity, hash verification, consent, an append-only chain or cross-Fabric lineage.

The inspector is a separate top-level canonical dashboard projection outside its 28 required sections. Accessible fail-closed UI, route contract v1.203.0, 19 focused regression fixtures and both PR33 ledger updates accompany this receipt. No state mutation, evidence promotion, replay, execution or GitHub Actions.

## Open acceptance debt

Private representative C03/C04 fixture equivalence, source ref/revision authentication, evidence-unit uniqueness, genuine hash recheck, historical knowledge cutoff, append-only correction and audit integrity, cross-Fabric reconciliation, owner/consent authorization, corpus completeness, native persistence and full 00–255 executable validation remain **UNVERIFIED**. Historical user-triggered full verification run #14 remains **FAILED**. Separate CAP-224 trajectory frontend index regression is still open.

**Next:** transaction 247 — Local-fault router. Stop after 246.
