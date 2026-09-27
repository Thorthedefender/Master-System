# MSC round handoff — 2026-09-27

This is the current resume checkpoint for the active development round.

## Authoritative development stack

- Repository: `Thorthedefender/Master-System`
- Foundation branch: `round-ingest-reconciliation-v2` — PR #27
- Current top-of-stack branch: `round-memory-durability-v2` — PR #29
- Do **not** merge either branch to `main` without explicit owner direction.
- Other MSC conversations may advance these branches. Always re-resolve branch heads and exact-head CI before editing.

## Current round status

| Round area | Current status |
| --- | --- |
| Ingest hardening / native routing | Implemented and green in CI |
| Scoped clean reset | Canonical reset implemented and tested |
| Native-first ingest acceptance | Implemented and tested |
| Core Fabric integration | Implemented and regression-tested |
| Memory/database durability | Implemented on PR #29 and green in CI |
| Identity/People discovery + resolution | Implemented and tested |
| Fabric Visualizer / ingest lineage | Implemented and tested |
| Learning Thor → MSC infrastructure | Implemented; real corpus acceptance still required |
| Learning Thor independence milestone | **Not yet proven** |
| Financial Node | Implemented and tested |
| Calendar Node | Implemented with store + runtime API tests |
| Android/Fold modernization | Implemented; signed APK workflow green on foundation |

## Ingest product contract

Ingest is an intelligence intake system, not a file parking lot or one-destination router.

1. Preserve source bytes, SHA-256 and provenance.
2. Decode/inspect what MSC can understand and explicitly mark what it cannot.
3. Allow one artifact to project into multiple native MSC systems.
4. Native Evidence, Learning provenance and provenance Memory are first-class destinations.
5. Optional external adapters never gate native MSC completion.
6. Semantic Learning remains owner-review gated.
7. Training-dataset approval is separate from Learning approval.
8. People metadata remains editable after artifact approval.
9. Multi-person conversations/screenshots preserve explicit roles.
10. Nothing may claim complete/delivered/understood unless the corresponding downstream state actually exists.

## Foundation fixes completed this round

### Ingest lifecycle and native projection

- terminal supersession and queue reconciliation
- exact promotion-envelope delivery dedupe
- Learning provenance projection after scan/folder completion
- bounded deterministic content analysis
- native projection ledger for Evidence, Learning, provenance Memory, project/identity context and system candidates
- post-approval metadata edits trigger reprojection
- optional external handoff is displayed separately from native completion

### Canonical reset and acceptance

Canonical reset path:

- `deploy/unraid/reset-ingest.sh`
- `ops/maintenance/reset_ingest_state.py`
- `docs/ingest/clean-reset.md`

Compatibility aliases delegate to that path rather than maintaining a second reset implementation.

The reset preserves unrelated owner state while rebuilding ingest-derived state. It resets/quarantines ingest runtime data, native projection state, receipt state, ingest-derived Learning/training state, ingest-derived provenance Memory, ingest Identity mentions and System Registry candidates.

Acceptance command:

```bash
./ingest-acceptance.sh "Learning Thor"
```

Native completion is authoritative. A clean accepted artifact must have real native Evidence, registered Learning provenance and active provenance Memory. Optional external adapters are attention-only unless a test explicitly requires them; any claimed external delivery must be receipt-driven.

### Identity / People

Implemented:

- canonical people and aliases
- unresolved person mentions with provenance/confidence/role
- exact unambiguous reconciliation
- ambiguity stays unresolved
- merge mention into an existing canonical person
- reject mention
- atomically create a new canonical person from an unresolved mention
- reconcile other exact unresolved mentions only after explicit owner creation
- reproject affected ingest artifacts and identity references after owner corrections

Raw names are never silently promoted into canonical Human Identity.

### Fabric integration and Visualizer

Regression coverage now pins key pathways such as:

- Ingest → Provenance
- Provenance → Identity
- Provenance → Learning
- Provenance → Retrieval
- Retrieval → Relational Memory
- Planning → Decision → Safety

Relational Memory now pulses the dedicated `relational_memory` fabric.

Fabric signal traces preserve both the signal kind and caller payload kind.

In ingest-lineage mode the Visualizer resolves real downstream objects, including:

- Learning observations
- Identity mentions
- System candidates
- actual provenance Memory records

### Memory/database durability — PR #29

Memory Fabric schema 2.1 adds:

- SHA-256 content integrity per Memory record
- migration/backfill for older databases
- deep content-hash verification
- SQLite quick/integrity checks
- foreign-key verification
- database health surfaced into runtime readiness
- verified online backup to Master-owned storage
- backup file SHA-256 metadata
- reconciliation of all Memory table counts in backups
- copied content-hash verification before a backup is declared verified
- provenance updates refresh their integrity hash
- durability controls in the Memory UI
- store-level and HTTP/runtime regression tests

Foundation behaviors preserved in the restack include `relational_memory` routing and exact provenance lookup through `by_source_refs()`.

### Financial Node

Implemented and tested:

- institutions
- person-owned accounts
- integer minor-unit money
- transactions
- balance snapshots
- obligations
- provenance
- correction/supersession history
- no automatic bank/payment actions

### Calendar Node

Implemented and tested:

- calendars
- events
- extracted event/date candidates
- owner approval before candidate promotion
- rejection without event creation
- correction/supersession history
- participants
- reminders
- dependencies
- canonical Identity enforcement at the HTTP boundary

### Android / Fold modernization

The Android client remains the trusted native shell for the live MSC web application, uploads, device identity, notifications and verified updates.

This round added:

- stable AndroidX WindowManager integration
- compact / medium / expanded window policy
- side-pane chrome on larger windows
- separating vertical-hinge dual-pane behavior
- tabletop/horizontal-fold spacing
- resizable activity declaration
- adaptive policy unit tests
- Android PR workflow on `round-*` branches
- signed APK build/signature/checksum verification

The foundation Android workflow is green.

## Real Learning Thor acceptance — remaining blocking gate

The code-level/synthetic gates are green, but **the actual private Learning Thor corpus has not been accepted on Tower in this chat**.

The historical file previously used for this purpose was:

`MSC_Learning_Thor_Full_Ingest_2026-09-23.zip`

It is not currently available through this conversation/project file surface, so do not claim the real-corpus milestone has passed.

The required real-world sequence is:

```text
full MSC backup
→ reset dry-run inspection
→ canonical scoped reset
→ real Learning Thor corpus ingest
→ decode / route / reconcile
→ native Evidence
→ Learning source registration
→ provenance Memory
→ Identity/People resolution
→ structured system/config candidates
→ owner Learning review
→ separate training curation review
→ optional external receipt validation
→ final count reconciliation
```

The real corpus must prove:

1. clean healthy Ingest DB
2. correct Learning Thor source/project attribution
3. package/file/SHA reconciliation
4. only genuinely ambiguous items enter review
5. Evidence exists natively
6. Learning sources exist natively
7. provenance Memory exists natively
8. multi-person relationships and corrections survive reprojection
9. configs/engine/build artifacts create reviewable structured candidates
10. Learning review remains owner-gated
11. training curation remains separately owner-gated
12. retired/superseded sources cannot contribute active retrieval context
13. optional external handoff stays separate and receipt-driven
14. job/artifact/projection/review/delivery counts reconcile end-to-end
15. nothing silently dead-ends behind “no destination” / “adapter not configured”

Only after that passes can the round claim the Learning Thor independence milestone.

## Resume procedure

1. Re-resolve #27 and #29 heads.
2. Verify exact-head CI; do not trust SHAs in old conversation notes.
3. Keep normal development on the `round-*` stack.
4. Do not merge to `main` without explicit owner direction.
5. Before Tower reset, run the reset dry-run and inspect the plan.
6. Use the real Learning Thor corpus for the final acceptance; synthetic fixtures do not substitute for it.
