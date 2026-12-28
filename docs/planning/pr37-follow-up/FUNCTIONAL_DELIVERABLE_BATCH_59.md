# PR37-436 — Minimized enrollment presentation for inactive records

Frozen deliverable: only necessary authorized identity attributes returned. Exact reviewed parent `f3e69ce2aa5585eb37bb031889945f215db7f147` displayed stale labels attached to non-active enrollment rows or fell back to their stable identifier, and reflected unchecked kind/state/revision metadata into visible text. Five of seven synthetic read-only rendering tests failed on the exact parent; two positive controls passed. The existing native enrollment view now displays a generic redacted label for inactive/unrecognized state, never echoes malformed presentation fields, and retains valid active labels and necessary authorized opaque identifiers. Invalid identity/kind/revision metadata cannot present actionable review controls. Browser rendering uses the original textContent and valid active controls; no API, permissions, review operation or backend authority is changed.

Seven of seven new synthetic DOM and GET-only mock-fetch tests passed, including server-valid Unicode labels, invalid trailing-newline identifiers, and valid active fallback. Both JS syntax checks passed. Actual browser, network, credential, enrollment or review operation not exercised. Source `19999a40dacd2dd881568e5a01ae7499f5d653f5`; fixture `eec5f08336631fd143e3c27846a685266308a967`.

**PR37-436 remains partial:** this is presentation defense in depth, not proof of upstream purpose-bound authorization or confirmed identity scope. Actual authenticated source projection, native browser/host and owner acceptance remain pending. All 500 original IDs and 85 local closures retained.

143/143 evidence index and 6/6 disposition checks passed, plus 7 synthetic UI methods = 156/156 selected checks. No forbidden effects or skips.
