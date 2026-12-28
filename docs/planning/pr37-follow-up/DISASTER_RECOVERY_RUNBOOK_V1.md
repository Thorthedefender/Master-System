# MSC disaster recovery runbook v1 — PR37-387

**Owner review required.** Applies only to manual decision review; this is not
approval to invoke, schedule, deploy or operate any real recovery. Do not
start a restore, delete an original, change permissions or select an active
destination from this runbook. Existing separately approved operating procedure
and exact current evidence are prerequisites to any real action. Synthetic local
evidence is not acceptance for Tower or any other host.

## Ordered review, hold by default

Track the first failed or unknown gate and its exact review evidence. Later
items are not reached until that gate has been separately resolved. Preserve
the incident record, existing known-good state and all originals. Do not
interpret a missing result as pass, nor change a gate to pass to get unstuck.

### preflight
Preserve the affected scope and obtain independent owner review.
Before considering a real change, identify the independently reviewed revision,
affected/untouched scope and existing owner-approved procedures, known-good
state, current incident evidence, and any unresolved effects. If scope,
authority, dependency or current evidence is missing or conflicting, hold
the entire recovery decision. No action is authorized by the checklist.

### backup
Preserve originals; review complete backup inventory and integrity.
Require accepted destination and independently reviewed identity, required
store inventory, manifest and integrity results for the actual backup.
A nonexistent, incomplete or mismatched store, uncertain hash or failed
integrity result holds the decision. Do not substitute a synthetic archive
or success timestamp for actual verified backup evidence.

### isolated_target
Reject any active, existing or ambiguous restore destination.
Require separate review of an isolated, unused destination, its scope,
capacity and existing-data preservation. A target colliding with an active
or preexisting store or with unknown scope remains held; never overwrite or
clear it. Actual target selection and use are separately owner-authorized.

### restore_parity
Retain the isolated copy; review original IDs, schema and integrity.
Require separately reviewed restoration results for the exact approved
backup and isolated target: original IDs/counts, schema, integrity, scoped
invariants and evidence that originals were untouched. If any continuity
or integrity fact is missing or fails, retain evidence and stop; do not
promote. A copy existing is not proof of restored data.

### health_continuity
Keep service acceptance held until separately reviewed health and continuity.
Require actual revision and independently reviewed readiness, service
dependencies, data continuity and unresolved effects for the intended scope.
Unknown, stale, failed or partial health evidence holds. Never substitute
process alive, fixture pass or an earlier deployment's health for this proof.

### rollback_compatibility
Preserve the previous known-good state; review rollback-write limits separately.
Require verified rollback evidence appropriate to the candidate, prior
known-good state and data compatibility. Startup compatibility alone does
not establish rollback-write safety. If rollback cannot be proven, stop the
promotion decision and preserve both states. Actual rollback, activation or
destructive repair requires separate current owner approval.

### owner_acceptance
Refer exact findings to the owner for a separate decision.
Present the exact evidence, remaining limitations, and any proposed actual
operation for independent owner review. A tabletop result is not approval,
and neither a green local test nor a reviewer checklist confers authority.
Record the separately obtained owner decision against exact evidence; this
runbook never authorizes a change.

## Local disposable tabletop witness

Run `python -m services.backups.msc_recovery_tabletop`. The command accepts
no paths or actual operational inputs, sends no requests and starts no
services. It exercises all seven decision points with fail and unknown
observations plus the all-hypothetical-pass case. Later gates remain
not reached after a hold, and even the all-pass scenario cannot attest
a host, perform a restore or authorize promotion.

Existing local independent synthetic tools are supplemental evidence,
not a substitute for the actual owner-reviewed stage: the manual
`python -m services.backups.msc_fixture_restore_drill` creates and restores
only its own disposable fixture; the manual
`python -m services.system.msc_migration_restart_fixture` exercises
transaction abort/reopen only, not process death.
