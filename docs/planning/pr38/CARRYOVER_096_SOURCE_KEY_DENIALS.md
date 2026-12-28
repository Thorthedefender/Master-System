# PR37-096 — invalid source reference denial

Status: PARTIAL. Eight malformed test subcases reproduced; all now denied before any lookup. Require exact lowercase digest shape and validate the entire existing collection before reading. Five selected checks pass, including genuine in-memory SQLite absent-key and orphan-tombstone hold. No new grants, withdrawal operations, source access, migration, or reauthorization. Original broader native withdrawal and cache integration not executed; actual service/host and owner acceptance remain pending. No publication, CI or deployment.
