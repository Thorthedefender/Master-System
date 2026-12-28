# PR37-090 — defensive historical summary redaction

Status: PARTIAL. Existing redacted history summary could fail on malformed persisted containers and could accept a Boolean distinct-value count. Nine fixture errors (including subtests) reproduced; now malformed record and lifecycle containers degrade to redacted unavailable/omitted data, and invalid counts are denied. Six original checks and three additional methods pass (9/9). Synthetic marker excluded, trace empty, execution denied. No novel inference, retrieval, or external action capability. Pure test runner denies network, subprocess and SQLite.

Actual operational log/diagnostic coverage, native consumer and host acceptance remain pending. No closure claimed, no publication, CI or deployment.
