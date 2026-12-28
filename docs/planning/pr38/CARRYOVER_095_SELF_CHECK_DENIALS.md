# PR37-095 — independent review self-check integrity

Status: LOCAL ENGINEERING CLOSED for existing structural verifier. Four failing malformed subcases reproduced: false/string/out-of-range world error coerced to zero, and malformed gaps accepted. Reject malformed values without changing score calculation, existing absent-value compatibility, or raising authority. Six original tests plus three added methods pass (9/9). High-score/forged disposition and unsafe plan still denied. No execution or new inference; pure synthetic runner only. Actual native/host/owner acceptance remains pending.

No publication, CI or deployment.
