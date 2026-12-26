# PR51 batch 25 — PR37-035 and PR37-037 read-only projection repairs and evidence

Reviewed parent `86c285bd73221881c3d700e76006fd69f9f6deee`. Original PR37-035 inspection boundary `11984a0cf350c7b65a6e247b33f9c52d247a376f` and follow-up `009dabe387d2b010ac1951deeb0d69173ad1b2e8`; PR37-037 integrity `066f5b8349bcaf6cf9be341a2fadd9b4e4f789c6` and follow-up `53443e2c21f16845840f77f511102dd1d59c0000`.

## PR37-035: additional partial evidence

All five declared read-only redacted lanes exercised against actual disposable base schema with synthetic private markers in every row; unknown fields map to fixed vocabulary, repeated reads preserve exact database bytes. 10,002 synthetic records exercise explicit offset ceiling; no misleading continuation; scope remains single request. Four selected checks passed (two new, two prior rerun). No code change.

## PR37-037: two confirmed local robustness gaps corrected

Baseline new suite 3/5 methods passed. Five malformed non-mapping row shapes raised AttributeError rather than a typed held projection. A large bounded preview had no explicit pagination-ceiling indicator despite more rows remaining and no next offset. Correction: invalid row shape returns logical quarantine with no identity, payload or raw exception; page ceiling exposed as an additive boolean (remaining rows are not represented as complete). No changes to write, repair, activation or authority. Valid dict inputs retain existing contract. Native callers reviewed as source (q/one return dict, explicit preview route), not executed.

Seven selected checks passed (three new, four prior rerun). Includes malformed shape, mixed valid/invalid fixtures for all three lanes, explicit ceiling, outcome counts, no raw synthetic marker, no write and no automatic repair. All 11 selected local checks passed after correction, five distinct new methods, six previously selected rerun. No actual network, process execution, server import, live data, physical repair or autonomous work effect. Audit guard reported zero forbidden events.

Both transactions remain **PARTIAL_LOCAL_EVIDENCE**. Native server GET read guard, explicit refresh behavior, actual native work sync exclusion, proxy persisted-state regression, HTTP/host integration and owner acceptance are still pending. The declared pure read-only projection witnesses do not close these entire slices or promote formal acceptance. Local closure register remains 20/500.

## Exact reviewed baseline input blobs

| Path | Git blob |
|---|---|
| services/system/msc_master_inspection.py | `7d420b1f5b38a1db37dda5e7c72723d54c2e1907` |
| services/system/msc_master_record_integrity.py | `280815bc49c6958522cb606bb16a55931f08cc3b` |
| services/system/msc_master_startup_migrations.py | `972f537384f73e33565f3868e958bb0571d95c55` |
| services/system/msc_master_ownership.py | `26055814070e978512000929ece40edbcb7ca4b8` |
| services/storage/msc_sqlite.py | `a0a03e33d25d2cc0f523afdbb7c0fd46b14ff523` |
| tests/test_pr37_master_inspection.py | `b0c0cb042028501b06e392fb81864da96963f96e` |
| tests/test_pr37_master_record_integrity.py | `657618a1339a62701c62b8fb0955d5fa2ba0f1f4` |
| server.py | `496cf48dabbf7234a88f02d12462665d04e05434` |

Corrected integrity module `3633af8d4ca0260ed671b03aafee2b2082e2e968`; new fixture `81a0c73d1669acd1cbffac0cd53a1ce7bb0b2b07`.
