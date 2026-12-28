# PR37-052 carryover — durable stage completion binding

Original scope: durable context/inference/verification/disposition and no partial result as final. Current persisted stage reader treated a fully named sequence as candidate complete even if its cycle ID was missing; disposition could be recorded without an exact core/executive identity sequence.

Repair: check complete binding at disposition and when reading full sequences. Core stages must all carry one explicit cycle ID; executive context remains intentionally unbound before core assigns the same cycle. Historical unbound or malformed completed sequences report invalid/incomplete. No automatic resume, factual certification, promotion or execution authority is granted.

Validation: 5/5 actual SQLite stage-journal fixture checks: missing initial binding held, valid core/executive sequence, historical malformed full sequence held, failure persists without resumption, interrupted disposition write rolled back. Temporary DB only, zero forbidden sockets/subprocesses/write outside fixture. Full native engine inference/verifier fault tests remain explicitly held.

PARTIAL: real native cycle/feedback integration and owner acceptance pending. No CI, publication or deployment.
