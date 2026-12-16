# Workstream 04 — Authorized identity enrollment

Implementation checkpoint for 151–200. **Acceptance pending.**

The enrollment extension is distinct from legacy canonical Human Identity profiles. It supports explicit source grants, minimal candidate records, scoped confirmation, explicit associations, same-attested-subject reference corrections, withdrawal, scoped minimization, and bounded imports. A provisioned grant is an attestation, not independent verification of actual consent. No historical name matching, covert identification, or inference of personal attributes is authorized.

| Metric | Fresh baseline | Fresh after |
|---|---|---|
| Scoped candidate/confirmed counts | Not measured | Not measured |
| Authorized current references / held references | Not measured | Not measured |
| Integrity and legacy migration findings | Not measured | Not measured |
| Import/page latency | Not measured | Not measured |

Before acceptance: run synthetic suites, verify two startup cycles on an authorized database copy, check integrity and legacy records, verify strict scoped access including malformed requests, exercise revocation and unavailable service behavior, measure synthetic benchmark, configure grants using actual consent and obtain owner approval. Legacy profile authorization migration and native downstream reference integration remain open; historical data must not be automatically linked. Scoped minimization is not deletion of source files, legacy records or backups.

Commands (not executed):

- `python -m unittest discover -s tests -p 'test_pr36_identity*.py'`
- `python ops/maintenance/msc_identity_enrollment_load.py --rows 1000`
- `python ops/maintenance/msc_identity_enrollment_audit.py /path/to/authorized/identity.sqlite3`

No live enrollment, source corpus processing, deployment or formal acceptance performed.
