# Transaction 323 — LT-FS02-CAP-263

Baseline PR43 head 6c9ee549fd6d855c508b95ccacbe29dfbf2859a7. Owner: Evidence / Telegram Decoder. Scope: availability is not viewing.

## Source reconciliation

Reuse transaction 322's recovered Telegram Decoder.md, file ID file_00000000b64481f5b6ee3146da072700, reported 35119 bytes, retrieved version 1 versus inventory lock version 12. The text explicitly separates Story availability from viewing; neither missing evidence nor availability proves an actual view. Exact locked bytes and independent source parity are unavailable.

## Gap and destination repair

The structured CAP-262 decoder already emitted unknown viewed/reaction fields, but the reviewed-interaction materializer normally created an action and episode for every bound observation, even contextual metadata. It did not isolate availability rows before message correction/adjacency processing. Generic telemetry labels could also mask availability provenance.

- Recognize explicit structured availability fields/schema and exact normalized telemetry labels, without inspecting ordinary text for provenance.
- Availability-only policy takes precedence over conflicting generic context labels. It explicitly cannot prove a Story view or create a view receipt.
- Decoder rejects mixed availability and message/view/action claims; separate source rows are required. Migration prevalidates these rows before writes, excludes them from message adjacency and correction, and records a separately identified non-live context event with the reviewed source-tier assignment and source cursor. No episode, text payload or action is created for the availability row.
- Native event writer forces availability provenance non-live, rejects episode attachment, supersession and directly embedded view/message receipts. Native action writer blocks explicitly declared availability metadata and actions linked to identified availability events; explicitly labelled availability cannot create episode credit.
- No external collection, pixel analysis, viewer or reaction receipt decoder, source tier promotion, or live wall/gate/calibration/relationship state mutation.
- This is a forward guard on inspected structured paths, not a claim of exhaustive detection of concealed or falsely relabelled provenance. Earlier stored records are not rewritten or silently reclassified. Native readback, legacy-data audit and independent byte-bound source parity remain pending.

## Verification

Six additional regression methods cover mixed message/view claims, contextual precedence, reviewed migration persistence and counts, action rejection, native runtime exclusion, direct embedded receipt rejection, and pre-write rejection. Existing fixtures and earlier decoder tests retained. Relational and Ingest route contracts parsed as JSON. Executable tests not run in this connector-only turn. No GitHub Actions. CAP-264 viewer telemetry and later transactions remain open.

Disposition: IMPLEMENTED_AVAILABILITY_VIEW_AUTHORITY_SEPARATION / SOURCE_VERSION_AND_EXECUTABLE_PARITY_PENDING.
