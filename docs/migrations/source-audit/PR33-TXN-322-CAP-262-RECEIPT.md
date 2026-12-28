# Transaction 322 — LT-FS02-CAP-262

Baseline PR43 head 024adf16f1dea5a4460cbb6d5150f01dcd036e9d. Owner: Evidence / Telegram Decoder. Scope: CAP-262 only.

## Source reconciliation

Sweep-02 inventory locks /Learning Thor/Telegram Decoder.md, file ID file_00000000b64481f5b6ee3146da072700, version 12, size 35119 bytes. Retrieved exact-title text has the same file ID and reported size, but version 1. The URL-encoded similarly named document is a distinct source and was not substituted. No independently verified original byte digest or locked version obtained.

The recovered Stories — Availability section describes a green ring surrounding an avatar as availability of Story content to the observing account. An expanded Story strip identifies separate accounts, and explicit account navigation may show the available post count. Preserve the availability/account/post-count/specific-story chain. Audience membership is unknown unless explicitly displayed. This is contextual UI metadata, not an inferred relationship outcome. Availability alone is not a viewing record. Viewer and reaction decoding are separate later capabilities.

## Destination change

- Extend the existing structured interaction decoder with MSC-TELEGRAM-STORY-AVAILABILITY-1.0 and an optional nested story_availability observation, preserving all unrelated packet outputs.
- Only explicit green-avatar-ring or expanded-story-strip-account signals are recognized. Missing signal yields UNKNOWN; missing source or account binding yields UNBOUND_AVAILABILITY_SIGNAL. Bound signal yields AVAILABLE_AT_SOURCE_CAPTURE, not present-day availability. Preserve a supplied offset-aware observation timestamp and declared historical/current/unknown lane; never invent the clock, audience or missing post count.
- Reject malformed values, unsupported nested fields, conflicting details without availability, and invalid counts/timestamps. The function only accepts structured observations; it neither examines screenshot pixels nor connects to a Telegram account.
- Existing Ingest source-tier governor recognizes exactly story_availability and telegram_story_availability as low-weight contextual metadata; no numerical weight is invented. Existing provenance tier remains separate from semantic authority. This transaction does not create or promote evidence, view/reaction receipts, relationship state, consent, gates, calibration or runtime state.
- Relational and Ingest route contracts identify the capability. No new API, persistence table, background collector or independent evidence writer. The existing Ingest path consumes the exact telemetry label; an end-to-end Story-specific ingestion/readback fixture is still needed.

## Verification

13 synthetic regression methods cover bound/unbound/missing availability, explicit details, malformed inputs, historical isolation, no viewing/reaction receipt, optional packet integration and exact contextual classification. Both updated route contracts were parsed as JSON before commit. Executable tests have not been run in this connector-only turn. Exact source-version and native behavioral parity remain pending.

No GitHub Actions invoked. Transactions 323 (availability versus viewed), 324 (viewer telemetry), 325 (reaction telemetry), and subsequent capabilities remain open. The safety boundary in the new availability decoder is not a claim of full implementation of those capabilities.

Disposition: IMPLEMENTED_STRUCTURED_AVAILABILITY_DECODER / SOURCE_VERSION_AND_EXECUTABLE_PARITY_PENDING.
