# Transaction 333 — LT-FS02-CAP-273

Baseline f37ad213c431544f8365efcdddad04b3eaa5d738; Evidence / Telegram Decoder.

## Source and disposition

`IMPLEMENTED_BOUNDED_ANONYMOUS_PRECISION_VOCABULARY / LOCKED_SOURCE_AND_EXECUTABLE_PARITY_PENDING`. Reused Telegram Decoder.md v1 (matching file ID/reported size; locked v12 unavailable), lines 340–367. Added isolated classification of declared UI categories with screenshot_time/exact/coarse/unknown display precision and EXACT/COARSE/UNKNOWN last-seen precision; online has no last-seen precision and coarse never becomes an exact timestamp. Precision describes the display category only, not verified activity. No timestamps, raw text, identities, history, collection, polling, live status, source-tier promotion, relational evidence or state mutation. Explicit precision schema/labels blocked by existing offline UI guard on inspected generic decoder, reviewed migration and event/action/episode paths. Legacy decode_presence and CAP-271/272 classifiers unchanged. Seven synthetic regression methods authored, not executed. Locked-source parity, native readback and legacy audit remain pending; no full parity claim. Receipt `docs/migrations/source-audit/PR33-TXN-333-CAP-273-RECEIPT.md`. CAP-274 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. Distinguishing display precision from last-seen precision for ONLINE_NOW is a destination modeling choice. Only exact declared category labels are accepted; none retains time or identifies a person. CAP-274 raw-status preservation remains unstarted. No real-person data committed.
