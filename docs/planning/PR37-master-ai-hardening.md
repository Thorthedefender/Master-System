# PR #37 — Master AI work and hardening

**Expanded planning only — do not implement until explicitly directed.**

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

## Preserved original scope

- Core Master AI reasoning and orchestration
- Autonomy and decision flow
- Tool and fabric coordination
- Reliability and failure recovery
- Approval boundaries and guardrails
- Performance and hardening under real MSC workloads

## Expanded scope

500 major fixes and upgrades across ten workstreams of 50, plus Transaction 00. [Master ledger and detailed workstream plans](pr37/README.md).

Transaction 00 synchronized with deployed PR36 main `59ccc9bd2dc95b047fd9920a02eaf55dd5d77861` via `d88ac75f35e6ea71c760b5cbe372b9f4e877e138`. All 500 numbered transactions remain OPEN. No code implementation, live measurements or acceptance implied.

## Heavy engineering scope

Each of the 500 transactions is now an individualized engineering package with repair investigation, major upgrade deliverable, adverse scenario and original acceptance criterion. See the ten detailed plans linked from the master ledger. Implementation remains unstarted; no defects or acceptance are assumed.
