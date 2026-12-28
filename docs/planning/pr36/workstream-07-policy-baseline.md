# PR36 301–330 — Scoped technical semantic conversion policy and baseline

Status: implementation submitted; no fresh production or executable baseline.

The extension uses an independent `MSC_TECHNICAL_SEMANTIC_GRANTS` grant registry. Grants bind project, principal, source ID and revision, exact SHA-256, source class, parser format, permission reference, exclusive retention date, and registered non-person technical subject IDs. Operator provisioned grants attest permission, not proof of real-world consent. Missing or changed grants fail closed. No native Memory Fabric projection, external transfer, personal inference, general text generation, or automatic fact acceptance.

| Lane | Permitted input | Result |
|---|---|---|
| Technical manifest / measurement | Exact UTF-8 JSON Lines, CSV rows, or tab-delimited structured fact lines | Stage supported units for explicit review |
| Protected review | Explicitly designated protected class | Metadata-only hold; no content persisted |
| Unsupported, malformed, empty, oversized | No fallback parser or generated replacement | Stable disposition; no content persisted |

Only registered service/package/artifact subjects and five typed properties are supported: version, status, enabled, component count, port count. No free-text values, person fields or generated summaries. JSON is line-delimited; arbitrary JSON documents, multiline CSV, PDFs and prose are not supported. Normalization is a parsing view, not modification of source bytes. Versioned overlapping 16-line chunks with stride 14 preserve original byte offsets. Unit extraction runs once, not once per overlapping chunk. The exact source and byte-span digests are rechecked before approval and retrieval.

Resource caps: 64 KiB per source, 256 lines, 1024 bytes per line, cooperative 0.5-second monotonic budget, bounded grant size and pages. Parsing is synchronous; hard process isolation and measured peak memory/latency remain pending. A timed-out source is held, not silently retried or fabricated. Malformed source does not stage partial facts.

Accepted logical records are exact-content projections scoped by project and principal; source occurrences retain separate candidate IDs and review history. A same-subject/property different value is a possible conflict, not a truth judgment. No fuzzy merge. Explicit source supersession invalidates the previous version without promoting the new version automatically; the predecessor is retained subject to retention. Current authorization and conflict holds govern retrieval. Authorized deletion and explicit expiration remove derived candidate/review rows and stored raw bytes, preserving a source tombstone; SQLite page/WAL/backups are not physically erased. Distinct independently authorized supporting sources have independent retention gates.

## Yield baseline and funnel

| Measure | Fresh baseline | Fresh after |
|---|---|---|
| Granted source revisions and source dispositions | Not measured | Not measured |
| Supported extracted source units | Not measured | Not measured |
| Eligible source units | Not measured | Not measured |
| Explicitly accepted eligible units | Not measured | Not measured |
| Unique accepted and retrievable records | Not measured | Not measured |
| Unique yield and reviewed-unit conversion rate | Not measured | Not measured |
| Automatic acceptance yield | Not measured | Not measured |
| Abstention / integrity holds | Not measured | Not measured |

Unique yield = currently accepted unique scoped content records / currently eligible source units. Exact duplicates never inflate the unique numerator. Explicit review conversion = accepted eligible source units / eligible units. Automatic yield = automatic acceptances / eligible units (no automatic acceptance lane enabled). A zero eligible denominator is undefined. Inventory describes current grants, not all historical attempts or native fabric event totals. Retrieval counts describe the canonical accepted projection, not measured downstream access or native search traffic.

Synthetic verification (not executed):
`python -m unittest discover -s tests -p 'test_pr36_technical_semantic_memory.py'`

Before acceptance, execute regression fixtures, obtain fresh authorized baseline and after counts, test parser budgets under stress, verify source version invalidation and removal against authorized historical database copies, and confirm native projection/index boundaries. Native integration, independent parser process isolation, unattended retention sweep, full near-duplicate similarity, and actual host metrics remain open. No live corpus conversion, manual Actions, merge or deployment.
