# v014-p0-s6 - Master Home PASS/FAIL Output Cleanup Rules

Status: ready for Thor review

Previous owner-approved slice: v014-p0-s5

Current review slice: v014-p0-s6 - Define PASS/FAIL output cleanup rules

Next owner-gated slice: v014-p0-s7 - Owner smoke-scope gate

Mode: static-v014-p0-pass-fail-output-cleanup-rules-no-runtime

This slice continues the v014 smoke-check and acceptance-evidence polish track. It defines the PASS/FAIL output cleanup rules that later v014 checker-update slices should use to make checker output easier to read without weakening evidence or owner gates.

The rules are planning evidence only. This slice does not rewrite checker output behavior, parse logs from the browser, start a server, add a route, add JavaScript, or approve work automatically.

## Defined PASS/FAIL output cleanup rules

- Emit exactly one final RESULT line: `RESULT: PASS` or `RESULT: FAIL (N issue(s))`.
- Keep PASS lines short and deterministic so repeated smoke runs are easy to compare.
- Group FAIL lines by file or check family before any long explanatory text in future formatter work.
- Use repository-relative paths, not machine-specific absolute paths, in owner-facing output.
- Preserve Windows command examples because Thor runs the repo from Windows.
- Do not hide failures behind warnings; missing required evidence must remain FAIL.
- Do not count owner visual inspection as automated PASS.
- Print the active slice, last approved slice, and next owner-gated slice once near the top.
- Remove stale duplicate current-slice expectations during later checker-update work.
- Avoid contradictory current/next slice wording in README and full-roadmap output expectations.
- Keep JSON parse failures explicit and separate from missing-text failures.
- Keep no-runtime boundary failures explicit when an unexpected route/server/API/automation marker appears.
- Keep manifest-location failures explicit: slice manifests stay under `Manifest json/` unless Thor approves otherwise.
- Keep root-level slice manifest absence checks visible.
- Keep release/deploy/push/tag checks separate so a false positive does not mask another boundary.
- Do not auto-rewrite docs or run cleanup from a browser panel.
- Do not convert checker cleanup rules into automatic acceptance.
- Document any future cleanup implementation as a later owner-gated slice before changing checker behavior.

## Boundary

- No live checker runner is built.
- No UI-triggered checker is built.
- No checker output formatter implementation is built.
- No parser rewrite is built.
- No roadmap parser is built.
- No route crawler is built.
- No automated acceptance is built.
- No evidence database is built.
- No Dev Dashboard runtime is built.
- No runtime dashboard behavior is built.
- No localhost route is built.
- No runtime router is built.
- No runtime server is built.
- No API listener is built.
- No API route is added.
- No JavaScript behavior is added.
- No enabled controls are added.
- No command runner is added.
- No live data is connected.
- No automation is enabled.
- No release is published.
- No deployment is performed.
- No GitHub push is performed.
- No Git tag is created.

Owner approval required: APPROVED: v014-p0-s6.
