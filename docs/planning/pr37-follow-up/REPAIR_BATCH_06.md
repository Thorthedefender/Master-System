# PR51 repair batch 06 — Medical Node aggregate summary presentation

Base: `b0ced2d89dbcd084b3ac63b2b80b8a8312befa86`. This is a bounded UI correction, not full acceptance of a numbered transaction. The frozen 500-row ledger remains unchanged.

## Reproduction and correction

The existing read-only aggregate metrics defaulted omitted values to zero and left old numbers visible while a refresh was pending or failed. The Medical store's existing source contract (`services/medical/msc_medical_store.py`, blob `83ef87fc1315a16957a98766da88e8c48348ff61`) calculates six integer COUNT fields. The browser now presents a snapshot only when all six counts are nonnegative safe integers and the active-record and distinct-person totals do not exceed all events. Missing, partial or contradictory snapshots display unavailable; a complete empty response still displays zero. Starting a refresh clears stale aggregate figures and a current failed refresh leaves them unavailable. Existing read-revision fencing preserves newer results. A label distinguishes aggregate counts from the selected timeline.

The existing timeline request, endpoint, authorization, access grants, correction and creation paths are unchanged. No actual medical records or live services were accessed. No medical advice, clinical functionality, permissions improvement, session changes, production readiness or server authorization acceptance is claimed.

## Local evidence

- Original UI blob `d57003028ecb7177efc946ad2e7241b386534627`; original route blob `ea77ec75bc8e8f9c27143661cde73144680de40c`.
- `node --test tests/test_pr51_medical_summary_display.js`: baseline 3/12 pass, nine reproduced failures; repaired 12/12 pass. Synthetic fixture evaluates presentation only with stubbed GET responses, no network, live account, or mutations.
- `node --check apps/master-system/web/assets/medical.js`: pass.
- Formal broader acceptance, actual browser/host readback and CI remain pending; CI held by owner. No deployment.
