# PR38-08 — recorded obligation due-date preview

Implemented a bounded local read-only projection for an explicitly selected person, currency, and date-only window. Known incoming and outgoing amounts are summed exactly, with minor-unit totals returned as decimal strings; unknown dates, invalid or missing amounts, and unknown directions are listed separately. Paused and ended items are excluded. No recurring occurrences are inferred, and no balances, conversions, transfers, payment actions or advice are generated. Over-limit input is held rather than silently truncated.

Validation: 136/136 selected synthetic local tests, including six new forecast checks and the 130 prior store checks; all prior assertions preserved. SQLite access constrained to temporary fixture roots, with network, subprocess and writes outside fixtures denied. No real data or runtime/host deployment.

Status: PARTIAL. Remaining: reviewed obligation revision/cancellation lifecycle, rule-based classification, explicit budget/goal workflow, recurring proposal handling, native API/UI and owner acceptance. No publication or CI authorized for this candidate.
