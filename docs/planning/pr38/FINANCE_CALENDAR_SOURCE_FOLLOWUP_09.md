# PR38-09 — Finance–Calendar preview source integrity

Disposition: PARTIAL; local read-only preview hardened, not candidate creation authorization.

Parent: `d10a815edebe1f9bd2045a5c11fba707288e71d0`. In an isolated synthetic SQLite fixture, four previously uncovered cases reproduced three failures and one exception: historical duplicate source (even differing due dates), blank source, blank calendar revision, and missing Calendar DB. The preview now holds these conditions without emitting financial source content, creating a database, or changing either store. Duplicate source review is restricted to active rows for the same selected person. Exact previous date/revision, missing/foreign scope and retired-obligation checks remain in force. No new grants, calendar candidates, invitations, events or payments.

Actual selected validation: `PYTHONPATH=tests:. python3 -B run_fixture.py test_pr38_finance_calendar_preview test_pr38_financial_forecast test_pr38_financial_obligation_sources test_pr38_financial_obligation_retirement test_pr38_forecast_source_integrity test_pr38_calendar_temporal_followup` — 44/44 passing (8 preview tests including 4 new; 36 neighboring regressions). Prior code failed 3 assertions and raised 1 SQLite error on those cases. Fixture runner rejects network/subprocess and any database outside disposable fixture root.

Rollback: revert this cohesive code/test/receipt delta; no migration or live state changed. Remaining: authorized native review and candidate projection, actual cancellation/supersession lifecycle, client and host acceptance. No CI or ref publication in this transaction.
