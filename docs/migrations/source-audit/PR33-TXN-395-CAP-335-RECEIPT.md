# Transaction 395 — LT-FS02-CAP-335

Baseline db67700c06e4b5e2ac67496f06920290477163ec.

`IMPLEMENTED_DECLARED_REPLAY_PREREQUISITE_FAIL_CLOSED_BOUNDARY / EXECUTABLE_AND_NATIVE_PARITY_PENDING`. Sweep-02/03 capability inventories identify historical/live replay, calibration, transfer weighting and held-out validation as prerequisites; original locked source hash/version not verified. Added rejection of explicit V3.1 self-declared replay prerequisite/receipt fields in legacy core, dependency resolver and seeded execution; requirements metadata is not execution proof. Six synthetic regression methods authored, not executed. Decision: maintain fail-closed behavior rather than execute private relationship simulation or trust caller-declared validation. This is an explicit-field boundary only, not a native replay verifier or general proof system. Untagged, differently named and direct paths remain unaudited. No private data imported, live mutation, sampling or Actions. Receipt `docs/migrations/source-audit/PR33-TXN-395-CAP-335-RECEIPT.md`. CAP-336 not started.

Primary source named by Sweep-02/03: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md. Inventory: Volume_B_Current_System_Capability_Inventory.md; Volume_F_Historian_Calibration_Forecast_Simulator.md.
