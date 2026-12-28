# PR37-056 carryover — defensive identity grounding

**Local engineering closure for the existing negative identity grounding boundary.** Original acceptance: raw names/aliases never implicitly become confirmed identity, same alias shared by two people remains unresolved. Existing scoped HumanIdentityStore and logic rule filter preserve that separation; no identity lookup or free-text identity mapping added.

Repair: bound structured claim traversal, reject malformed key shapes, retain exact held count with bounded path metadata, deny non-string identity key input rather than coercing unknown objects. No new associations, inference, grant, action or source collection.

Validation: 7/7 selected synthetic local tests, five exact original tests using disposable Identity/Logic stores (unique aliases/raw IDs candidate only, duplicate aliases unresolved, cross-source group not extended, structured claim removal, rule cannot derive confirmed identity) and two new bounds tests. Initial fixture materialization lacked two local dynamic helper dependencies; reran with exact source dependencies, zero external socket/subprocess operations or DB outside fixture. No real identities or actual consent grants.

Formal deployed/native cross-domain scope/owner acceptance remains pending. No CI, publication or production.
