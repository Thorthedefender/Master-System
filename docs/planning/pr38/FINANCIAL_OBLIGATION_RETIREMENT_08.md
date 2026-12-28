# PR38-08 — reviewed local obligation retirement

Added explicit selected-person, obligation, preceding revision and review-reference requirements for retiring a recorded obligation. Exact retry returns existing result with the matching audit receipt; conflicting review or stale revision is rejected. Status and audit event commit atomically; financial and source facts remain unchanged. Ended item is excluded from recorded due-date totals. This is a database record retirement only, not a cancellation of an external subscription or payment.

Validation: 145/145 selected synthetic local checks, four new tests on retained facts, scope/revision/review conflicts, audit interruption and forecast exclusion. Fixture-only SQLite, no sockets, subprocess or writes outside fixture scope. No real data.

PARTIAL: obligation edit/supersession, reviewed classification, recurring proposal lifecycle, native/UI integration and owner acceptance pending. No publication, CI dispatch, deployment or merge.
