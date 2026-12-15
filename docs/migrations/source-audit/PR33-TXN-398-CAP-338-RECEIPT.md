# Transaction 398 — LT-FS02-CAP-338

Baseline 07d07608d972ceaf2ec18ccac8d37f82cd662395.

`IMPLEMENTED_DECLARED_EXACT_RUN_COUNT_AUTHORITY_BOUNDARY / EXECUTABLE_AND_NATIVE_PARITY_PENDING`. Protocol and build Library v1 excerpts both specify exactly 1,000,000 draws after replay and validation; original locked versions/hashes unverified. Added distinct V3.1 requirement metadata and rejection of declared V3.1 count/receipt fields in legacy core, resolver and seeded execution. Even an exact count is not proof of execution or authorization. Legacy production count requirement unchanged. Six synthetic regression methods authored, not executed. Decision: preserve the source contract without performing private simulation, importing personal histories, or inventing a native run receipt. No actual draws, live mutation or Actions. Native V3.1 sampler, replay and release verification not implemented; other claim paths unaudited. Receipt `docs/migrations/source-audit/PR33-TXN-398-CAP-338-RECEIPT.md`. CAP-339 not started.

Sources: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md (file_0000000043c881f5adea35500e6a62b2); Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md (file_000000008cc481f586eb50dcb3801bfa); Library v1.
