# PR37-264 — Technical graph display integrity

Frozen scope: detect inconsistent endpoint, predicate, duplicate edge, and scope evidence; an invalid edge must not make unaffected graph records unreadable.

On the exact reviewed parent `fdfcef70a564e426f14d9c2809fe5d6e758539cc`, the native technical graph page rendered inconsistent predicate/type, identity, and provenance values as authorized active edges; null provenance could clear the entire page. Repeated identities across pages, duplicate pairs and malformed pagination metadata were not held. Ten of eleven synthetic GET-only tests reproduced presentation defects; a valid declared-edge control passed.

The existing People technical graph view now distinguishes returned declarations from independently verified graph state. It checks the current declared ontology and allowed endpoint pairs, opaque record identifiers, expected grounding indicators, bounded provenance and unique occurrence keys. Invalid edges are held without discarding unrelated rows; duplicate edge identities or relationship pairs hold conflicting displayed rows across pages. Malformed paging is not offered as a continuation; genuine empty, held and unavailable responses remain distinct. Existing valid provenance display and explicit correction preview button remain unchanged; no correction requests were sent. Actual endpoint authorization, graph store, traversal, mutation and correction handlers are unchanged.

Source `67a5af2df2219379ee74d9c5596f48c08bcf99ee`; fixture `ce847d55485957e59897454b779ea7ba2fcc3551`. Eleven new and seven prior synthetic DOM checks passed (no browser, real token, network call or store). Source syntax passed. 

**PR37-264 remains partial:** actual bounded native graph audit, independently scoped endpoint/provenance verification, authorized correction preview integration and host/browser acceptance are pending. Returned declarations do not establish scope or independent source truth. All original 500 IDs and 85 local engineering closures retained.

146 evidence index + six disposition + eleven new + seven prior = 170/170 selected checks, zero skipped or forbidden effects.
