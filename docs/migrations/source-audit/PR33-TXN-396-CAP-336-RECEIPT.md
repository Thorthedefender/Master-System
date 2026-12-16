# Transaction 396 — LT-FS02-CAP-336

Baseline a38151b6715c98c5f4a81adb0ad1be1234d00ae0.

`IMPLEMENTED_DECLARED_HISTORICAL_TRANSFER_AUTHORITY_BOUNDARY / EXECUTABLE_AND_NATIVE_PARITY_PENDING`. Sweep-02/03 capability inventories name HistoricalTransferWeight as a cross-era calibration construct; original locked source hash/version not verified. Added rejection of explicit historical-transfer weight/receipt fields in legacy core, dependency resolver and seeded execution, plus non-executable boundary metadata. Six synthetic regression methods authored, not executed. Decision: preserve historical/live separation and reject unvalidated transfer authority rather than compute person-specific relationship transition weights or import private event histories. Native fitting, transfer validation and full source parity not implemented; untagged/renamed inputs and other direct paths unaudited. No private values copied, live mutation, sampling or Actions. Receipt `docs/migrations/source-audit/PR33-TXN-396-CAP-336-RECEIPT.md`. CAP-337 not started.

Primary source named by Sweep-02/03: Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md. Inventory: Volume_B_Current_System_Capability_Inventory.md; Volume_F_Historian_Calibration_Forecast_Simulator.md.
