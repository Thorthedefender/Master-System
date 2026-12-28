# Transaction 332 — LT-FS02-CAP-272

Baseline 3d7d14850aedcde56bfc27275096fe88338997d3; Evidence / Telegram Decoder.

## Source and disposition

`BOUNDED_ANONYMOUS_EXACT_STATUS_CATEGORY / TIMESTAMP_RETENTION_EXCLUDED / LOCKED_SOURCE_AND_EXECUTABLE_PARITY_PENDING`. Reused Telegram Decoder.md v1 (matching file ID/reported size; locked v12 unavailable), lines 340–367: explicit exact-status UI is distinct from message-level view receipts. Added isolated anonymous category classifier accepting only a declared UI role, returning LAST_SEEN_EXACT or unknown without collecting, parsing or retaining the time, raw status, identity, history or capture. Explicit category provenance blocked by the existing offline UI guard on inspected generic decoder, reviewed migration and event/action/episode paths. Six synthetic regression methods authored, not executed. No native persistence, account access, polling, source-tier promotion, message-view inference, or relational/wall/gate/calibration mutation. Source timestamp-preservation behavior intentionally excluded; this is a bounded disposition, not full parity. Legacy presence paths not comprehensively audited. Receipt `docs/migrations/source-audit/PR33-TXN-332-CAP-272-RECEIPT.md`. CAP-273 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. Category labels are destination implementation choices. An exact UI role is not a timestamp, read receipt, or verified current status. CAP-273 precision and later raw-status behavior remain unstarted. No real-person data committed. The explicit guard is not a comprehensive legacy presence audit.
