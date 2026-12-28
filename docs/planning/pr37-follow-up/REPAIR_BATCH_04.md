# Repair batch 04 — audit timeline ordering and timestamp clarity

Baseline PR51 `bb72844360e514ed8d3f906f7bbdb6cba9703544`, exact audit source blob `589645cbf628c12832c1f4485f0bb51ec0ba54fa`, existing fixture `b5a8053cbdbbed83e745478c01143a1aaa09d9b4`. The existing server source `496cf48dabbf7234a88f02d12462665d04e05434` defines its timestamp helper using UTC-aware ISO formatting (line 56). This review was source-only, without executing the server.

## Finding and repair

The read-only audit view sorted date strings as text, not instants. Mixed offsets can put older records ahead of newer ones, invalid date text can displace dated records from the 100-row display, and missing time is displayed as blank. A present but malformed created timestamp can mask an available updated timestamp. The display now compares calendar-valid, explicitly zoned ISO timestamps, preserves up to six fractional digits, and keeps input-relative order when instants tie. A usable creation time is preferred; an updated timestamp is explicitly labeled as such if creation time is unavailable. Ambiguous, invalid or missing times are marked unavailable after dated records. The total number without a comparable timestamp is labeled for the returned activity before the display bound; it is not a live count or a proof of record authenticity. No timestamp, database row, authorization, endpoint or underlying activity has been modified. No new source is queried.

## Witness

- Original exact Git blobs independently checked. Extended isolated Node tests on original source: 8/15 pass, seven reproduced presentation failures. The repaired source passes **15/15**, including all eight previous regression cases, and JavaScript syntax check passes.
- New cases: differing time offsets; impossible calendar dates, unzoned and missing values; explicitly labeled updated fallback; dated-record priority at the display limit; microsecond comparison; tied instants and ambiguous epoch; invalid offset/hour and valid epoch-zero ISO instant.
- New source blob `45d7d8de783081af44e7f50b0bd8d84a0784f65b`; new test blob `c254ba90c6bf909f2d43ab343e34c1336f88dbbb`. Test harness uses synthetic promises and stub DOM; no actual HTTP, browser, app bootstrap or live data.

Related to PR37-449 operator accountability view, but only chronological display has been repaired. Active grants, pending approvals, denials, stop state, receipt linkage, backend access separation and actual cross-surface acceptance are not established by this work. The numbered ledger and all formal gates remain unchanged. CI remains paused by owner direction, no production/release/deployment changes.
