"""Native read-only deployment observation; no runtime launch or host inspection."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import unittest

from services.system.msc_deployment_observation import deployment_observation, SCHEMA

OLD="1"*40
TARGET="2"*40
CHECKOUT="3"*40
NOW="2026-01-01T00:00:00+00:00"


class DeploymentObservationTests(unittest.TestCase):
    def test_rollback_preserves_distinct_recorded_revisions(self):
        result=deployment_observation(
            {"local_sha":CHECKOUT,"approved_sha":TARGET,"status":"CURRENT","checked_at_utc":NOW},
            {"deployed_sha":OLD,"attempted_sha":TARGET,"rollback_sha":OLD,"status":"ROLLED_BACK","deployed_at_utc":NOW})
        self.assertEqual(result["recorded_deployed_revision"],OLD)
        self.assertEqual(result["checkout_revision"],CHECKOUT)
        self.assertEqual(result["approved_target_revision"],TARGET)
        self.assertEqual(result["recorded_deployment_state"],"ROLLED_BACK")
        self.assertEqual(result["recorded_target_alignment"],"record_differs_from_target")
        self.assertIsNone(result["actual_running_revision"])
        self.assertIsNone(result["actual_running_image"])
        self.assertEqual(result["live_readiness"],"unknown")
        self.assertFalse(result["actual_runtime_verified"])

    def test_missing_or_invalid_record_is_not_inherited_from_other_record(self):
        for checker,deployment in ((None,{"deployed_sha":OLD}),({"local_sha":CHECKOUT,"approved_sha":TARGET},None),([],[])):
            result=deployment_observation(checker,deployment)
            self.assertEqual(result["recorded_target_alignment"],"unknown")
            self.assertIsNone(result["actual_running_revision"])
        bad=deployment_observation({"local_sha":True,"approved_sha":"not-sha","status":["CURRENT"],"checked_at_utc":"bad"},
            {"deployed_sha":TARGET,"status":"private fixture text","deployed_at_utc":"2026-01-01"})
        self.assertIsNone(bad["checkout_revision"])
        self.assertIsNone(bad["approved_target_revision"])
        self.assertEqual(bad["recorded_deployment_state"],"unknown")
        self.assertIsNone(bad["checker_recorded_at"])
        self.assertIsNone(bad["deployment_recorded_at"])

    def test_equal_records_are_not_actual_runtime_or_authority(self):
        result=deployment_observation({"local_sha":TARGET,"approved_sha":TARGET,"status":"CURRENT"},
                                     {"deployed_sha":TARGET,"status":"DEPLOYED"})
        self.assertEqual(result["schema"],SCHEMA)
        self.assertEqual(result["recorded_target_alignment"],"record_matches_target")
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["actual_runtime_verified"])

    def test_actual_native_status_projection_from_stubbed_record_reads(self):
        tree=ast.parse((Path(__file__).resolve().parents[1]/"server_integrated.py").read_text())
        func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_update_status_payload")
        reads={"update-status.json":{"local_sha":CHECKOUT,"approved_sha":TARGET,"status":"CURRENT"},
               "deploy-state.json":{"deployed_sha":OLD,"status":"ROLLED_BACK","attempted_sha":TARGET}}
        ns={"_read_json":lambda path:reads.get(path.name),"_read_text_tail":lambda _:None,
            "UPDATE_MANIFEST":Path("fixture-manifest.json"),"UPDATE_STATE_DIR":Path("fixture"),
            "CLIENT_TYPES":(),"datetime":datetime,"timezone":timezone,"deployment_observation":deployment_observation}
        exec(compile(ast.Module(body=[func],type_ignores=[]),"local-fixture-native-record","exec"),ns)
        response=ns["_update_status_payload"]()
        self.assertEqual(response["deployment_observation"]["recorded_target_alignment"],"record_differs_from_target")
        self.assertEqual(response["runtime"]["deployed_sha"],OLD)
        self.assertEqual(response["deployment_observation"]["actual_running_revision"],None)
        reads.clear()
        self.assertEqual(ns["_update_status_payload"]()["deployment_observation"]["recorded_target_alignment"],"unknown")
