# v015-p0-s8 Smoke

Status: ready for Thor review

Normal short command:

```cmd
.\scripts\master_system_v015_p0_s8_check.cmd
```

Expected:

```text
RESULT: PASS
```

The command uses active-slice validation and does not run the full cumulative audit by default.

## Smoke Checks Covered

- Validate full-roadmap.json is valid JSON and identifies v015-p0-s8 as the active slice.
- Validate last_approved_slice records v015-p0-s7.
- Validate next_slice remains v015-p0-s9 - Fix any FAIL results.
- Validate the v015-p0-s8 smoke/acceptance docs exist.
- Validate the v015-p0-s8 descriptor JSON exists and parses.
- Validate the patch manifest exists under Manifest json.
- Validate the changed-files manifest exists under CLEANUP.
- Validate README.md shows the current slice and next planned slice.
- Validate full-roadmap.md shows the current slice and next owner-gated slice.
- Validate /master contains the static smoke/acceptance checks panel.
- Validate the normal checker remains the short active-slice checker.
- Validate full cumulative smoke audit remains optional deep review only.
- Validate release/deploy/push/tag flags remain false.
- Validate runtime, API, command, automation, live-data, database, network, credential, and runner flags remain false.

Optional deep audit:

```cmd
.\scripts\master_system_smoke_check.cmd
```

The optional deep audit is intentionally not the normal per-slice gate.
