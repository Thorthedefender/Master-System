# v014-p1-s2 - Master Home Route Existence Checks Implementation

Status: ready for Thor review

Previous owner-approved slice: v014-p1-s1

Current review slice: v014-p1-s2 - Add route existence checks

Next owner-gated slice: v014-p1-s3 - Add required text checks

Mode: static-v014-p1-route-existence-checks-implemented-no-runtime

This slice continues v014 Phase 1 smoke-check updates. It turns the v014-p0-s2 route/file existence planning list into static repository `CheckPath` assertions in the aggregate smoke checker and the v0.1 checker.

These checks verify files exist. They do not crawl routes, run a browser, start localhost, parse route contract JSON validity, add a server route, add an API, or automate acceptance.

## Implemented static route HTML CheckPath targets

- `apps/master-system/web/routes/master/ai/approval-gate/index.html`
- `apps/master-system/web/routes/master/ai/index.html`
- `apps/master-system/web/routes/master/ai/memory/index.html`
- `apps/master-system/web/routes/master/ai/proposals/index.html`
- `apps/master-system/web/routes/master/ai/review-queue/index.html`
- `apps/master-system/web/routes/master/apps/index.html`
- `apps/master-system/web/routes/master/audit/index.html`
- `apps/master-system/web/routes/master/backups/index.html`
- `apps/master-system/web/routes/master/control/index.html`
- `apps/master-system/web/routes/master/dashboard/index.html`
- `apps/master-system/web/routes/master/dev/blockers/index.html`
- `apps/master-system/web/routes/master/dev/bugs/index.html`
- `apps/master-system/web/routes/master/dev/cycles/index.html`
- `apps/master-system/web/routes/master/dev/deferred/index.html`
- `apps/master-system/web/routes/master/dev/evidence/index.html`
- `apps/master-system/web/routes/master/dev/focus/index.html`
- `apps/master-system/web/routes/master/dev/index.html`
- `apps/master-system/web/routes/master/dev/modules/index.html`
- `apps/master-system/web/routes/master/dev/prompts/index.html`
- `apps/master-system/web/routes/master/environments/index.html`
- `apps/master-system/web/routes/master/index.html`
- `apps/master-system/web/routes/master/lab/index.html`
- `apps/master-system/web/routes/master/lab/results/index.html`
- `apps/master-system/web/routes/master/lab/tests/index.html`
- `apps/master-system/web/routes/master/lab/visualizer/index.html`
- `apps/master-system/web/routes/master/local-model/index.html`
- `apps/master-system/web/routes/master/migrations/index.html`
- `apps/master-system/web/routes/master/releases/index.html`
- `apps/master-system/web/routes/master/restores/index.html`
- `apps/master-system/web/routes/master/settings/index.html`
- `apps/master-system/web/routes/master/updates/index.html`

## Implemented route contract CheckPath targets

- `apps/master-system/route-contracts/ai-approval-gate-route.json`
- `apps/master-system/route-contracts/ai-handoff-boundary.json`
- `apps/master-system/route-contracts/ai-lab-edge-api-routes.json`
- `apps/master-system/route-contracts/ai-review-queue-route.json`
- `apps/master-system/route-contracts/apps-route.json`
- `apps/master-system/route-contracts/audit-route.json`
- `apps/master-system/route-contracts/backups-route.json`
- `apps/master-system/route-contracts/blockers-route.json`
- `apps/master-system/route-contracts/bugs-route.json`
- `apps/master-system/route-contracts/control-route.json`
- `apps/master-system/route-contracts/cycles-route.json`
- `apps/master-system/route-contracts/dashboard-route.json`
- `apps/master-system/route-contracts/deferred-route.json`
- `apps/master-system/route-contracts/dev-console-api-routes.json`
- `apps/master-system/route-contracts/dev-route.json`
- `apps/master-system/route-contracts/do-not-touch-yet-structure.json`
- `apps/master-system/route-contracts/environments-route.json`
- `apps/master-system/route-contracts/evidence-route.json`
- `apps/master-system/route-contracts/focus-route.json`
- `apps/master-system/route-contracts/health-api-route.json`
- `apps/master-system/route-contracts/lab-ai-isolation-rules.json`
- `apps/master-system/route-contracts/lab-ai-results-route.json`
- `apps/master-system/route-contracts/lab-ai-route.json`
- `apps/master-system/route-contracts/lab-ai-tests-route.json`
- `apps/master-system/route-contracts/lab-ai-visualizer-route.json`
- `apps/master-system/route-contracts/local-model-boundary-route.json`
- `apps/master-system/route-contracts/master-ai-memory-route.json`
- `apps/master-system/route-contracts/master-ai-proposals-route.json`
- `apps/master-system/route-contracts/master-ai-route.json`
- `apps/master-system/route-contracts/master-ai-safety-rules.json`
- `apps/master-system/route-contracts/master-console-api-routes.json`
- `apps/master-system/route-contracts/master-route.json`
- `apps/master-system/route-contracts/master-status-api-route.json`
- `apps/master-system/route-contracts/migrations-route.json`
- `apps/master-system/route-contracts/modules-route.json`
- `apps/master-system/route-contracts/private-access-policy.json`
- `apps/master-system/route-contracts/prompts-route.json`
- `apps/master-system/route-contracts/push-updates-policy.json`
- `apps/master-system/route-contracts/releases-route.json`
- `apps/master-system/route-contracts/restores-route.json`
- `apps/master-system/route-contracts/settings-route.json`
- `apps/master-system/route-contracts/updates-route.json`

## Implementation summary

- Route/file existence checks implemented in aggregate smoke checker: true.
- Route/file existence checks implemented in v0.1 checker: true.
- Static route HTML target count: 31.
- Route contract target count: 42.
- Total route/file target count: 73.
- Source planning list: docs/ui/v014-p0-s2-master-home-route-file-existence-checks.md.

## Boundary

- No live checker runner is built.
- No UI-triggered checker is built.
- No automated acceptance is built.
- No route crawler is built.
- No JSON validity parser is built.
- No filesystem watcher is built.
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

Owner approval required: APPROVED: v014-p1-s2.
