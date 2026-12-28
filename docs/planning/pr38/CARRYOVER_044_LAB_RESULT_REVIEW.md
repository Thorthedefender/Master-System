# PR37-044 carryover — non-applying synthetic result review

**Local engineering closure of the Master-side existing result review preview.** Original acceptance: treat Lab results as evidence and never automatically apply code or configuration. Existing contract explicitly rejects code/configuration and false provenance fields, binds exact synthetic request/result digests and reviewed budgets, and never asserts producer/dispatch/execution proof or authority.

Restrictive repair: deny ambiguous or encoded representation at the result-review adapter before accepting the body. Preserve ordinary valid content-integrity review as an explicitly non-authorizing synthetic claim. No new Lab producer, dispatch, code or config application, persistence, promotion or execution path.

Validation: 16/16 combined local fixtures (8 prior request preview checks, unchanged 6 original result-review tests and two new result framing/authority-boundary tests). Zero forbidden socket/subprocess/DB operations. No real data or actual grant, live producer, execution or production activity.

Formal owner/deployed acceptance remains pending; future producer or transport requires separate evidence. No branch publication or CI.
