# PR37-189 — Read-only technical run summary count reconciliation

Frozen deliverable: separate outcome classes and exactly reconcile the summary to recorded receipts. Exact reviewed parent `e44007cd385e45a455aacb7e55c6301895499570` compared only the summed global and stage counts against the total, allowing wrong per-state categories, missing/duplicate checkpoint rows, and cancelling malformed counts to appear reconciled. It did not visibly distinguish a reported integrity hold in the summary. Five synthetic rendering tests failed on that parent; two positive controls passed.

The actual technical run inventory view now checks bounded nonnegative integral values, unique checkpoint identities, complete row count, known stage/step categories, and exact global and per-stage outcome counts against the returned checkpoint rows. Disagreement shows counts unknown and renders no summary rows. Valid mixed outcome and true empty inventories retain their separate display; reported integrity holds are explicit and host acceptance remains unestablished. No native coordinator, scheduling, worker, grant, transport or actual run behavior changed.

7/7 synthetic DOM tests with GET-only mocked inventory/alert responses passed; both JS syntax checks passed. Source `f1b9264fd0a1e82232c3770e5a4b99894c382f7f`; fixture `6b6e14d1c6e325c1f348c4111779b900be981932`. No actual endpoint, browser, user records or process execution tested.

**PR37-189 remains partial:** returned rows are not independently authenticated durable receipt evidence; native outcome-state completeness, bounded service query, freshness and actual host acceptance remain pending. Counts consistent in a presentation fixture do not prove an actual run, effect or health. All original 500 IDs and 85 local closures retained. 

144/144 evidence index and 6/6 disposition checks passed; 157/157 combined selected checks, zero forbidden effects or skips.
