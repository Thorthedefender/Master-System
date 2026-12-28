"""PR37-387 manual versioned runbook decision-point witness."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest

from services.backups.msc_recovery_tabletop import GATES, main, review_tabletop, scenario_matrix


class RecoveryTabletopTests(unittest.TestCase):
    def test_all_local_decision_points_hold_failures_and_unknown(self):
        report = scenario_matrix()
        self.assertEqual(report["scenario_count"], 15)
        self.assertEqual(len(report["scenarios"]), 15)
        for row in report["scenarios"][1:]:
            expected, observation = row["scenario"].rsplit("_", 1)
            self.assertEqual(row["first_held_gate"], expected)
            index = list(GATES).index(expected)
            self.assertEqual([r["status"] for r in row["gates"]],
                             ["hypothetical_pass"]*index + ["held"] + ["not_reached"]*(6-index))
            self.assertEqual(row["gates"][index]["observation"], observation)
            self.assertEqual(row["status"], "tabletop_held")

    def test_all_pass_never_certifies_actual_or_approves(self):
        row = review_tabletop(dict.fromkeys(GATES, "pass"))
        self.assertEqual(row["status"], "tabletop_complete")
        for name in ("actual_backup_verified", "actual_restore_verified", "live_health_verified",
                     "rollback_write_verified", "operation_authorized", "promotion_supported",
                     "owner_acceptance_verified"):
            self.assertIs(row[name], False)
        self.assertEqual(review_tabletop({"owner_acceptance": "pass"})["first_held_gate"], "preflight")

    def test_missing_or_malformed_observations_hold(self):
        self.assertEqual(review_tabletop({})["first_held_gate"], "preflight")
        for invalid in (["pass"], {"unknown": "pass"}, {"backup": True}, {"backup": "approved"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                review_tabletop(invalid)

    def test_runbook_uses_same_ordered_decision_codes(self):
        source = (Path(__file__).resolve().parents[1] /
                  "docs/planning/pr37-follow-up/DISASTER_RECOVERY_RUNBOOK_V1.md").read_text()
        index = [source.index("### " + gate) for gate in GATES]
        self.assertEqual(index, sorted(index))
        self.assertEqual(len(index), 7)
        for item in GATES:
            self.assertIn(GATES[item], source)
        self.assertIn("not approval", source)

    def test_actual_manual_cli_only_runs_fixed_tabletop(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main([]), 0)
        self.assertEqual(json.loads(out.getvalue()), scenario_matrix())
        with self.assertRaises(SystemExit):
            main(["--restore", "/example"])
