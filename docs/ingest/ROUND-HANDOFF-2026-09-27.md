# MSC round handoff — 2026-09-27

This file is a resume checkpoint for the active development round.

## Resume target

- Repository: `Thorthedefender/Master-System`
- Active development branch: `round-ingest-reconciliation-v2`
- PR: #27
- Do **not** merge this branch to `main` without explicit owner direction.
- At checkpoint time the branch compared **254 commits ahead of `main` and 0 behind**.
- The branch is also being advanced from other MSC conversations. **Always re-resolve the current branch head and current CI status before making any new edit. Do not assume a SHA from this document is still the branch head.**

## User product contract clarified in this round

Ingest is an **intelligence intake system**, not a file parking lot or a manual one-destination router.

Owner intent:

1. Drop files/folders/ZIPs/screenshots/conversation exports/configs/build artifacts into Ingest.
2. MSC preserves source bytes + SHA + provenance.
3. MSC reads/decodes/parses what it can and explicitly marks what it cannot yet understand.
4. Fabrics determine the relevant internal destinations/projections.
5. One artifact may project into multiple internal MSC systems.
6. Factual provenance may become available as evidence immediately.
7. Derived/inferred semantic learning remains owner-review gated.
8. Training-dataset eligibility is a separate owner review from Learning approval.
9. Approval must not freeze editable metadata such as people relationships.
10. Native MSC storage must not depend on arbitrary external HTTP adapter configuration.
11. UI must distinguish native completion from optional external handoff.
12. Nothing may claim COMPLETE/DELIVERED/UNDERSTOOD unless the relevant downstream state actually exists.

## Critical real-world failures this round is fixing

Observed in the app:

- `Approved, but destination adapter is not configured`
- `No safe adapter`
- artifacts showed approved-for-downstream but sat in Ingest and never reached Learning/Memory/databases
- Brain/cycles reported no evidence because evidence never crossed into the stores they query
- approved artifacts could not be edited later to add/correct a person
- historical screenshots/conversations can contain multiple people, not one `person_ref`
- uploader identity is not the same thing as people depicted/mentioned/participating
- Learning Thor config/build/engine files had no durable native destination
- jobs/artifacts were largely status displays rather than operator-editable workspaces

## Ingest work completed in this thread

### Reconciliation / lifecycle

- trusted re-ingest supersession made terminal
- superseded artifacts cannot be approved/rerouted/rejected later
- parent jobs reconcile to superseded state
- delivered approval envelopes leave the pending-ready queue
- delivery dedupe now hashes the exact stable promotion envelope, so post-approval metadata edits create a new delivery revision
- async scan completion now projects Learning provenance
- async scan completion emits review/quarantine notifications
- folder-batch finalize projects Learning provenance
- stale folder-batch cleanup added
- pre-assembly folder ZIP storage gate added
- Unraid ingest env/mount names aligned with what the runtime actually reads
- legacy unused `/staging` bind retired while old data is quarantined if found

### Multi-person artifact relationships

Ingest now has first-class editable artifact-person relationships with roles such as:

- subject
- participant
- sender
- recipient
- mentioned
- depicted
- author
- related
- uploader

Key behavior:

- people can be added/removed/corrected **after approval**
- relationship changes have revision/audit history
- superseded artifacts remain immutable
- promotion metadata carries all related people
- post-delivery people correction produces a new handoff envelope instead of false dedupe
- Master re-projects artifact mutations so Learning/Memory/identity-context can refresh

### Native destination ledger

Added a Master-owned native ingest projection ledger.

Internal native projections currently include:

- Evidence/provenance
- Learning source registration
- provenance Memory
- project context
- identity context
- system/engine/config candidate tracking

Core native completion requires at least:

- Evidence = stored
- Learning = source registered
- Memory provenance = stored

The external adapter layer is now treated as optional/specialist handoff rather than proof that MSC has stored the artifact internally.

The Ingest UI has been reframed to show:

- Native MSC complete
- External handoffs ready
- destination ledger per artifact
- optional external adapter state separately

### Brain/evidence bridge

Factual ingest provenance is now upserted into Memory as `kind='provenance'`, `source_kind='ingest_artifact'`.

This is intentionally factual provenance only; semantic claims are not silently promoted.

The existing cognitive cycle already counts Memory recall as evidence, so this closes the “I gave you evidence but Brain says no evidence” disconnect.

### Deterministic content analysis

Added bounded local analysis while Ingest still owns staged bytes.

Current structural parsing/profiling includes:

- JSON / JSONL
- TOML
- INI / CFG / CONF
- properties
- YAML structural profile
- Python AST
- JS / TS / Java / Kotlin / Gradle lexical structure
- generic text profiles

Important safeguards:

- raw text is not copied wholesale into metadata
- secret-like config values are redacted
- files above the deterministic analysis bound are explicitly `deferred_too_large`, not marked understood
- system/engine/build/config signals create reviewable candidates
- semantic status remains candidate-only until owner review

### Learning vs training

Parsed ingest content can create idempotent pending Learning candidates.

Learning observations are still review gated.

A separate training-candidate ledger was added:

- waiting_learning_review
- pending
- approved
- rejected
- blocked

Rules:

- training candidate cannot be approved before the Learning observation is approved
- training approval only curates a future training example
- **no model training is executed by this workflow**
- if the Learning interpretation later becomes outdated/rejected, its training candidate becomes blocked

Learning UI now distinguishes:

- Approve learning
- Reject learning
- Approve for training dataset
- Reject for training

## Controlled clean ingest reset

User explicitly wants current ingest-derived state wiped and rebuilt cleanly this round.

Reset design is scoped/reversible:

- default is dry-run
- apply requires literal confirmation
- normal full MSC backup runs first
- ingest runtime data is moved to timestamped quarantine
- legacy ingest staging is quarantined
- receipt sandbox state is reset
- native ingest projection ledger is reset
- only Learning sources/observations/reviews/training-candidates derived from `source_kind='ingest_artifact'` are purged
- only provenance Memory derived from `source_kind='ingest_artifact'` plus its direct links/events is purged
- unrelated Human Identity, Medical, manual Memory, Connector/device identity, generation, migration, update state, etc. are preserved
- watched drop source files are not modified
- pre-reset Learning and Memory SQLite backups are written into reset quarantine
- reset manifest records exactly what moved/purged

Relevant files include:

- `deploy/unraid/reset-ingest.sh`
- `ops/maintenance/reset_ingest_state.py`
- `docs/ingest/clean-reset.md`

There are also newer reset/acceptance files on the active branch from concurrent MSC work; inspect current branch contents before choosing which maintenance entrypoint is canonical.

## Known CI checkpoint

Known full CI success from this thread:

- commit `734e7dd7f24350fb123eaa68e31f41e3e94d0320`
- workflow `Ingest Node Tests`
- conclusion: success

Many commits have landed after that from this and other MSC conversations. The next chat **must check CI on the current branch head before continuing**. Do not claim the current head is green until verified.

## Where this chat stopped

The next work item in this thread was **Identity discovery/resolution**.

Goal:

```text
mention / detected name
        ↓
identity candidate
        ↓
match against canonical Human Identity
        ↓
owner confirm / correct / create / merge
        ↓
canonical person relationship
```

Do NOT treat a raw package/display name such as `Els` as automatically being a canonical `person_id`.

Need to support:

- exact/normalized display-name matching where unambiguous
- aliases
- candidate identity records for unresolved names
- provenance for where a mention came from
- confidence
- role within an artifact/conversation
- owner confirm/reject/merge/create-person actions
- multi-person conversation/screenshots
- ingest artifact people editor should surface unresolved mentions/candidates alongside canonical people
- updates should re-project into Learning/Memory/identity context
- never silently create a canonical Human Identity just because a name appeared in a file

At the stop point, `services/identity/msc_identity_store.py` had been inspected and already contained substantial additional Identity work from the active round/concurrent conversations. **Re-read the current file before implementing anything; do not patch against the stale version from this chat.**

## Broader round list remains active

This round is not only Ingest.

Foundation:
- Ingest hardening / clean reset / real Learning Thor acceptance
- core functions + deeper Fabric integration
- persistent Memory/database strengthening
- Identity/People discovery + resolution

Interconnection:
- Fabric Visualizer
- Learning Thor → MSC migration
- Learning Thor independence milestone

Major domains:
- Financial Node
- Calendar Node

Experience:
- Android/Fold UI modernization

The current branch already contains substantial Financial, Calendar, System Registry, Fabric Visualizer/lineage, Identity, reset, acceptance, and other work from concurrent MSC conversations. On resume, inventory current branch reality before deciding what remains.

## Fresh Learning Thor acceptance standard

After pipeline fixes and clean reset, the real Learning Thor corpus should prove:

1. clean healthy Ingest DB
2. correct Learning Thor source/project attribution
3. package/file/SHA reconciliation
4. only genuinely ambiguous items enter review
5. evidence stored natively
6. Learning source registered natively
7. provenance Memory stored natively
8. people can be multi-valued and corrected later
9. parsed configs/engine/build artifacts produce reviewable structured candidates
10. Learning candidates require owner review
11. training candidates require a separate owner review
12. retired/superseded sources cannot contribute retrieval context
13. optional external handoff is separately visible and receipt-driven
14. job/artifact/native-projection/review/delivery counts reconcile end-to-end
15. no artifact silently dead-ends behind “no destination” or “adapter not configured”

## First actions in the new chat

1. Resolve the current head of `round-ingest-reconciliation-v2`.
2. Check PR #27 and the latest workflow run for that exact head.
3. Inspect recent commits because other MSC conversations may have advanced this branch.
4. Re-read:
   - `services/identity/msc_identity_store.py`
   - `server_runtime.py`
   - `services/ingest/msc_ingest_projection_store.py`
   - `services/learning/msc_learning_store.py`
   - `apps/master-system/web/assets/ingest.js`
   - `apps/master-system/web/assets/people.js`
5. Continue Identity mention/candidate/canonical resolution only after reconciling current code.
6. Keep changes on the round branch; do not merge to `main`.
7. Before doing the destructive real reset on Tower, verify current reset tooling/CI and run the dry-run plan first.
