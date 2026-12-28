# PR37-093 — non-authorizing intent boundary

Status: LOCAL ENGINEERING CLOSED for the existing deterministic review boundary. Five reproduced failing cases (including subcases): empty or malformed request fields accepted or threw unrelated exceptions, non-dictionary action receipt escaped typed denial. Require nonempty goal, dictionary observations, list constraints and dictionary action receipt. Seven original tests plus three new methods pass (10/10). Quoted approval remains held; no change to heuristics, native approval, execution or permission. Synthetic fixture only, no network/subprocess/SQLite.

Native and actual host/owner acceptance remain separate. No publication, CI or deployment.
