# Transaction 321 — LT-FS02-REBASE-005

Baseline PR43 head de1b531476d5528170d915ee0a43a1a81e1abd92. Owner: Growth Engine runtime, simulator and calibration respective lanes. Scope: source-declaration reconciliation only.

## Recovered source declarations

Five exact-title retrieved files match the file IDs and reported sizes of the Sweep-02 inventory records, not independently verified source bytes. GE lock v41 versus retrieval v1 is a version mismatch; the four protocol records have no locked version (retrieval v1). Missing lock versions cannot be treated as matching versions. No file-level content SHA-256 was independently obtained.

| Source | Locked size | Locked version | Retrieved version |
|---|---:|---|---|
| GE_Current_Heads.json | 9769 | 41 | 1 |
| Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md | 1875 | unknown | 1 |
| Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md | 1699 | unknown | 1 |
| Learning_Thor_RS_Action_Threshold_Calibration_v1.1_DUAL_TIMELINE.md | 1131 | unknown | 1 |
| Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md | 7441 | unknown | 1 |

GE source declares Sept29 formal EOD and timeline horizon 2026-09-29T18:13:00-05:00, measurement architecture LT-MUAC-0.3_R6 + Sept29 High-Receive/Agency recalibration, and measurement calibration LT-MUAC-0.3_R6_SEPT29. Its active_simulator and active_action_calibration pointers declare V2.2-COMPLETE and LT-RS-CAL-0.8. Keep these as source-era references; do not rewrite the frozen GE source.

Sept30 protocol LT-NT-3.1 explicitly supersedes LT-NT-3.0 for future full runs, not the GE formal wall. V3.1-COMPLETE declares READY / DUAL-TIMELINE INTEGRATED / NOT YET RUN. Calibration LT-RS-CAL-1.1-DUAL-TIMELINE declares TIMELINE-INTEGRATED / POSTERIOR NOT YET COMPILED. LT-NT-TIMELINE-REPLAY-1.0 names the same protocol, simulator and calibration targets. Declared control lineage is not a validated runnable profile or execution receipt.

## Namespace policy

| Namespace | Authority lane |
|---|---|
| ge.runtime | GE native CurrentHeadResolver / formal EOD and timeline |
| ge.measurement_calibration | GE native measurement overlay |
| simulator.protocol | Simulator protocol lineage |
| simulator.build | Simulator build lineage |
| simulator.action_calibration | R/S action-threshold calibration lineage |
| simulator.timeline_replay | Simulator chronological replay lineage |

The new offline assessor compares exact path/identity, byte size, version (null remains unknown), optional independently supplied digest, GE date/horizon consistency and exact labelled cross-linked control declarations. It returns namespace-scoped source claims only, never native heads. Conflicting or missing sources do not permit a fallback, cross-namespace overwrite, simulation execution or source promotion. No raw wall values or narrative are emitted.

Inspected existing destination code: msc_learning_thor_current_heads.py restricts native GE seed references and excludes active_simulator/active_action_calibration; msc_learning_thor_calibration.py distinguishes GE measurement overlays from legacy source calibration lineage and does not make legacy lineage a runnable profile; msc_naughty_test_dependency_resolver.py requires its own current compatible promoted native profile. Do not substitute the new source declarations for that profile or bypass its gate. The actual GE qualified Sept29 architecture string is not an exact supported entry in the existing GE adapter map; its source-specific native mapping remains unresolved. No silent alias, writeback, change to prior receipt, or new native resolver is introduced.

## Verification and limitations

12 synthetic tests authored for namespace isolation, no native selection/execution, source lock metadata/version/digest failures, missing control source, cross-link conflict, duplicate labels, path swap, horizon inconsistency and unknown lane rejection. Not executed in this connector-only turn. Full byte-bound source review and native runtime readback pending. No new workflow, no private narrative or numeric wall payload committed. V3.1 protocol/build/replay/calibration execution capabilities remain for their own later transactions; 322 not started.

Disposition: FORMALLY_NAMESPACED_SOURCE_DECLARATIONS / LOCKED_BYTE_AND_NATIVE_PARITY_PENDING.
