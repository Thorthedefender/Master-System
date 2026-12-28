# PR37-002 carryover — canonical runtime context

Original minimum acceptance: version project, principal, run, policy and component; deny incomplete context. Heavy package: immutable context, boundary validation, nested tamper rejection before effects. Prior PR51 evidence explicitly excluded native coordinator persistence.

Implemented strict complete-record metadata validation that never installs a receipt as execution authority. Exact fixed flags and schema fields required, no defaults for missing receipt fields; stricter type validation of context scope. Synchronous binding rejects deferred coroutine/generator declarations that would otherwise outlive the binding lifetime. Existing context authority denial and legacy scope remain unchanged; no new dispatch or action path.

Validation: 10/10 isolated pure local checks (four exact inherited methods plus six new checks), no sockets, subprocess, SQLite or native runtime bootstrap attempted. Exact preceding source and original tests pinned. Missing/inconsistent fields held, nested fixture effects prevented, concurrent context IDs isolated and exception cleanup verified. No actual data, external execution or real authentication.

PARTIAL: the previously held native coordinator persisted cycle/feedback witness still not executed; no broad runtime bootstrap or bypass. Actual scope of legacy store isolation, deployed runtime and owner acceptance remain pending.
