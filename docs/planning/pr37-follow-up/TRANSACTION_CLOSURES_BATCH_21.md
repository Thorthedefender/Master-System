# PR51 batch 21 — PR37-017 declared operation health matrix

Reviewed parent `05e33e31105bfe3b89eb3af705963ecefe350a6e`. Original implementation `a8474eb1fabb5f67027f67b3179594de3c9581cf`. Minimum: availability, permission, readiness and evidence reported separately. Mandatory package: capability-by-operation health matrix, probe provenance, bounded refresh; healthy process with held write must still display restriction. Original scope is the declared native capability projection, not authenticated permission evaluation or live operations.

## Confirmed diagnostic defect and repair

Baseline test: 6/7 methods passed; five adverse subcases in one method failed. Truthy but malformed boot gate values (strings, integer, list and mapping) displayed boot evidence available on a write row instead of held. Require the literal boolean true in the **read-only diagnostic projection**. This does not change the boot gate, actual admission, authorization, capability registry, probe transport, endpoints, or execution. No permission or readiness is granted.

## Local engineering closure

After repair, 7/7 isolated checks passed (six new, one prior rerun). Tests supply fixed synthetic inventory and boot evidence; all real inventory calls are explicitly rejected. All four profiles, wired versus not wired versus retired, denied execution, missing/invalid/unknown storage, missing schema evidence, explicit true versus held and malformed gate, and preserved external evidence provenance without permission are covered. Static source review traces the original base GET route to the projection. The original bounded probe cache was not modified or invoked. Zero forbidden socket/process operations under Python audit guard. No actual runtime, network, permissions, user data or effects.

PR37-017 **LOCAL_ENGINEERING_CLOSED** for declared local operation-health projection only. Actual peer refresh/health, native HTTP, authenticated permissions, host and full project acceptance remain pending. The separate bounded inventory probe transaction is not closed by this result.

## Exact baseline input blobs

| Path | Git blob |
|---|---|
| services/system/msc_capability_health.py | `0ec2f062386aa27b506b9ed8115ca79258e83e95` |
| services/system/msc_master_capabilities.py | `c6d25d8a093768a6f83fbfb035415d69dae3a820` |
| services/system/msc_master_inventory.py | `ce9fa8e1dcd9cb376b4c094b08167842d2f44759` |
| services/system/msc_master_lab_registry.py | `1f89221ee14e247ae2addaaf5288462fc97863c1` |
| services/system/msc_master_ownership.py | `26055814070e978512000929ece40edbcb7ca4b8` |
| services/system/msc_master_config.py | `28854d3e3b8036ee7e321c8a53204aa822eb3f0d` |
| services/system/msc_master_feature_matrix.py | `94c376a31ca21a0d590a8b968a4c211b15d69400` |
| services/system/msc_clock_integrity.py | `8dbb0635c754dc8855cc26b44affe2e34cc57ccb` |
| tests/test_pr37_capability_health.py | `39577d71c39c8f3113845a8eb8c46160c1f5e122` |
| server.py | `496cf48dabbf7234a88f02d12462665d04e05434` |

Corrected projection: `45270a24780e3613e0d0b0accdb364f97d9ba873`. New fixture: `ddcf3018deedb57f2c8a8d5e91c9601aef224cbb`.
