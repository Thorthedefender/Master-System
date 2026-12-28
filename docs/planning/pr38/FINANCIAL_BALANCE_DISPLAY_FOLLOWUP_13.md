# PR38-13 — Financial balance and count presentation

Disposition: PARTIAL. Parent `f1963f9117583602bbff08dd1ce4e02f4e8ef747`.

Four synthetic UI failures reproduced: held balance was labeled absent, contradictory held status plus balance still displayed amount/source, invalid/foreign currency amounts were counted as displayed balances, and missing counts defaulted to known zeros. Presentation now uses static review-state explanations, withholds contradictory or malformed amounts/sources, counts only displayable same-currency safe integer balances, and preserves unavailable counts separately from genuine zero. Valid legacy observations remain readable and unknown statuses are not echoed. No change to API authority, payment or transaction submission.

Actual validation: `node --test tests/test_pr37_financial_minor_display.js` — 11/11 passed (5 prior tests, 6 new). Synthetic VM DOM only, no external calls. Revert cohesive delta for rollback. Native route, broader paging and owner visual/host acceptance remain pending.
