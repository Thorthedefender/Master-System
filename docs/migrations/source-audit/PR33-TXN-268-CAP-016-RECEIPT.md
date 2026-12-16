# PR33 Transaction 268 — LT-AUDIT-MIG-016 / CAP-016 Bias-challenge

**Disposition:** NATIVE_EVENT_ANCHORED_READ_ONLY_ADVERSARIAL_REVIEW / CLAIM_SEMANTICS_NOT_INDEPENDENTLY_VERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-19

## Source contract

Learning Thor C01/C04/C06, Volume 01 CMD-017 (`I'm biased` / challenge my read), forensic Volume 02 CO-014/015, Known/Observed/Shadow safeguards, Historian sampling-bias and negative-control requirements. The Decision Engine, not dashboard text or a user's interpretation, retains authority over any downstream decision.

## Implemented

Exact bounded CAP-016 request on the existing owner-role-guarded `POST /api/relational/analysis/bias-challenge`: command, explicit relation, verbatim user claim, owner-designated supporting/challenging native event IDs (max 12 per side), and optional timezone-aware knowledge cutoff.

- Rejects cross-relation/unavailable event IDs, overlap between roles, duplicate nominated IDs, malformed/oversized claims, invalid/naive cutoff and malformed identities.
- Reads **only** existing `evidence_events` metadata. When cutoff given, requires both `AvailableToEngineAt` and actual `IngestedAt` at or before that cutoff (EventTime is for chronology); unresolved or future-knowledge events are explicitly withheld rather than retroactively admitted.
- Outputs SHA-256 native source identity/lineage, event origin/tier/modality/runtime eligibility, bounded counts and duplicated-source warnings. Does **not** disclose raw private text, claim that nominated positive/negative controls prove their semantic roles, treat multiple rows from one packet as independent sources, infer unseen counterexamples absent or silently promote manual/derived observations to direct evidence.
- Provides three distinct two-sided review prompts: challenge overinterpretation; challenge permanent-null underfitting; request falsifiers/independent negative controls. Outcomes are `NOT_DETERMINED` until an independent grounded decision review. The user claim is expressly an interpretation, not a source observation.
- No new evidence, derived-decision record, calibration, replay, relationship wall, formal EOD, gates, consent, artifact, or source cursor writes. No GitHub Actions run.

## Acceptance/debt

Added `services/system/msc_bias_challenge_command.py`, `tests/test_bias_challenge_command.py` with 16 isolated SQLite fixture methods **written, not executed**, strict guarded route, route contract v1.215.0 and updates to build/repair ledgers. Source-project representative fixture parity, semantic review of actual source contents, native negative-control/independence full coverage, owner acceptance and 00–255 verification remain pending. This is a **bounded CMD-017 adapter**, not a fully validated replacement for the original Decision Engine adversarial analysis.

**Next:** 269 — LT-AUDIT-MIG-017 — Source-trace command.
