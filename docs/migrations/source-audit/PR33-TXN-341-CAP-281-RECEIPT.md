# Transaction 341 — LT-FS02-CAP-281

Baseline d0b12e27abbf54b78a41730e1b43c1a3aff6ebcb; Action Sensor / Context.

## Source and disposition

`EXISTING_NATIVE_AXIS_SEPARATION_RECONCILED / REGRESSION_COVERAGE_ADDED / LOCKED_SOURCE_AND_EXECUTABLE_VERIFICATION_PENDING`. Telegram Decoder.md v1 (matching file ID/reported size; locked v12 unavailable), lines 322–328 states intensity is not polarity. Inspected existing decode_domain_response: independently validates and preserves caller-supplied semantic valence, content intensity and dyadic intensity without inferring missing values; existing consent/selection/enactment flags are false. Documented the invariant in the native function and added five synthetic regression methods for unknowns, same-intensity opposite/neutral polarity, reverse independence, authority separation and numeric bounds. No functional expansion, inferred emotion, person-specific calibration, message feature extraction, source-tier promotion or state mutation. CAP-280 exclusion retained. Tests authored, not executed; full source lock and downstream native readback/legacy audit remain pending. Receipt `docs/migrations/source-audit/PR33-TXN-341-CAP-281-RECEIPT.md`. CAP-282 not started; no GitHub Actions.

Source lock: file_00000000b64481f5b6ee3146da072700, 35119 reported bytes; recovered v1, locked v12. The existing numeric ranges are destination conventions, not source-calibrated personal measurements. No real-person records committed. Tests target the native decoder function only, not every downstream consumer. CAP-282 remains unstarted.
