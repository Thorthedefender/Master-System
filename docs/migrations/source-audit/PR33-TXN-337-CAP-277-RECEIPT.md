# Transaction 337 — LT-FS02-CAP-277

Baseline 6bbe1108f3a6d6ddc9121c092802ccbb40673c39; Action Sensor / Context.

## Source and disposition

`IMPLEMENTED_BOUNDED_EXPLICIT_REFUSAL_CLASS / LOCKED_SOURCE_AND_EXECUTABLE_PARITY_PENDING`. Telegram Decoder.md v1 (matching file ID/reported size; locked v12 unavailable), lines 218–235 distinguishes explicit unwillingness, declined outcome with unresolved cause, and missing context. Existing legacy decode_availability_willingness inspected, not expanded or certified. Added isolated anonymous explicit refusal classifier: explicit unwillingness preserves closed expressed willingness and declined outcome; a decline without cause preserves unknown willingness; missing context stays unknown. Physical availability, motives and future willingness remain unknown; no refusal override, permission to proceed/retry, consent inference or behavioral reclassification. Explicit schema/labels blocked by existing offline guard on inspected generic decoder, reviewed migration and event/action/episode paths. Seven synthetic regression methods authored, not executed. No identity, text interpretation, native persistence, source-tier promotion or relational/state effects. Native and locked-source parity unverified; legacy paths not comprehensively audited. Receipt `docs/migrations/source-audit/PR33-TXN-337-CAP-277-RECEIPT.md`. CAP-278 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. Classification labels are destination modeling choices, not proof of a person's hidden state. Expressed refusal is respected; physical availability and future willingness are not inferred. No real-person data committed. CAP-278 remains unstarted.
