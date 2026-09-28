# PR #36 — Post-Overnight Stabilization / Repair

Status: **Reserved / planning only — do not start implementation yet**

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

This PR is intentionally opened only to reserve and preserve scope. **No implementation work should begin before the planned October 3 review unless explicitly directed.**
