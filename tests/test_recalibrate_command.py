"""CAP-013 isolated fixtures. Written for local execution; no GitHub Actions."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_recalibrate_command import execute_recalibrate_command


class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as con:
            con.execute("CREATE TABLE calibration_candidate_staging_evaluations (evaluation_id TEXT,relation_id TEXT,source_lineage_id TEXT,candidate_staged INTEGER)")
            con.execute("CREATE TABLE calibration_historical_replay_validations (validation_id TEXT,relation_id TEXT,source_lineage_id TEXT,candidate_evaluation_id TEXT,historical_replay_passed INTEGER,promotion_eligible INTEGER)")
    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con
    def get_relation(self, relation_id):
        if relation_id != "rel-1":
            raise KeyError(relation_id)
        return {"relation_id": relation_id}


class Staging:
    def _load_lineage(self, **kw):
        if kw != {"relation_id":"rel-1","source_lineage_id":"lin-1"}:
            raise ValueError("lineage missing")
        return dict(relation_id="rel-1",lineage_id="lin-1",version="LT-RS-CAL-1.0",
                    source_horizon="2026-09-26",semantic_schema="LT-RS-ACTION-SEM-0.1",
                    source_ref="private:source")
    def verify_evaluation(self, eid):
        return {"ok": eid != "bad"}


class Replay:
    def verify_validation(self, vid):
        return {"ok": vid != "bad"}


class Promotion:
    def current_head(self, rid):
        return {"head_kind":"SOURCE_LINEAGE","live_version":"LT-RS-CAL-1.0"}


class CAP013Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(str(Path(self.tmp.name) / "fixtures.db"))
        self.kw = dict(command="recalibrate",relation_id="rel-1",request_id="req-1",
                       source_lineage_id="lin-1",candidate_evaluation_id=None,
                       validation_id=None,confirm_review=True,store=self.store,
                       candidate_staging=Staging(),replay_validation=Replay(),
                       append_only_promotion=Promotion())
    def run_command(self, **changes):
        return execute_recalibrate_command(**{**self.kw,**changes})
    def insert_candidate(self, eid="can-1", relation="rel-1", staged=1):
        with self.store.connect() as con:
            con.execute("INSERT INTO calibration_candidate_staging_evaluations VALUES (?,?,?,?)",
                        (eid,relation,"lin-1",staged))
    def insert_validation(self, vid="val-1", eid="can-1", relation="rel-1", passed=1):
        with self.store.connect() as con:
            con.execute("INSERT INTO calibration_historical_replay_validations VALUES (?,?,?,?,?,?)",
                        (vid,relation,"lin-1",eid,passed,passed))
    def test_review_without_candidate_is_pending(self):
        result=self.run_command()
        self.assertEqual(result["status"],"PENDING_OWNER_CALIBRATION_REVIEW")
        self.assertFalse(result["promotion_executed_by_command"])
    def test_same_request_deduplicates(self):
        first=self.run_command()
        second=self.run_command()
        self.assertEqual(first["review_id"],second["review_id"])
        self.assertTrue(second["deduplicated"])
    def test_same_request_conflicting_source_fails(self):
        self.run_command()
        with self.assertRaises(ValueError):
            self.run_command(candidate_evaluation_id="new-candidate")
    def test_requires_literal_true(self):
        for value in (False,1,"true",None):
            with self.subTest(value=value),self.assertRaises(PermissionError):
                self.run_command(confirm_review=value)
    def test_rejects_wrong_command(self):
        with self.assertRaises(ValueError):
            self.run_command(command="recalibrate and promote")
    def test_rejects_cross_relation_candidate(self):
        self.insert_candidate(relation="other")
        with self.assertRaises(ValueError):
            self.run_command(candidate_evaluation_id="can-1")
    def test_rejects_unverified_candidate(self):
        self.insert_candidate(eid="bad")
        with self.assertRaises(ValueError):
            self.run_command(candidate_evaluation_id="bad")
    def test_rejects_validation_without_candidate(self):
        with self.assertRaises(ValueError):
            self.run_command(validation_id="val-1")
    def test_rejects_invalid_validation_link(self):
        self.insert_candidate()
        self.insert_validation(eid="elsewhere")
        with self.assertRaises(ValueError):
            self.run_command(candidate_evaluation_id="can-1",validation_id="val-1")
    def test_prior_replay_is_not_new_replay(self):
        self.insert_candidate()
        self.insert_validation()
        result=self.run_command(candidate_evaluation_id="can-1",validation_id="val-1")
        self.assertTrue(result["prior_replay_record_claims_pass"])
        self.assertFalse(result["independent_historical_replay_parity_verified"])
        self.assertFalse(result["replay_executed_by_command"])
    def test_rejected_stored_tamper(self):
        self.run_command()
        with self.store.connect() as con:
            con.execute("UPDATE cap013_recalibration_reviews SET snapshot_json=?",
                        ('{"status":"PASSED"}',))
        with self.assertRaises(RuntimeError):
            self.run_command()
    def test_does_not_touch_evidence_wall_or_promotion(self):
        result=self.run_command()
        for key in ("calibration_head_mutated","wall_or_formal_eod_mutated",
                    "evidence_or_consent_mutated","migration_freeze_cleared",
                    "github_actions_started"):
            self.assertIs(result[key],False)


if __name__ == "__main__":
    unittest.main()
