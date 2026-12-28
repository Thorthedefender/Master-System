# PR38-05 — Calendar candidate review workflow

**PARTIAL**. Prior correction/reminder work remains integration-gated (parent 7e3e8a54b327f775b026c5dba07174dbc880a951), so this is the next independent UI repair. The selected review previously defaulted to the first eligible Calendar when more than one was available, and repeated clicks could submit duplicate requests. Four normal synthetic frontend cases failed on the exact pre-repair script.

The actual Calendar frontend now requires an explicit, labeled calendar choice for approval, only offers currently eligible calendars, and holds absent or stale selections. Rejection/outdated decisions remain explicit without a target. An in-flight review prevents duplicate sends. The response must identify the exact reviewed candidate and action before showing a confirmed result; uncertain response clears stale actionable state until refresh. A late result cannot overwrite the newly selected scope. The existing capability/authority policy is unchanged; these UI improvements do not grant authorization or initiate external calendar actions.

- 7/7 new synthetic interaction checks passed using the actual frontend script with an in-memory DOM and fake fetch, no external endpoint. 24/24 prior scope/capability JavaScript tests passed unchanged (31/31 total). Node syntax check passed. Browser rendering and actual authenticated repaired API acceptance are **not** proven by these fixture observations.
- No production data, external invitations/messages, CI dispatch, deployment, or new route added.
- Remaining PR38-05: timeline pagination/filter and accessible form states, actual end-to-end local/owner visual acceptance. PR38-04 still partial for broader authorized integration. 1/431 local engineering baseline closures, no formal closure.
