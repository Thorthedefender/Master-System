# PR37-060 carryover — bounded mandatory context budget

**Local engineering closure for the existing canonical JSON-byte budget.** Original acceptance: mandatory goal/constraints/observations must remain intact under optional-context pressure; complete records only, bounded memory/world/association lanes. This is not token accounting or an execution resource limit.

Repair: reject non-integer/excessive limits and malformed/capped optional selection before consuming lane order; expose a read-only fixed maximum budget; compare mandatory fields against frozen canonical bytes and selected row counts; detach nested omission/report counters so consumers cannot mutate later receipts. No larger context budget or expanded source access.

Validation: 8/8 selected local tests (five unchanged exact original pressure/whole-record/mandatory overflow/native attention deep-observation and constraint persistence checks, three new limit/lane/report tests). Actual isolated attention store only, zero forbidden network/subprocess/database effects outside fixture. No real user data or live engine/host. Formal owner acceptance pending.

No CI, publication or deployment.
