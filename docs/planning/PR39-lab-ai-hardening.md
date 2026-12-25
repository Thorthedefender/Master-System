# PR #39 — Lab AI work and hardening

Status: **Expanded objectives and staged planning (2026-12-25); runtime implementation and acceptance not yet established.**

## Original approved scope

- Lab AI experimentation and research workflows
- Analysis and reasoning behavior
- Integration with fabrics and learned data
- Autonomous task execution
- Failure handling and recovery
- Production hardening

## Dependency and baseline gate

The current PR39 branch starts at the pre-PR36 ancestor `1d5db6a`; wait for accepted PR37 and PR38 foundations before runtime changes. PR37 owns Master-side Lab descriptors and preview/review contracts only; PR39 owns the isolated Lab runtime. No existing route label proves actual Lab workload execution. Keep all work in this existing PR branch. No new PRs, no advancing `main`, no merge/release/deployment authorization, no intentional GitHub Actions trigger or dispatch. Preserve prior source and state. No force-push. All tests must use synthetic/disposable data and isolate external effects.

## Observed source inventory

- `services/ai-lab-future/.gitkeep` is a placeholder, not a running Lab service.
- `docs/architecture/lab-ai-isolation-boundary.md`, `lab-ai-planned-architecture.md`, `master-lab-planning-interface.md` and route contracts `lab-ai-{route,tests-route,results-route,visualizer-route,isolation-rules}.json`, `ai-lab-edge-api-routes.json`.
- PR37 Master boundary in `services/system/msc_master_lab_registry.py`, `msc_master_lab_request.py`, `msc_master_lab_result.py` and corresponding tests; `handoff-lab.js` and Lab UI paths. Revalidate exact accepted runtime source and compatibility.

## Executable objectives

| ID | Objective | Engineering deliverable | Minimum acceptance and failure proof | Status |
|---|---|---|---|---|
| PR39-01 | Lab ownership and capability inventory | Catalog stub/registered/available states, actual code paths, Master/Lab ownership and boundaries. | Static graph plus isolated runtime discovery; placeholder must report unavailable, not certified. | OPEN |
| PR39-02 | Synthetic Lab isolation | Design a separately scoped disposable workspace, identity, data and network boundary; enforce no production access. | Two fixtures prove environment root/tenant separation, reject traversal, symlink escape and real credential/config access. | OPEN |
| PR39-03 | Request ingress contract | Consume exact approved Master request schema/version, source policy, digest, scoped subject and budget; reject unapproved inputs. | Version/target/digest/grant mismatch and expired/replayed request denied; no execution authority inferred from preview. | OPEN |
| PR39-04 | Experiment lifecycle | Persist draft, reviewed, queued, running-in-Lab, held, completed, failed/cancelled and unknown outcome with durable receipts. | Duplicate request produces one run identity; interrupted restart retains evidence and never restarts uncertain external effect. | OPEN |
| PR39-05 | Deterministic experiment engine | Provide bounded local synthetic scenario execution, seeded reproducibility and explicit fixture-only adapters. | Same seed and inputs yield reproducible result and provenance; unsupported capability unavailable, never simulated success for missing native adapter. | OPEN |
| PR39-06 | Evidence and reasoning | Record assumptions, observed data, competing hypotheses, uncertainty and limitations; treat model output as untrusted. | Contradictory/withheld evidence remains unresolved; unverified result cannot become fact or execution grant. | OPEN |
| PR39-07 | Scoped fabric/learning access | Read only explicitly authorized and versioned synthetic metadata/evidence through owner-defined interface; keep training data out by default. | Wrong scope/source revision, withdrawn evidence, and missing grant deny; no global database access or automatic learning writeback. | OPEN |
| PR39-08 | Autonomy policy and budget | Develop bounded Lab-only scheduling, resource caps, pauses, deadlines, operator stop and cancellation. | Fault injection for cap exceedance, expired authorization, cancellation and simultaneous requests; no unauthorized network or native action. | OPEN |
| PR39-09 | Result export and review | Return versioned evidence bundle with exact input/source/seed/measurement status and redacted output. | Wrong input pin, duplicate fields, malformed/oversize result and cross-run substitution deny. Master review does not automatically apply result. | OPEN |
| PR39-10 | Handoff and rollback | Design reviewed artifact/result transfer to Master through narrow contracts, with reject/revoke controls and no shared mutable state. | Results quarantined until owner review; rejected or stale result cannot influence active Master; no automatic deployment. | OPEN |
| PR39-11 | Lab UI truthfulness | Expose run status, budget, fixture source, result confidence, cancellation and unavailability on native/web Lab surface. | Actual endpoint-backed state, stale/error/expired session and accessibility; test no live effect from placeholder controls. | OPEN |
| PR39-12 | Observability and reconciliation | Add bounded health, queue state, stage receipts, redacted logs and pending outcome diagnostics for authorized users. | Network, process and storage failure fixtures yield typed holds and exact stage history; no hidden retries or secrets. | OPEN |
| PR39-13 | Upgrade and restart gates | Test identity/migration compatibility and cold/restart/rollback of disposable Lab runtime and handoff protocol. | Prior fixtures/data survive valid upgrade; failed migration preserves baseline; wrong version cannot start. | OPEN |
| PR39-14 | Lab acceptance | Exercise Master→Lab request→synthetic completed result→reviewed handoff on isolated local services. | Exact artifacts and tests; provider/live infrastructure, code self-modification, physical target, release and external execution all separately gated. | OPEN |

## Execution and evidence rules

- Start with a verified accepted upstream baseline and source inventory. Retain exact branch/commit/tree and each declared test entrypoint; identify any mismatch as a blocker rather than overwriting branch history.
- Work in small cohesive implementation commits in this existing PR. Use local unit, integration and fault tests first; include positive, denial, interrupted/retry and recovery cases. All planned items are OPEN; an implementation submission is not formal product or host acceptance.
- For each item record source/receipt pins, changed paths, actual local command and result, unresolved scope, impact, rollback and owner decision required if any. No placeholders marked complete. Update the existing status table only with evidence.
- Separate actual physical/live-system acceptance and deployment. Never dispatch or knowingly trigger GitHub Actions absent separate approval; do not change workflow triggers as a workaround. Any destructive, real-data, external communication, financial, production, or release-affecting action needs independent explicit authorization.
