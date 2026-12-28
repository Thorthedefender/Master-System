"""Manual disaster-recovery decision rehearsal; never plans or executes mutations."""
from __future__ import annotations

import argparse
import json
from types import MappingProxyType


SCHEMA = "MSC-RECOVERY-TABLETOP-1.0"
# Fixed ordered paper-review gates. Evidence terms refer only to the
# hypothetical tabletop, not actual host evidence or executable authority.
GATES = MappingProxyType({
    "preflight": "Preserve the affected scope and obtain independent owner review.",
    "backup": "Preserve originals; review complete backup inventory and integrity.",
    "isolated_target": "Reject any active, existing or ambiguous restore destination.",
    "restore_parity": "Retain the isolated copy; review original IDs, schema and integrity.",
    "health_continuity": "Keep service acceptance held until separately reviewed health and continuity.",
    "rollback_compatibility": "Preserve the previous known-good state; review rollback-write limits separately.",
    "owner_acceptance": "Refer exact findings to the owner for a separate decision.",
})
VALUES = frozenset({"pass", "fail", "unknown"})


def review_tabletop(observations):
    """Project an explicitly hypothetical checklist into the first held gate."""
    if (type(observations) is not dict or observations.keys() - GATES.keys()
            or any(type(value) is not str or value not in VALUES for value in observations.values())):
        raise ValueError("invalid_tabletop_observations")
    rows = []
    held = None
    for gate, response in GATES.items():
        observation = observations.get(gate, "unknown")
        if held is not None:
            status = "not_reached"
        elif observation == "pass":
            status = "hypothetical_pass"
        else:
            status = "held"
            held = gate
        rows.append({"gate": gate, "observation": observation, "status": status,
                     "review_instruction": response})
    return {"schema": SCHEMA, "evidence_class": "synthetic_tabletop",
            "status": "tabletop_complete" if held is None else "tabletop_held",
            "first_held_gate": held, "gates": rows,
            "actual_backup_verified": False, "actual_restore_verified": False,
            "live_health_verified": False, "rollback_write_verified": False,
            "operation_authorized": False, "promotion_supported": False,
            "owner_acceptance_verified": False}


def scenario_matrix():
    base = dict.fromkeys(GATES, "pass")
    scenarios = [{"scenario": "all_hypothetical_pass", **review_tabletop(base)}]
    for gate in GATES:
        for observation in ("fail", "unknown"):
            scenarios.append({"scenario": gate + "_" + observation,
                              **review_tabletop({**base, gate: observation})})
    return {"schema": SCHEMA, "scenario_count": len(scenarios), "scenarios": scenarios,
            "actual_host_checked": False, "operation_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)  # No real inputs, paths, or operation selectors.
    print(json.dumps(scenario_matrix(), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
