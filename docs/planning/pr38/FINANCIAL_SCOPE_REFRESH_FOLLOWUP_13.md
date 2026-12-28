# PR38-13 — Financial scoped refresh and response integrity

Disposition: PARTIAL. Parent `1e149546a2c9ad4af88fbd75db5d4b30c07a03f8`.

Three adverse UI fixture methods reproduced failures: wrong scope envelope was live, inconsistent summary was live, and expired session was generic ERROR with stale identity choices. Financial state is now checked for exact selected scope, bounded lists and distinct IDs, returned/total count consistency, mismatched nested balance source and transaction/account person mismatch before rendering. Identity failures stop the subsequent read. 401/403 and transport errors clear visible previous identity/account choices and show static recovery instructions without raw details. Previously valid selected/all-person empty and late-response behavior remain supported. This is a presentation guard, not a grant or substitute for service authorization. No new writes, authority or network access.

Actual validation: `node --test tests/pr38_finance_scope_refresh.test.cjs tests/test_pr37_financial_minor_display.js` — 19/19 passing (8 new methods including multiple synthetic bad response subcases; 11 prior display checks). VM fetch/DOM fixtures only; actual scoped native route, paged snapshot and host acceptance remain pending. Revert this cohesive delta for rollback.
