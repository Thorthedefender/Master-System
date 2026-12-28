# PR36 workstream 10 — Unattended completion and release gates

**Status: implementation and verification harnesses submitted. Release NOT accepted.** The final transaction requires actual owner sign-off, not a generated statement.

## Technical pipeline boundary

The opt-in coordinator uses an exact versioned manifest grant, independent per-stage credentials, explicit item/source checksum, component revision attestation, stage ordering and a durable per-source reservation/checkpoint. The same bearer must be separately authorized for each selected stage and principal. The coordinator never stores the manifest payload or bearer credentials. The current grants are rechecked before every stage and completed prerequisites are revalidated before later work; separate adapter transactions still leave a check/use interval, not a globally atomic multi-service transaction.

| Stage | Input | Completed evidence | Held / terminal boundary |
|---|---|---|---|
| Artifact | Authorized bounded original bytes | Exact SHA-256 receipt | Missing/mismatched bytes; no native parser invoked |
| Entity | Explicit technical entity registration | Current confirmed scoped entity | Explicit identity review required; person enrollment not automated |
| Link | Exact declared technical reference | Visible authorized graph assertion | Unsupported/conflicting/withdrawn evidence |
| Relational | Independently destination-granted occurrence | Current accepted scoped candidate | Review required; native memory not written |
| Semantic | Exact structured source | All current extracted units explicitly accepted and supported | Unsupported/protected/ambiguous/review-held source |
| Learning | Exact technical observation/evidence | Current eligible reviewed lesson | Confidence/impact or protected review hold |
| Handoff | Exact existing internal event, matching item correlation | Authorized consumer checkpoint | Gap, unavailable receipt, scope or review hold; no external delivery claim |

The runner is disabled until explicitly invoked. One active/paused/held run per project/principal; distinct manifests cannot overlap within that scope. Cadence 5–3600 seconds, up to 50 items/100 steps, 10 steps per tick, bounded source bytes, 128 MiB minimum free disk and available-memory reserves, CPU-only mode. The local worker configures Linux address-space and CPU-time limits; it does not enforce CPU-share quotas or main HTTP-process memory ceilings. Host cgroup v2 memory is checked where available. Runtime component revision is an operator-provisioned environment attestation, not a cryptographic running-image measurement. Failed preflight and insufficient capacity stop progress. Stage holds block dependants but independent ready items may advance. Pause/cancel stop new reservations; a running adapter may finish and commit its receipt.

Transient busy/locked or injected network errors use bounded attempts and backoff. Restart or process kill with a running reservation requires operator-confirmed quiescence and a preview-bound recovery; the worker never steals a timed-out reservation. Recovery replays exact idempotent adapter operations, not arbitrary external effects. Owner review is separate from the worker, and protected candidates never auto-approve. Historical completion receipts do not certify that authorization remains valid today. No native ingest, external handoff, runtime deployment, or cross-service effect has been enabled by the coordinator.

## Operational verification commands

Use only on an explicitly owner-authorized isolated checkout/copies. No commands below were executed as part of the implementation submission.

```sh
python -m unittest discover -s tests -p 'test_pr36_*.py'
python -m scripts.bench_pr36_technical_pipeline --seconds 30
python -m scripts.bench_pr36_technical_pipeline --seconds 43200 --max-cycles 10000
python -m ops.maintenance.msc_pr36_host_preflight baseline /authorized/learning-copy.sqlite3 /authorized/fabric-copy.sqlite3
python -m ops.maintenance.msc_pr36_host_preflight preflight /authorized/preflight.json
python -m ops.maintenance.msc_pr36_host_preflight restore-drill /authorized/backup.sqlite3 VERIFIED_SHA256 /isolated/new-restore.sqlite3
```

Preflight spec contains explicit database roles, database and standalone backup paths, expected backup SHA-256, explicit candidate and rollback immutable local image IDs, disk path and minimum disk/memory bytes. It inspects local images without pulling or running them and refuses a backup with sidecars. The restore drill writes only a newly created isolated target and verifies exact checksum and SQLite quick/foreign-key checks. Neither tool authorizes deployment or certifies rollback write compatibility.

Optional local worker: set exact `MSC_TECHNICAL_RUN_GRANTS`, independent stage grants, `MSC_TECHNICAL_RUN_COMPONENT_REVISION` and `MSC_TECHNICAL_RUN_TOKEN` in a protected environment. Supply a local exact manifest and initialized authorized database. Run `python -m scripts.run_pr36_technical_pipeline --database /isolated/state.sqlite3 --manifest /authorized/manifest.json --project fixture --execute --start --once`. Without `--start` it ticks an existing authorized run. Do not install an unattended service until the release gate is satisfied. Do not expose bearer tokens in shell history or logs.

## Controlled host pilot — transaction 498 (blocked)

1. Owner defines exact non-sensitive pilot source scope, maximum work, cadence, expected counts and stop thresholds. No broad source authorization.
2. Capture fresh aggregate baseline, image IDs and component checksums; verify rollback images are locally pinned, and take consistent backups with independent digest verification.
3. Restore to disposable state. Start candidate only in an isolated test environment with no real outbound delivery. Validate all candidate migrations against copies of actual historical databases, and independently test old-version **writes**, not merely startup.
4. Run full regression, fault, concurrency, capacity and 12-hour synthetic soak suites. Compare exact accepted/held/failed counts; prove no duplicate effects and no unapproved protected review.
5. Obtain explicit owner pilot authorization, then execute only bounded canary. Stop on corruption, unexpected access, duplicate effects, reserve breach, migration or rollback failure, unexplained queue growth, or review bypass. Preserve evidence; rollback only with verified compatibility and pinned recovery procedure.
6. Compare fresh before/after metrics, record residual risks, and obtain owner decision. No pilot has been authorized or executed here.

## Release acceptance checklist — transaction 499 (not reviewed)

- [ ] All 500 ledger entries reviewed; partial/open items resolved or explicitly risk-accepted.
- [ ] Full regression suite green, including actual historical database upgrade.
- [ ] Candidate image IDs and rollback image IDs verified on host.
- [ ] Backup integrity and isolated restore demonstrated.
- [ ] Rollback startup and older write compatibility independently tested.
- [ ] Resource limits, queue progression and fault recovery measured.
- [ ] 12-hour synthetic soak completed; no duplicate effects or protected approval bypass.
- [ ] Native producer/consumer and pipeline integrations validated.
- [ ] Fresh host before/after totals, useful yield, backlog, latency and failure counts recorded.
- [ ] Controlled host pilot authorized, executed and reviewed.
- [ ] Owner accepts measured results, residual risks and rollback plan.

## Final stabilization sign-off — transaction 500 (blocked)

| Required evidence | Status |
|---|---|
| Fresh host baseline/after comparison | Not captured |
| Candidate historical DB startup and write compatibility | Not executed |
| Isolated rollback/restore drill | Harness submitted; not executed |
| Full regression and benchmark evidence | Not executed |
| 12-hour synthetic soak | Harness submitted; not executed |
| Native production integration and pilot | Not executed |
| Owner decision | Not provided |

Local Git checkout failed with DNS resolution error. No executable test, actual host baseline, production deployment, manual Actions, merge, completed soak, canary or owner acceptance is claimed. The draft PR must remain unmerged pending the above gates.
