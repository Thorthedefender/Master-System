# PR37-015 carryover — exact native causal SQL ordering witness

Existing prior repair covers clock parsing, skew and DST; full native cycle/history witness remained held. Rather than duplicate clock arithmetic checks, verified the native source blob `e9f5c0cbafc133bc4a4e9effaec2f8f4e1ebf276` and added a source-text test of the exact two table declarations, native cycle/feedback sequence insertion literals, and recent-history query against disposable SQLite fixtures.

Two tests passed: equal and backward wall timestamps retain sequence order; feedback sequence follows its explicit parent; reopen returns sequenced native rows in order; unsequenced legacy rows remain distinct; interrupted fixture insertion rolls back both row and sequence. No native cycle or application imports, no real data, sockets, subprocess, live peers or broad bootstrap. No new execution/ordering capability; a targeted witness for existing native SQL.

PARTIAL: real native cycle/feedback persistence, trace sequence and cross-service/host behavior still pending. No false native end-to-end claim or CI.
