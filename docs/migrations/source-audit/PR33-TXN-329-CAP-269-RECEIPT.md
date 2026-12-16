# Transaction 329 — LT-FS02-CAP-269

Baseline 29dd5c650a52f9bdb1a2c09499642322af665d0d; Evidence / Telegram Decoder.

## Source and disposition

`IMPLEMENTED_ISOLATED_UNREAD_COUNTER_DECODER / NATIVE_ROUTING_AND_LOCKED_SOURCE_PARITY_PENDING`. Reused Telegram Decoder.md v1 (file ID/reported size match, locked v12 unavailable), lines 97–104, 169–185: gray numbered circle = muted chat unread counter, blue = unmuted; counter describes observing account UI, not another person's attention or intent. Added capture-bound offline decoder, separating color/mute semantics from literal count visibility and preserving unknown or truncated values without reconstruction or inferred zero. Exact unread provenance extends existing contextual governance and offline guard across inspected generic decoder, reviewed migration and native event/action/episode paths. No source-tier promotion, account access, collection, inferred read receipt or state mutation. Nine synthetic regression tests authored, not executed. Native routing/readback and exact locked-source/executable/behavioral parity pending. Receipt `docs/migrations/source-audit/PR33-TXN-329-CAP-269-RECEIPT.md`. CAP-270 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. The normalized badge signals, visibility enum and positive ASCII integer bound are destination implementation decisions. Unknown color does not determine mute state; partial or capped text is retained, not interpreted as exact count. Missing badge does not establish zero. No read-receipt linkage or prior record rewrite. Only declared structured provenance is guarded; concealed or mislabeled data is not detected. Native routing remains disabled. No real-person records committed.
