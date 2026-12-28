# PR37-003 carryover — shared entrypoint cleanup

Original acceptance: supported entrypoints expose equivalent health and decision contracts. Prior PR51 local validation excluded real HTTP handler parity. The shared bootstrap had a reproducible local cleanup gap: an injected readiness-stop failure skipped worker signalling/joining, and a drain-receipt failure skipped bounded worker join. Two synthetic failures reproduced using the actual shared function with fake server/readiness/lifecycle objects, no listeners.

Repair: signal the existing local worker before readiness cleanup; always attempt bounded worker join despite drain receipt failures. Mark a cleanup fault as interrupted where drain evidence can be recorded; never claim successful finish if the drain itself failed. No new monitoring, network or dispatch capability.

Validation: 5/5 local checks (three unchanged exact entrypoint contract/bind/monitor tests and two new failure cases), zero forbidden socket, subprocess, SQLite or outside-fixture effects. Source dependency files pinned to preceding candidate, no real server bootstrap.

PARTIAL: actual equivalent HTTP handler profiles and native decision route evidence remain held under existing broader-runtime boundary. No deployment, CI, merge or branch publication.
