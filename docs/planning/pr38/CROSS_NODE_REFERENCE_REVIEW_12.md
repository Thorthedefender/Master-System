# PR38-12 — pinned cross-node identity reference review

Added optional exact expected subject and revision to the existing scoped Identity reference validator. Within its existing transaction, check the selected subject and revision; produce only a minimal review fingerprint and non-authorizing flags. Preserve the unchanged previous validation contract when no reviewed pin is requested. No new route, permission, data gathering, fallback matching or downstream projection.

Validation: 179/179 selected synthetic local checks (five new), including same-label distinct explicit references, wrong or stale expected subject/revision, post-rename review, withdrawn reference hold and unchanged unrelated review, and existing unpinned contract. Only disposable fixture records, no actual grants or real-person data. No network, subprocess or database/writes outside fixtures.

PARTIAL: Calendar/Financial consumers and authentic permission/review wiring, revision changes across stores and actual integrated host acceptance pending. No deployment, CI or PR publication.
