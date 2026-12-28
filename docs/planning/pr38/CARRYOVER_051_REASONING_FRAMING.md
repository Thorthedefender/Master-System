# PR37-051 carryover — reasoning request framing

Original acceptance: exact objective, constraints, evidence scope, output and budget; invalid budget/grant cannot enter cycle. Existing preflight describes legacy shared scope without asserting isolation or execution approval.

Defensive repair: reject encoded body representations before reading request input and reject nonfinite parsed numeric values (including overflow exponent) at wire parsing, before any reasoning preflight. Existing explicit grants, constraints, scope/budget, maximum bounds and legacy compatibility unchanged; no source expansion or execution path.

Validation: 9/9 selected pure tests (six exact inherited methods extracted without importing runtime, three new wire/normal-input checks). No direct cognitive engine invocation, socket, subprocess, DB, real data or actual grants; zero forbidden operations.

PARTIAL: original native engine effect-boundary fixture and actual runtime/owner acceptance remain held. No deployment, CI or publication.
