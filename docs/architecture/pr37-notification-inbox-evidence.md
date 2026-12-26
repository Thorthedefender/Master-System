# PR37 — Notification inbox loaded-result search and integrity evidence

## Baseline and user outcome

At `d728087828e3e69f326e028b0830e98df5844338` the web Notification Center displayed up to 200 device-authorized records without local search, severity/read-state filters, or a distinction between the loaded page and the complete inbox. A malformed successful response could become an apparently empty online inbox, a failed refresh retained previously loaded records, and older refreshes could overwrite newer ones.

The existing connector response contract returns `ok`, `items` and `count`; the latter is the count of the returned rows rather than a total. The existing session response carries the authenticated device identity. The server continues to determine authorization and acknowledge records. The browser now:

- Provides case-insensitive search over the loaded title, body, event type and reference, plus intersecting severity and read-state filters and a clear-filters control.
- Identifies the 200-record limit, separately reports the number of matches and loaded unread/urgent totals, and distinguishes no match, a genuinely empty loaded inbox and unavailable results.
- Withholds old displayed records and counts during refresh and on failure, rejects incomplete or inconsistent envelopes and duplicate/invalid identifiers or read state, and discards obsolete refresh completions.
- Disables the existing bulk acknowledgment while a filter is active; no new acknowledgment capability or endpoint is introduced. Existing manual acknowledgment controls are withheld while loading/invalid or another manual acknowledgment is pending.

Search is local to the already authorized loaded records, not a query over all records. There is no change to service permissions, persistence, endpoint routing, delivery, or background notification production.

## Evidence

`node --check apps/master-system/web/assets/notifications.js`

`node tests/test_pr37_notification_inbox.js`

Fourteen isolated synthetic DOM/response fixtures were run on the original script (0/14 pass; new controls absent and existing incomplete/racing reads reproduced), then the changed script (14/14 pass), including combined filters, local-only search, true-empty versus unavailable, read-state validation, 200-row cap and obsolete success/failure handling. The fixture rejects actual POST calls and performs no real network requests, browser launch, account access or acknowledgments. Static HTML parsing confirmed unique control IDs. Actual browser and current broad integration remain unverified.

This is an independently scoped user-facing feature/repair, not a completed numbered PR37 transaction or a release acceptance claim. The existing PR37 transaction ledger is unchanged.
