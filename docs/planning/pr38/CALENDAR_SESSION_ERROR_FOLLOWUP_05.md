# PR38-05 — Calendar session expiry and error follow-up

Disposition: PARTIAL. Parent `69ba29d83d8159ce5b199704e27558650ae89209`.

Three prior fixture failures reproduced: expired session was generic ERROR, forbidden scope retained prior identity choices, and arbitrary transport exception text appeared in user feedback. Calendar UI now distinguishes 401 SESSION REQUIRED and 403 ACCESS HELD, clears old identity options on unsuccessful refresh, holds previous calendar records and shows static recovery instructions without echoing server detail or exception text. A fresh valid read restores current labels. Candidate review failure still withholds unconfirmed state and requires refresh. No route, authority, external action or session policy change.

Actual validation: `node --test tests/test_pr37_calendar_scope_refresh.js tests/pr38_calendar_review_ui.test.cjs tests/pr38_calendar_timeline_page.test.cjs tests/pr51_calendar_capability_inventory.test.cjs` — 39/39 passing, including five newly added fixture cases and prior refresh race, explicit review, timeline and capability checks. VM synthetic fetch/DOM only, no live browser or external calls. Rollback by reverting this cohesive change. Actual native route/client/host and owner visual/accessibility acceptance remain pending.
