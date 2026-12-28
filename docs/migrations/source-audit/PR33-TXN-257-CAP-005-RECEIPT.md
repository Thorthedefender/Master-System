# PR33 Transaction 257 — LT-AUDIT-MIG-005 / CAP-005 contextual rerun

**Disposition:** IMPLEMENTED_GUARDED_CONTEXTUAL_RERUN / PRIVATE_SOURCE_PARITY_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** C08, Volume 01 CMD-006 and Volume 02 CAP-005/CO-006.

CAP-005 implements "run that back again" as a distinct, explicitly confirmed native simulator command. The exact POST route \`/api/relational/simulator/naughty-test/rerun\` accepts only \`command\`, \`relation_id\`, \`request_id\` and literal \`confirm_execute: true\` under the existing relational mutation role policy. It is not a general natural-language router.

Prior context must be the relation-scoped most recent CAP-202 one-million-draw production receipt and its CAP-208 verified simulator-visible zero-mutation receipt. The native verifiers are checked, not merely source status flags. Missing context returns \`CONTEXT_REQUIRED\`; invalid/expired/cross-relation context returns \`CONTEXT_UNVERIFIED\`, with no simulation. An append-only native SQLite per-relation, per-request binding pins predecessor receipt IDs for retries; a subsequent rerun cannot silently bind the same request to a newer result. Receipt lookup is bounded to 500 entries and failure is explicit, not source-truth inference.

The rerun delegates to existing CAP-004 with a new stable \`cap005-\` idempotency namespace: CAP-200 resolves the **current promoted compatible** dependencies, CAP-202 owns exactly 1,000,000 production draws and CAP-208 validates its scoped zero-mutation receipt. It neither reuses old profiles or seeds nor upgrades old derived results into evidence. Response includes both predecessor receipt references and new native command receipts. All results remain TIER3 / MODEL-DERIVED and cannot promote source, counterpart outcomes, formal wall, gate, consent or calibration.

Implementation: \`services/system/msc_contextual_simulator_rerun.py\`; mocked/nonexecuting boundary tests \`tests/test_contextual_simulator_rerun.py\` (12 methods); relational route contract v1.204.0. No GitHub Actions launched in this transaction; no native execution/test evidence is claimed.

Unverified: private-source C08 cumulative parity, actual on-host native million-run and readback, completeness of reporting, concurrent context freshness, separately authenticated owner acceptance and full post-repair 00–255 validation. Independent CAP-224 trajectory JavaScript issue remains open.

**Next:** 258 — LT-AUDIT-MIG-006 — Available historical wall command. One transaction per Continue.
