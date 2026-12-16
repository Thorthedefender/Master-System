# PR36 — 500-transaction stabilization build ledger

Status: **planned / implementation in progress; not deployed**  
Baseline: repaired main `136fd3202b804ddd931a0a71a2b5761f84421e2b` (PR44).  
Authorized expansion: 2026-12-15.

## Scope and numbering

The original ten locked workstreams each have exactly 50 distinct implementation transactions. PR36-001 through PR36-500 are new planned work, not a claim that these defects all exist. Transaction 00 (branch synchronization and baseline diagnostic) remains a separate prerequisite outside the 500, with fresh host measurement and executable verification still open. Existing capabilities should be verified and repaired where necessary, not duplicated.

| Workstream | Range | Planned | Ledger |
|---|---|---:|---|
| Ingest review overload | 001–050 | 50 | [Workstream 1](workstream-01.md) |
| Blocked ingest recovery | 051–100 | 50 | [Workstream 2](workstream-02.md) |
| Stopped handoff recovery | 101–150 | 50 | [Workstream 3](workstream-03.md) |
| People identity pipeline | 151–200 | 50 | [Workstream 4](workstream-04.md) |
| Relationship extraction | 201–250 | 50 | [Workstream 5](workstream-05.md) |
| Relational memory | 251–300 | 50 | [Workstream 6](workstream-06.md) |
| Semantic memory conversion/yield | 301–350 | 50 | [Workstream 7](workstream-07.md) |
| Learning review overload | 351–400 | 50 | [Workstream 8](workstream-08.md) |
| Fabric event efficiency / duplicate or recycle-loop audit | 401–450 | 50 | [Workstream 9](workstream-09.md) |
| End-to-end unattended completion and recovery | 451–500 | 50 | [Workstream 10](workstream-10.md) |
| Total | 001–500 | 500 | 0 accepted at planning checkpoint |

## Execution and acceptance

1. Complete transaction 00: verify the read-only baseline audit and capture owner-authorized aggregate host metrics. September figures are historical, not current targets.
2. Work one numbered transaction at a time unless owner explicitly changes batch size. Inspect existing implementation, tests, and dependencies before modifying. Record whether repair, upgrade, or existing capability verification is appropriate; do not implement duplicate engines.
3. Each transaction requires a scoped implementation or existing-capability evidence, focused regression coverage (including failure paths), evidence references and explicit residual limits. Record status in the acceptance register. A planned criterion is not a test result.
4. Preserve scope permissions, explicit consent, human review, source provenance, retention, and withdrawal. Never use backlog reduction as justification for bypassing review. No covert surveillance, inferred private interpersonal states, sensitive profiling, or unauthorized identity/relationship linking. Workstreams 4–6 focus on explicitly authorized identity records, technical entity links, and supported declared relationships.
5. Prefer additive versioned schema changes, legacy persisted-state tests, idempotency, bounded retries, atomic receipts, and isolated rollback/restore drills. Never automatically restore or overwrite live databases. Keep PR44 startup and deployment safeguards intact.
6. Verify each workstream's dependencies before acceptance. Baseline instrumentation precedes routing changes; blocked ingest and handoff state contracts precede downstream completion; authorized identity and explicit relationship contracts precede relational memory; semantic provenance precedes learning; event invariants span all stages; final end-to-end tests depend on all earlier blocking items. Cross-cutting work may be brought forward only with documented dependency rationale.
7. Distinguish synthetic validation, repository implementation, owner-approved host pilot, and production acceptance. Keep the original PR33/43 migration acceptance gates separate; this ledger does not certify them.
8. No manual GitHub Actions, merge into main, production deployment, or actual corpus execution without owner instruction. Before release require the applicable legacy-database upgrade test, CI checks, verified backup, isolated rollback evidence, controlled host pilot and owner sign-off.

## Acceptance register

Start at 0/500 accepted. Every transaction listed in the ten workstream files is open by default until an evidence-backed acceptance entry is recorded. An implementation-only receipt does not satisfy live acceptance.

| Transaction | Status | Implementation / existing capability | Test evidence | Host/owner acceptance or rationale | Residual blockers |
|---|---|---|---|---|---|
| 00 (prerequisite; not counted) | In progress | 7619aed; shared read-only audit 1.1 | Focused replacement audit tests executed locally (6 pass) | Fresh aggregate host baseline pending | No host measurement; original audit suite pending |
| PR36-001 | Implemented; focused validation passed | Explicit active counters in IngestStore and first-party views; historical fields unchanged | QueueMetricsTests: active/history and zero backlog pass; real store integration fixture added, not executed | Host/CI pending | Full runtime and UI regression pending |
| PR36-002 | Implemented; focused validation passed | Shared versioned reason taxonomy for recorded classifier clauses; unknowns visible; no automatic approval | QueueMetricsTests: taxonomy, unknowns and redacted aggregate output pass | Host reason inventory pending | Unknown legacy reasons require review; not a decision engine |
| PR36-003 | Implemented; focused validation passed | Distinct job counts by disposition and combined union from one snapshot; audit/API shared SQL | QueueMetricsTests: overlapping jobs and zero backlog pass; integration fixture added | Host reconciliation pending | Full CI/host verification pending |

| PR36-004 | Implemented; focused validation passed | Age distribution per active lane: oldest, p50/p95; separate observed entry and legacy creation proxy; invalid times counted | BacklogDetailTests: known fixture ages and lane-transfer age pass | Host snapshot pending | Old queue-entry timestamps unavailable; proxy explicitly labeled |
| PR36-005 | Implemented; focused validation passed | Atomic additive SQLite transition journal with bounded UTC hourly reporting; separate arrivals, exits, removals and transfers; coverage marker | BacklogDetailTests: journal rollback, restart, no-op, rate reconciliation and coverage pass | Host and Docker upgrade pending | Pre-installation history cannot be reconstructed; startup/reset integration not tested |
| PR36-006 | Implemented; focused validation passed | One count per active artifact by stored classification domain; unknown values grouped and redacted | BacklogDetailTests: domain total reconciliation and redaction pass | Host reconciliation pending | Effective reroute domain is not asserted |
| PR36-007 | Implemented; focused validation passed | Recorded MIME format categories, including archives, structured text, documents, binary and unknown; no raw MIME labels emitted | BacklogProfileTests: archive/text/binary fixture counts and redaction pass | Host format inventory pending | Recorded media type is not a verified file signature or parent archive format |
| PR36-008 | Implemented; focused validation passed | Fixed confidence bins with separate missing and invalid categories; no coercion or recalibration | BacklogProfileTests: boundaries, missing, nonnumeric and nonfinite values pass | Host confidence inventory pending | Stored classifier scores are not calibrated probabilities; SQLite may represent NaN as NULL |
| PR36-009 | Implemented; focused validation passed | Protected policy review, explicit owner review, attribution review, routing uncertainty and unresolved gate categories; separate workflow error evidence | BacklogProfileTests: protected precedence, blocked with/without recorded error, missing workflow, legacy schema and redaction pass | Host review gate inventory pending | Classification is diagnostic only; recorded errors are not proof of root cause |

| PR36-010 | Implemented; validation pending | Audit 1.4 includes UTC capture and historical/fresh side-by-side review counts; no unsupported delta | Extended review audit fixture | Actual host capture pending | Historical timestamp and counting definition unverified |
| PR36-011 | Implemented; validation pending | Classification 1.1 immutable original receipt in existing metadata; read 1.0 without upgrade; unknown versions preserved on metadata updates | Receipt compatibility and store restart fixture | Host upgrade pending | No fabricated receipt for legacy rows |
| PR36-012 | Implemented; validation pending | Versioned structured original reason code from classifier receipt through store job serialization; legacy fallback labeled derived | Protected reason and metadata replacement regression fixture | API/host integration pending | Full HTTP regression and focused test execution pending |

| PR36-013 | Implemented; validation pending | Unknown format evidence blocks AUTO_STAGE, preserves original byte archival and explicit reason; protected routes unchanged | SourceSafetyTests and existing staging path | Host and full byte-retention integration pending | Limited format recognition; legacy rows not reclassified |
| PR36-014 | Implemented; validation pending | Bounded 512-byte signature checks, mismatch stops automatic routing; no new route inferred | SourceSafetyTests signature fixtures | Host pending | Signatures are indicators, not full parsers or malware scanning |
| PR36-015 | Implemented; validation pending | Shared all-entry ZIP structural check before manifest reads or extraction; reject traversal, symlinks, special files, collisions and expansion limits | SourceSafetyTests; updated preflight integration fixture | Host/Docker pending | ZIP only, central-directory checks do not guarantee integrity of all payloads |

| PR36-016 | Implemented; validation pending | Bounded generic manifest validation, typed fields, duplicate key/path rejection and safe field diagnostics; malformed source left untouched | ManifestSafetyTests | Actual preflight/host pending | Reject whole malformed manifest rather than guessing partial routing; rich package parser separate |
| PR36-017 | Implemented; validation pending | Compare route hints against independent classification; protected markers retained; generic manifests cannot inject package trust/canonical evidence | ManifestSafetyTests; classifier and package fixture updates | Host integration pending | Translated package labels remain proposals, not authorization; additional review load possible |
| PR36-018 | Implemented; validation pending | Monotone explicit review across root/default/member and project-scope branches; quarantine retained | ManifestSafetyTests and existing endpoint path | Host pending | Existing persisted approvals not retroactively changed |

Batch 001–003: local Python unittest discovery ran six focused tests on exact source blobs (queue metrics `abda7fe`, audit `31cdd3f`, tests `dc4d524`); all passed. Repository-wide, Docker and real store integration tests have not been run. Owner requested batches of three; transaction 00 remains open for host baseline. 3/500 implemented with focused evidence; 0/500 formally accepted until applicable remaining gates pass.

Batch 004–006: local Python unittest discovery executed five focused tests on exact source blobs (detail `a804fe2`, tests `d281dbf`); all passed. Audit 1.2 integrates detail reporting without initializing or mutating the inspected DB. The journal starts at installation, records actual membership changes in the artifact transaction, and does not manufacture historical transitions. The current unfinished hour is omitted. Legacy age is a separately labeled artifact-creation proxy, not measured queue age. No new automatic approvals. Full integration, Docker, upgrade/reset regression and host baseline remain pending. 6/500 implemented with focused evidence; 0/500 formally accepted.

Integration follow-up: corrected the approval fixture to reflect that the legacy all-status disposition counters change when stored disposition changes; they are not an immutable classification history. Added assertions for two atomic queue receipts on actual add/approve operations. This integration fixture has not yet run.

Batch 007–009: local Python unittest discovery ran 16 tests across QueueMetricsTests, BacklogDetailTests and BacklogProfileTests (5 new); all passed. The exact new profile module `0017ac9`, new tests `e3d646a`, and integrated audit 1.3 `ed3359e` were verified by Git blob hash. Prior tested queue/detail modules were retained. No review policy, classification thresholds, approval permissions, or persisted schema changed in this batch. The two dimensions of review gate and workflow condition are independent; neither grants approval. Full repository/real store/Docker regression and host baseline remain pending. 9/500 implemented with focused evidence; 0/500 formally accepted.

Batch 010–012: repository implementation only; focused tests added but not executed. Audit comparison is intentionally non-comparable until historical definitions can be established. Classification receipts are additive metadata, no persisted schema migration or routing-policy change. Reason code describes original recorded classification, not the current owner decision; legacy fallback is labeled derived. 12/500 implemented (9 with prior focused evidence); 0/500 formally accepted. No fresh host measurement.

010–012 follow-up: malformed schema values are treated as unsupported rather than crashing receipt decoding. The integration fixture now passes the reopened store job through IngestReview.enrich_job, the serialization path used by the HTTP job endpoint; an actual HTTP request is still pending. No focused tests executed in this session because the repository is not available to the local runner (GitHub DNS unavailable); GitHub Actions were not manually dispatched.

Batch 013–015: implementation only, tests not executed. Source format evidence is additive metadata and the reason taxonomy adds two codes (1.1; previous 1.0 receipts readable). Existing review/quarantine and protected reasons remain intact. New format gates only tighten automatic staging. ZIP symlink behavior intentionally changes from skip-and-warn to whole-source rejection. Shared structural preflight is repeated before manifest processing and extraction; declared per-member size bounds streaming. No persisted schema changes or deployment. 15/500 implemented, 9 with previous focused evidence, 0 formally accepted. Host baseline and full integration remain pending.

Batch 016–018: repository implementation only, tests not executed. Generic manifests are bounded and validated before staging; bad fields block the source without deleting it. Reserved trust/provenance fields are rejected; generic related-person declarations cannot create verified associations. Manifest-derived routing changes require review even for translated packages where independent classification would not auto-stage; matching routes that already independently qualify can still stage. Existing deduplicated approvals are not retroactively reopened. Explicit review is monotone and quarantine remains stronger. Taxonomy 1.2 reads prior 1.0/1.1 receipts. No database schema change, no manual Actions, no deployment. 18/500 implemented (9 with earlier focused evidence), 0 formally accepted.

016–018 follow-up: updated the public generic manifest schema to match the bounded runtime field contract, with runtime-only checks explicitly documented. Added a source-level integration fixture for malformed sidecar preservation, unchanged DB counts and default-true/member-false review precedence after correction. Test execution remains pending; local git ls-remote confirms GitHub DNS resolution failure.
