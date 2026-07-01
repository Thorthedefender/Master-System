# v015-p0-s3 Not-Allowed Work

Status: ready for Thor review

Owner approval recorded: APPROVED: v015-p0-s2

Current slice: v015-p0-s3

Next owner-gated slice: v015-p0-s4 - Map affected files/routes/docs

## Purpose

This slice defines work that is explicitly not allowed before future v015 mapping/build slices continue.

It is static governance, evidence, UI, roadmap, manifest, and checker-alignment work only.

No scaffold/build increment starts here.

## Not-Allowed Work Items

1. No release publish, release package build, release artifact upload, deployment, push, or git tag is allowed in v015-p0-s3.
2. No runtime server, API listener, API route, route handler, websocket, webhook, queue worker, scheduler, or background job is allowed in v015-p0-s3.
3. No command runner, shell runner, script runner, automation runner, repair runner, rollback runner, rescue runner, or auto-fix runner is allowed in v015-p0-s3.
4. No live checker runner, UI-triggered checker, browser smoke runner, runtime smoke runner, or automatic acceptance runner is allowed in v015-p0-s3.
5. No live data connection, external network integration, production data connection, customer data connection, vendor data connection, supplier data connection, or payment data connection is allowed in v015-p0-s3.
6. No database, schema write, migration, seed write, cache write, runtime log writer, runtime file writer, or runtime file rewrite is allowed in v015-p0-s3.
7. No credentials, secrets, tokens, private keys, payment credentials, account passwords, or private operational data are requested, stored, embedded, or handled in v015-p0-s3.
8. No Master AI, Lab AI, local model, approval queue, autonomous agent, or AI-assisted operational action is allowed to take live action in v015-p0-s3.
9. No worker/customer/vendor/supplier/outside-user operational control is enabled in v015-p0-s3.
10. No scaffold/build increment starts in v015-p0-s3; this slice defines not-allowed work only.
11. No new app feature, data workflow, operational workflow, live dashboard behavior, or platform control behavior is built in v015-p0-s3.
12. No external service dependency, cloud service setup, email/SMS/push notification integration, device integration, or monitoring integration is added in v015-p0-s3.
13. No security boundary is weakened, bypassed, or converted into an enabled control in v015-p0-s3.
14. No visual button, link, card, or panel is allowed to imply a live action is available unless it is clearly static/read-only/not live.
15. No future slice is allowed to start automatically from checker success; owner approval remains mandatory.
16. No full cumulative smoke audit becomes the default per-slice gate; normal checks remain short active-slice validation.
17. No roadmap text, manifest text, smoke result, or evidence file may be treated as release authorization.
18. No work outside the v015-p0-s3 scope is included in this patch.

## Not-Allowed Categories

- release/deployment/source-control actions
- runtime server/API/listener/handler actions
- command/shell/script/automation runners
- live checker/UI-triggered checker/runtime smoke runners
- live data/external network/production integration
- database/schema/cache/runtime write paths
- credential/secret/token/private-data handling
- AI/autonomous/live operational action
- outside-user operational controls
- future-slice auto-start or release authorization by checks alone
- full cumulative audit as the default per-slice gate
- scope creep beyond v015-p0-s3

## Checker Decision

Normal v015-p0-s3 check uses the fast active-slice checker.

Full cumulative audit is retained for intentional deep review only.

Passing checks alone does not approve v015-p0-s3.

Thor must approve with: APPROVED: v015-p0-s3.

## Next Locked Candidate

v015-p0-s4 - Map affected files/routes/docs

v015-p0-s4 does not begin automatically.
