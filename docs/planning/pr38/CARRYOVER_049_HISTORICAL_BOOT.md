# PR37-049 carryover — pinned historical fixture candidate bootstrap

Original acceptance: candidate and historical runtime start against isolated persisted fixture. Existing pinned PR36 historical DDL fixture separately proves 13 tables, 26 rows, additive migration and checkpoint reopen. The full existing historical executable restart test uses subprocess and app startup, which remains held under the broader runtime boundary.

Added actual current shared bootstrap/lease/readiness/lifecycle witness with fake server, on a disposable copy of exact pinned PR36 DDL. First attempted generic all-column seed correctly held readiness because the synthetic integrity-lane values were invalid; preserved this as explicit held case. A separate seed supplies valid historical-shaped synthetic capability/health evidence before freezing source baseline. Current candidate boots/restarts that copy, preserving all original rows and source bytes. Incompatible historical notes shape denies migration and preserves row, malformed legacy evidence holds mutation readiness with no rewrite.

Validation: 8/8 local checks (five unchanged historical fixture checks plus three new shared candidate boot tests), zero forbidden sockets/subprocess or DB outside fixture root. No old server execution, actual runtime listener, real data, production or actual rollback writes. Prior PR36 DDL pin and source lineage verified by fixture code.

PARTIAL: actual historical executable restart and real integrated/app/host acceptance remain held; no CI, branch movement, deployment.
