# PR37 transaction ledger report

The status report is a read-only documentation utility. Use it from the checkout to generate a fresh transaction/commit report without copying old counts from the pull request description.

```sh
python3 scripts/pr37_ledger_report.py
python3 scripts/pr37_ledger_report.py --format json
python3 scripts/pr37_ledger_report.py --baseline-plans-dir /path/to/older/plans
python3 -B tests/test_pr37_ledger_report.py
```

The optional `--plans-dir` parameter selects a separate copy of the planning documents. The default is `docs/planning/pr37`.

The report checks that the canonical [master ledger](README.md) contains exactly 500 distinct sequential IDs and that all ten detailed workstream tables contain the corresponding 50 rows with identical titles and statuses. It rejects missing, duplicate, malformed or inconsistent rows and unknown statuses. Text output summarizes the counts and first open transaction; JSON output includes counts by workstream and partial-pending transaction IDs. A clean report proves documentation consistency, not runtime behavior, test acceptance, execution authority, or deployment readiness. The utility does not modify the ledger or any runtime data.

## Local evidence

At the documentation baseline `bf0779aebebfe5272f1bd86dd043c43dd2b6bf25`, all eleven source Markdown blobs were matched against their Git object IDs. The utility confirmed 500 rows and ten workstreams, with 120 implemented pending validation, 64 partial pending validation, 316 open, no verified entries, and first open transaction 185. Fourteen isolated unit tests passed, including read-only checking and malformed/inconsistent document cases. This does not extend the earlier runtime regression evidence or promote any transaction status.


## Snapshot comparison

Supply an older independently selected complete planning snapshot with
`--baseline-plans-dir`; both snapshots are validated before comparison.
The report identifies exact transaction numbers whose titles or statuses
changed and provides positive and negative status count deltas. A title-only
change is kept separate from
a status change. The default comparison does not detect edits to acceptance criteria,
heavy packages or historical prose, infer the source commit, or establish
functional acceptance. Use the optional scope audit below for the first two. A caller should record the separately
verified Git commit for each snapshot.

Five added isolated tests cover unchanged snapshots, status deltas,
title-only changes, rejection of inconsistent older snapshots, and JSON
comparison output. The full reporting utility suite passed 19/19.

## Acceptance and heavy-package scope audit

```sh
python3 scripts/pr37_ledger_report.py --audit-scope
python3 scripts/pr37_ledger_report.py --audit-scope --baseline-plans-dir /path/to/older/plans --format json
```

`--audit-scope` also checks every detailed acceptance criterion and all three heavy-package fields (repair investigation, upgrade deliverable, adverse scenario) for each of the 500 IDs. Missing, inconsistent, duplicate or out-of-order heavy rows and empty fields are rejected. Comparison reports field names and affected transaction IDs separately from title/status changes; the report does not reproduce objective text or claim functional acceptance. Narrative prose and the quality of the criteria are not evaluated.

Six new isolated tests passed, 25/25 total. Verified all eleven existing planning file blobs against the exact PR37 head `9496bcbc0bdd14be6a5240e0d96ff84b08e28daf`; all 500 documented criteria and 1,500 heavy-package fields exist, for 2,000 nonempty scope fields. The previously saved documentation snapshot matches those exact blobs, and both comparison counts are zero. This audit neither implements nor accepts a transaction.

## Exact planning-snapshot fingerprints

Every successful report now identifies the exact bytes parsed in the eleven
validated documents. The JSON `snapshot.files` map contains the SHA-256 of
each raw file, and `snapshot.manifest_sha256` hashes the canonical ASCII JSON
map (sorted file names, no whitespace, no final newline). Text output prints
the manifest digest. This fingerprint does not infer the repository, branch,
commit, or acceptance state; record the independently verified commit separately.

When comparing snapshots, `snapshot_comparison.changed_files` identifies
renamed, added, removed, or byte-changed source documents, even if title,
status, or scope fields are unchanged. The comparison is separate from
transaction-level changes. Unrelated files outside the eleven validated
documents are not included. Line-ending changes are intentionally visible.

Five added isolated tests cover exact byte hashing, path-independent identity,
historical prose changes, renames, and line endings (30/30 total). At
`5bf7c3439da80ea057aaa117c13b07d0b6e9edb9`, the eleven verified Git
blob IDs produce the planning snapshot SHA-256
`b433692e099b95a1e8c332492f6420cdef3decc191c8cdc585d7297fabc9b7e8`.
All 500 rows and 2,000 scope fields were read successfully; the documented
counts remain 120 implemented pending, 64 partial pending and 316 open.
