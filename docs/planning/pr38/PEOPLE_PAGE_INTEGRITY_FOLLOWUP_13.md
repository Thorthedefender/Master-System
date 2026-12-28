# PR38-13 — People returned-page integrity

Disposition: PARTIAL. Parent `a32c02c2f3ada4584eed7948f13f990c4f80a2ea`.

The existing authorized enrollment page UI counted duplicate records from subsequent pages, accepted malformed or mismatched continuation cursors, and displayed records inconsistent with the selected state. Three synthetic regressions reproduced. The presentation now validates bounded pages (50 at most), distinct ordered returned identifiers, subsequent cursor progression and selected-state consistency before appending anything. Inconsistent samples are withheld and the count becomes unknown, rather than inventing a complete count. Existing malformed-label redaction and inactive-record redaction remain unchanged; no identity lookup, new grants, review authority or service actions added. Valid pages still append distinct records and display the count of records returned, not the total across the store. The backend does not promise a snapshot across pages.

Actual validation: `node --test tests/test_pr51_people_presentation_privacy.js` — 12/12 passing (7 prior privacy checks + 5 new pagination checks). VM DOM/fetch fixture only, no actual credentials, network or writes. Revert this cohesive delta for rollback. Actual authorized route, snapshot across mutations, cross-node read consistency and owner visual/host acceptance remain pending.
