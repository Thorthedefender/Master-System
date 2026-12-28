# Batch 31 — Database integrity inside actual backup review

PR37-372: the existing backup-review command now accepts `--sqlite-integrity` on verify, after exact archive and manifest byte verification. Each declared Master-owned database copy receives a full SQLite integrity check and foreign-key check in memory. A corrupt, unreadable, non-SQLite, orphaned or budget-exhausted copy holds the review (exit 2) even if all hashes match; schema review is not reached if requested integrity fails. Output names only declared stores and fixed results, never raw error text or row identifiers. No writes, extraction, restoration, live database or service operations.

Use the Batch 30 verify command with `--sqlite-integrity` (may be combined with `--migration-target`). All selected stores are checked within a shared SQLite VM progress budget. Manifest-only checks remain available and do not claim SQLite integrity.

18/18 command fixture tests: seven new, eleven prior rerun; no forbidden socket/process events. Separate actual module command runs against two disposable archives: good copy exit 0, matching-hash orphaned copy exit 2; both archives and manifests unchanged. Tests cover truncated copies, invalid bytes, all six integrated-profile stores, schema gate, prepare denial and exhausted budget. Functional manual review is complete; PR37-372 remains OPEN for native live write-preflight admission, contention and host acceptance. This is not a general restore or migration authorization.

CLI blob 3074a82380c99fa54ef0b0bc59e5f17b7c059b43; test blob 673aebaeb4f61a9399f4bfa1fe23a60e32969e74; parent 4f82c1ddf04b4c7cf52473a466d61d1d8e19cc2f.
