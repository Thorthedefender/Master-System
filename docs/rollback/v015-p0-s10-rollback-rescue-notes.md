# v015-p0-s10 - Rollback/Rescue Notes

Status: ready for Thor review  
Last approved slice: v015-p0-s9  
Next owner-gated slice: v015-p0-s11 - Update roadmap/manifests  
Expected normal result: RESULT: PASS

## Purpose

This slice adds rollback and rescue guidance as static documentation/evidence only. It does not build a rollback runner, rescue runner, command runner, shell runner, runtime route, server, API, automation, live data connection, database, network integration, credential flow, release, deploy, push, tag, live checker runner, UI-triggered checker, automatic recovery, or owner-gate bypass.

## Rollback Notes

- Use the latest approved full repository zip as the safest restore baseline before applying any new patch.
- Keep the immediately previous full repo zip until the current slice is locally checked and owner approved.
- When a patch fails, stop forward progress and keep the next slice locked.
- Restore by replacing the working tree from the last known-good full repo zip when the failure cannot be fixed safely in-place.
- Do not run rollback actions from the static /master page.
- Do not create a rollback command runner in this slice.
- Do not delete historical patch zips until a newer full repo zip is verified.
- Record the failed command output in chat or evidence before producing a fix patch.
- Treat owner approval as the only gate that advances the roadmap.
- Keep full cumulative audit optional unless Thor intentionally requests deep review.
- Use active-slice checks as the normal short validation path.
- Preserve v0.1 lock and static-only boundaries during rollback planning.

## Rescue Notes

- If the working tree becomes confusing, unpack the latest full repo zip into a clean folder and run the active-slice check there.
- If only one checker needle fails, patch the checker or evidence text directly and rerun the same slice before advancing.
- If JSON is invalid, repair full-roadmap.json or manifest JSON before touching UI docs.
- If /master looks visually wrong, compare against the previous-index snapshot saved for the slice.
- If a patch applies partly, do not proceed to the next slice until the normal checker returns RESULT: PASS.
- If the repo path or PowerShell shell is wrong, rerun from the repository root before assuming the patch is bad.
- If the quick checker becomes slow again, restore the active-slice-only checker pattern.
- If a live behavior accidentally appears, remove it and record the boundary repair before continuing.
- If release/deploy/push/tag text appears to authorize action, rewrite it as documentation-only evidence.
- If a slice needs a fix patch, do not mark the next slice current until the fixed current slice passes locally.

## Verification Notes

- Normal check command is scripts/master_system_v015_p0_s10_check.cmd.
- Expected normal result is RESULT: PASS.
- Active-slice validation remains the default per-slice gate.
- Full cumulative smoke audit remains optional deep review only.
- Passing checks alone does not approve v015-p0-s11.
- v015-p0-s11 remains locked until Thor explicitly approves v015-p0-s10.
- Rollback/rescue guidance is documentation and evidence only.
- No executable rollback or rescue path is added.

## Not Started

- rollback runner or rescue runner
- command runner or shell runner
- runtime route, server, API, or route handler
- automation, scheduler, worker, or queue
- live data, operational control, or external network integration
- database, migration, schema write, seed write, or cache write
- credential, secret, token, or private key handling
- release publish, deploy, push, or tag
- live checker runner or UI-triggered checker
- automatic recovery, automatic rollback, or automatic rescue
- browser automation or acceptance auto-approval
- owner-gate bypass or future-slice auto-start

## Boundary

rollback and rescue notes only; no rollback runner, rescue runner, command runner, shell runner, runtime route, server, API, automation, live data, database, network integration, credential handling, release publish, deploy, push, tag, live checker runner, UI-triggered checker, automatic recovery, or owner-gate bypass.
