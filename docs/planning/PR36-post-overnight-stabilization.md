# PR #36 — Post-Overnight Stabilization / Repair

Status: **Implementation authorized 2026-12-15 — draft, not deployed**

Earliest planned dive-in date: **2026-10-03**

## Overnight baseline

Observed after approximately 12 hours of unattended runtime:

- 134,668 fabric events
- 1,525 entities
- 10 relations
- 278 semantic memories
- 1,493 ingest items requiring review
- 17 ingest items blocked
- 5 handoffs stopped
- 0 People identities
- 0 relational memories
- 843 Learning review items

## Repair scope

1. **Ingest review overload**
   - Reduce the manual-review pileup.
   - Improve automatic classification, routing, extraction, and disposition.
   - Determine why items fall to review instead of completing automatically.

2. **Blocked ingest**
   - Diagnose and eliminate blocked items.
   - Improve retry, recovery, and reroute behavior so blocked jobs are not dead ends.

3. **Stopped handoffs**
   - Repair stopped handoffs.
   - Make failed or incomplete handoffs recoverable rather than terminal.

4. **People identity pipeline**
   - Investigate why extracted entities are not becoming People identities.
   - Repair entity -> person detection -> identity resolution -> People fabric population.
   - Support historical conversations containing multiple people.

5. **Relationship extraction**
   - Investigate low relation creation relative to entity/event volume.
   - Repair entity-to-entity relationship extraction and persistence.

6. **Relational memory**
   - Fix the pipeline producing zero relational memories.
   - Ensure discovered relationships flow into memory.

7. **Semantic memory conversion**
   - Review semantic-memory yield versus overall event volume.
   - Distinguish healthy filtering from downstream bottlenecks.

8. **Learning review overload**
   - Diagnose why a large volume lands in Learning review.
   - Increase safe automatic learning/configuration where confidence permits.
   - Preserve human review for ambiguous or consequential changes.

9. **Fabric event efficiency**
   - Audit event volume for duplicate processing, excessive recycling, retries, or loops.
   - Verify that high event volume represents useful progression rather than churn.

10. **End-to-end unattended completion**
    - Acceptance path:
      ingest -> extraction -> entities/people/relations -> memory -> learning -> handoff/destination
    - Minimize manual intervention.
    - Recover cleanly from failures.

## Guardrail

Owner authorized implementation on 2026-12-15 after PR44 recovery. Preserve the original scope and human review/authorization boundaries. The historical September counters above are not current live measurements.

## Transaction 00 — Baseline and review-backlog audit

- [x] Synchronize planning branch with repaired main `136fd3202b804ddd931a0a71a2b5761f84421e2b` without discarding the planning commit.
- [x] Implement a read-only aggregate audit of current staged review and quarantine items, split by recognized recorded reason, with distinct job counts and a historical-disposition comparison. No raw file paths, person identifiers, or raw reasons are emitted.
- [ ] Execute regression tests and collect fresh host counters before changing routing policy.

Run locally on a verified ingest SQLite database with `python ops/maintenance/msc_ingest_review_audit.py /path/to/ingest.sqlite3`. The tool opens an existing database read-only, does not initialize a store, and refuses missing schemas. Unknown reasons require investigation; protected review gates are not candidates for automatic approval. No runtime acceptance is implied by adding the tool.


## Expanded build ledger — 500 transactions

Owner requested fifty distinct major repair and upgrade transactions for each of the ten locked scope items. See [the master build ledger](pr36/README.md) for ranges, individual acceptance criteria, dependency ordering and the acceptance register. Transaction 00 is a separate prerequisite; all 500 new transactions are open. No scope item is removed. The work is planned, not implemented or verified by this expansion.
