# PR38-09 — exact read-only link review recheck

Parent: 98cd84d63fe6503ad001bf429ad5bf76e6b29d18. All unchanged fixture dependencies were checked against its exact tree. Baseline 8/8 existing tests passed; four new cases failed before implementation and 12/12 selected tests passed after repair using isolated synthetic SQLite fixtures (no sockets/subprocesses or live records).

A versioned review binding includes exact selected person, obligation, calendar, revisions, due date, zone and recorded source identity. Existing preview remains read-only. A caller supplying an earlier digest receives either a matching observation or a static held result when facts changed; absent and foreign records remain indistinguishable. The returned preview excludes financial source fields, amounts and payees. A source change with unchanged legacy revision cannot reuse a previous review. This is an observation receipt, not an authorization or atomic cross-store proof (explicit flags false).

PARTIAL: actual authorized candidate creation, replay/idempotency, cancellation/supersession and cross-store atomicity still require a native authority and durable coordination boundary. No calendar writes, automatic scheduling, payment, connector, role/grant or production action. Preserve the previous commit to roll back.
