"""Read-only distinctions between updater records and actual runtime observations."""
from __future__ import annotations

from datetime import datetime
import re

SCHEMA="MSC-DEPLOYMENT-OBSERVATION-1.0"
_SHA=re.compile(r"[0-9a-f]{40}")
_CHECKER_STATES=frozenset(("CURRENT","UPDATE_AVAILABLE","ERROR","DIVERGED","BLOCKED_DIRTY"))
_DEPLOY_STATES=frozenset(("DEPLOYED","HEALTHY","ROLLED_BACK","ROLLBACK_UNHEALTHY","FAILED","ERROR","DEPLOYING"))


def _sha(value):
    return value if type(value) is str and _SHA.fullmatch(value) else None


def _state(value,known):
    return value if type(value) is str and value in known else "unknown"


def _timestamp(value):
    if type(value) is not str or len(value)>64:
        return None
    try:
        parsed=datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.isoformat() if parsed.tzinfo is not None else None


def deployment_observation(checker, deployment):
    """Report only the fixed typed fields of the existing two local records.

    An updater checkout or historic deploy receipt isn't an actual container
    inspection, a live health observation, or an approval grant.
    """
    checker=checker if type(checker) is dict else {}
    deployment=deployment if type(deployment) is dict else {}
    approved=_sha(checker.get("approved_sha"))
    checkout=_sha(checker.get("local_sha"))
    recorded=_sha(deployment.get("deployed_sha"))
    attempt=_sha(deployment.get("attempted_sha"))
    rollback=_sha(deployment.get("rollback_sha"))
    return {"schema":SCHEMA,
            "checkout_revision":checkout,"approved_target_revision":approved,
            "recorded_deployed_revision":recorded,"attempted_revision":attempt,
            "recorded_rollback_revision":rollback,
            "checker_state":_state(checker.get("status"),_CHECKER_STATES),
            "recorded_deployment_state":_state(deployment.get("status"),_DEPLOY_STATES),
            "checker_recorded_at":_timestamp(checker.get("checked_at_utc")),
            "deployment_recorded_at":_timestamp(deployment.get("deployed_at_utc")),
            "recorded_target_alignment":("record_matches_target" if recorded==approved else "record_differs_from_target")
                if recorded is not None and approved is not None else "unknown",
            "actual_running_revision":None,"actual_running_image":None,
            "live_readiness":"unknown","actual_runtime_verified":False,
            "grants_authority":False}
