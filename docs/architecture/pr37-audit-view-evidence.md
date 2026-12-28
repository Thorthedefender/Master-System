# PR37 — read-only audit record presentation

The existing Audit page could mark a missing response list as zero, retain
old counters and records after a failed refresh, or let an obsolete response
overwrite a newer view. Missing issue status was treated as not open.
These are display defects, not evidence of changed or lost durable records.

The read-only page now marks loading and incomplete snapshots unavailable,
validates returned list and row structure, and requires nonempty issue
statuses before showing the returned count explicitly reported open. It
ignores obsolete refresh completions. The successful RECORDS label
describes the returned lists and at most 100 displayed recent records;
it does not assert live total counts, independently verified effects,
or release acceptance. Request paths, operations, permissions, and
durable data are unchanged.

Seven isolated synthetic tests against the previous view reproduced six
defects, with the known-empty case passing. After correction and an
additional bounded-list/label test, eight isolated tests passed. The tests
omit the actual request helper and bootstrap and use only synthetic
promises and stubbed view nodes. JavaScript syntax passed. Actual browser
and native integration remain unverified; no transaction status was promoted.
