# PR36 workstream 05 — Explicit relationship extraction acceptance report

Status: implementation submitted for transactions 201–250; executable and production acceptance pending.

The authorized technical ontology contains six predicates for registered non-person endpoints only. Exact source occurrence, revision and permission grants govern declaration and graph visibility. Conflicts, unknown predicates, ambiguous endpoints and legacy evidence without current lifecycle verification are held rather than inferred. Scoped correction preserves prior assertions. Revocation and expiry restrict active visibility; logical retirement is not physical erasure.

## Evidence and gates

| Measure | Fresh baseline | Fresh after |
|---|---|---|
| Valid visible edges and source occurrences | Not measured | Not measured |
| Held/unresolved and policy-rejected assertions | Not measured | Not measured |
| Legacy provenance holds and integrity findings | Not measured | Not measured |
| Synthetic reference precision/recall | Not measured | Not measured |
| Graph query latency | Not measured | Not measured |

The historical ten-relation count is not an acceptance target or a verified current graph count. Aggregate, current-grant-only audit export and separate legacy receipt pages are implemented; neither scans or promotes an unauthorized legacy graph. Unknown ontology records remain held.

Run on an isolated checkout (commands not executed):
- `python -m unittest discover -s tests -p 'test_pr36_technical_relationships.py'`
- `python -m scripts.bench_pr36_technical_reference_extraction`
- `python -m scripts.bench_pr36_technical_graph --size 999`

Before acceptance: execute synthetic tests and benchmarks, inspect migration and rollback on authorized database copies, verify browser correction and authorization-negative paths, reconcile current scoped counts, and obtain owner approval. Local repository checkout failed with DNS resolution error; no executable result is claimed. Existing native graph and personal/legacy relationship systems are not migrated or automatically linked. No live graph processing, deployment, merge or manual Actions.
