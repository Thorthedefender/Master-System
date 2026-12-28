# PR38-14 — synthetic store copy/reopen/rollback witness

**Local engineering closure only.** Source baseline: `23ca06823b017f550e56119a2685471aed928073` (accepted upstream tree, 34 baseline pins independently verified). Tested candidate source head: `044a792486f7767ebb34c5236231a7109012ab87`. This candidate adds only the witness and legacy-shape test. Source historical fixture was created by the exact baseline modules, never actual user stores. All subsequent opens and database writes are confined to disposable copies.

Generated three independent fixture stores with common explicit synthetic person scope and ten nonempty tables. Verified integrity and FK checks, original table row hashes (Calendar 11 tables, Financial 11, Identity 69), same rows on reopening, exact Calendar/Financial source replay and retained identity lineage, explicitly interrupted local write transaction with no persisted changes, separate copy from baseline for recovery, and unchanged source bytes. Because baseline/candidate schema is already additive-compatible, separate pre-authority_mode legacy People shape fixture exercised the existing additive migration while preserving source bytes and legacy values.

One exact observed source hash receipt (new synthetic fixtures produce new hashes):
- Calendar: `68aae6af9c3623d26d345a87cbc2ff0c51c168b9e45c616838910797a669cf60`.
- Financial: `249006f33f47492081c15b6be2a3f4acf0c1bef3cc47224733430731ca57e6b4`.
- Identity: `6f1daa425fe07e10a6e66a049a31d923dc2b157d7fca1a8f2f69dcf9ed650e6f`.

Reproducible two-phase witness: from the candidate checkout, use a new `mktemp -d -t msc-pr38-continuity-XXXXXXXX` fixture directory. Run the exact baseline's pin scanner first, then use `PYTHONPATH` pointing to the baseline checkout for `python -B tests/test_pr38_store_continuity.py seed FIXTURE`, and candidate checkout for `python -B tests/test_pr38_store_continuity.py verify FIXTURE`. The witness denies non-temporary/nonempty seed paths and non-fixture database writes. This is not a live migration or recovery tool.

187/187 selected local tests passed, including one new additive fixture test and prior bounded store performance checks. Separate three-store continuity witness passed, 91 original tables preserved. No real person/financial data, network, subprocess, live DB, actual host migration, CI or publication. Formal owner acceptance remains pending.
