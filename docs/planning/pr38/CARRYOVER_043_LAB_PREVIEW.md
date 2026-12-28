# PR37-043 carryover — synthetic preview request contract

**Local engineering closure of the existing non-executing preview contract only.** Original acceptance: exact scope, data permissions, budget and expected result; Master-side Lab discovery and request governance, not Lab internal execution. Existing preview limits to approved enumerated synthetic scenarios and bounded integers; explicitly reports no execution, transport, persistence, production writes or authority.

Defensive repair: reject ambiguous or encoded body representation before reading authenticated preview payload. Keep exact existing scope/revision, fixed synthetic data, result review requirement, budget, and authorization checks. No new scenarios, transport, arbitrary input, approval or execution capability.

Validation: 8/8 local checks (six unchanged prior request/contract tests and two new in-memory framing fixtures); default denial, unsupported scope/inputs/revision/budget and normal nonexecuting preview preserved. Zero forbidden sockets, subprocess or DB operations. No actual grants, Lab runtime, real data or execution.

Actual owner/host integration and any future transport require separate review. No deployment, CI or branch publication.
