# PR37 — dashboard data readiness presentation

The existing readiness panel previously treated absent counts as zero,
a missing or false fresh-install heuristic as proof of populated stores,
and missing diagnostics as no warnings. It could also overwrite the
independent Human Identity topology status using a missing or zero count,
or leave old counts and success styling after failure.

The read-only panel now reports unknown values separately from measured
zero, labels the reported heuristic without inferring system health, and
distinguishes unknown warnings from an explicitly empty returned list.
It does not change topology state; that remains with the authoritative
topology renderer. A failed snapshot clears its own counters. No request,
data mutation, permission, migration or health-check contract changed.

Seven isolated presentation tests reproduced six earlier discrepancies
(one existing text-escaping case passed) and all seven passed after the
repair. Tests omit automatic initialization and use only synthetic local
responses and stubbed view nodes; JavaScript syntax also passed. The
changes do not establish physical host, browser or native integration
acceptance or promote a transaction.
