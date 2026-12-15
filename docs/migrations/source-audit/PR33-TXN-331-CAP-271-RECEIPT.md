# Transaction 331 — LT-FS02-CAP-271

Baseline 57e7b5ba6f5578fc8263f35a3000d778f4f76b1a; Evidence / Telegram Decoder.

## Source and disposition

`IMPLEMENTED_ANONYMOUS_ONLINE_SNAPSHOT_DECODER / NATIVE_ROUTING_AND_LOCKED_SOURCE_PARITY_PENDING`. Reused Telegram Decoder.md v1 (file ID/reported size match; locked v12 unavailable), lines 340–367: explicit blue online dot or online status maps to ONLINE_NOW at screenshot time, not a specific message view. Existing legacy decode_presence API retained. Added isolated anonymous one-snapshot classifier, no identity, timestamp storage, history, polling, account access, or live-status assertion. Missing/obscured signal remains unknown, not offline; other signal types rejected. New schema/explicit labels blocked by existing offline UI guard on inspected generic decoder, reviewed row migration and event/action/episode paths. No source-tier promotion, receipt, behavioral inference or state mutation. Six synthetic tests authored, not executed. Existing legacy presence paths not comprehensively audited, native persistence intentionally excluded, exact locked-source/executable parity pending. Receipt `docs/migrations/source-audit/PR33-TXN-331-CAP-271-RECEIPT.md`. CAP-272 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. Normalized UI signal names are destination implementation choices. The classifier deliberately takes no identity or capture timestamp and cannot establish a current person's status. LAST_SEEN_EXACT, precision and raw status text remain subsequent transactions. No real-person records committed. New snapshot guard recognizes declared provenance only; no assertion that historical legacy presence records are safe.
