# PR37-048 carryover — system invariant fault suite

**Local engineering closure.** Original scenario: stale, missing and conflicting dependency evidence produces conservative outcomes. Existing degraded policy accepted nonempty observation time string instead of requiring the actual native inventory's aware timestamp shape. Unclassified methods were not held by this helper.

Defensive repair: require a bounded source revision and valid aware observation timestamp before positive native dependency evidence; unknown or malformed mutation method is held rather than assumed readable. GET behavior and recognized peer checks preserved; no new write permission, state mutation, dispatch or network action.

Validation: 8/8 local checks: five existing composite system fault cases, two new malformed metadata/method denial tests, and one prior isolated peer-policy method. Existing positive synthetic fixture values were updated from placeholder "fixture" to an aware ISO timestamp matching the actual native inventory format; original assertions unchanged. Zero forbidden sockets, subprocess or SQLite operations. Stale and denied grants still produce no fixture effect; previous failed writer revision held; absent required peers shown.

Actual deployed peer health evidence and host/owner acceptance pending. No publication/CI/deployment.
