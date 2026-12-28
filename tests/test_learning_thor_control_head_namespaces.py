import hashlib
import json
import unittest

from services.migrations.msc_learning_thor_control_head_namespaces import (
    EXPECTED, NAMESPACES, PATHS, assess_control_head_namespaces,
)


class ControlHeadNamespaceTests(unittest.TestCase):
    def setUp(self):
        ge = {
            "schema": "LT-GE-CURRENT-HEADS-1.1", "as_of_local_date": "2026-09-29",
            "formal_eod_head": {"date": "2026-09-29",
                "source_horizon": "2026-09-29T18:13:00-05:00",
                "measurement_architecture": "LT-MUAC-0.3_R6 + Sept29 High-Receive/Agency recalibration",
                "state": {"private": "DO_NOT_RETURN"}},
            "current_timeline_head": {"date": "2026-09-29",
                "ingested_horizon": "2026-09-29T18:13:00-05:00"},
            "mid_upper_calibration_head": {"version": "LT-MUAC-0.3_R6_SEPT29", "status": "ACTIVE"},
            "active_simulator": {"version": "V2.2-COMPLETE", "status": "CANONICAL_COMPLETE"},
            "active_action_calibration": {"version": "LT-RS-CAL-0.8", "status": "VALIDATED_AND_PROMOTED"},
        }
        self.documents = {}
        self.lock = {"source_project": "Learning Thor", "records": []}
        for kind, path in PATHS.items():
            raw = (json.dumps(ge).encode() if kind == "ge" else
                   "\n".join("**" + k + ":** " + chr(96) + v + chr(96)
                             for k, v in EXPECTED[kind].items()).encode())
            row = {"path": path, "file_id": kind, "version_id": "1"}
            self.documents[kind] = {**row, "bytes": raw}
            self.lock["records"].append({**row, "size_bytes": len(raw)})

    def assess(self):
        return assess_control_head_namespaces(inventory_lock=self.lock, documents=self.documents)

    def test_separate_runtime_and_simulator_lineage(self):
        r = self.assess()
        self.assertEqual(r["status"], "NAMESPACED_DECLARATIONS_REVIEW_REQUIRED")
        self.assertEqual(set(r["namespaces"]), set(NAMESPACES))
        self.assertEqual(r["ge_legacy_simulator_pointer"]["version"], "V2.2-COMPLETE")
        self.assertEqual(r["ge_legacy_action_calibration_pointer"]["version"], "LT-RS-CAL-0.8")
        self.assertEqual(r["namespaces"]["simulator.build"]["source_declaration"]["Build"], "V3.1-COMPLETE")
        self.assertEqual(r["namespaces"]["simulator.action_calibration"]["source_declaration"]["Calibration ID"],
                         "LT-RS-CAL-1.1-DUAL-TIMELINE")
        self.assertTrue(r["v31_control_declarations_consistent"])
        self.assertNotIn("DO_NOT_RETURN", repr(r))

    def test_no_native_selection_or_execution(self):
        r = self.assess()
        for k in ("v31_run_verified", "v31_posterior_verified", "native_ge_head_promoted",
                  "native_simulator_head_promoted", "native_calibration_profile_promoted",
                  "cross_namespace_overwrite_permitted", "simulation_execution_permitted",
                  "source_parity_verified"):
            self.assertFalse(r[k])
        self.assertTrue(all(x["native_head_selected"] is None for x in r["namespaces"].values()))

    def test_ge_version_mismatch(self):
        self.documents["ge"]["version_id"] = "2"
        self.assertEqual(self.assess()["source_observations"]["ge"]["status"],
                         "LOCK_IDENTITY_VERSION_OR_SIZE_MISMATCH")

    def test_unknown_lock_version_cannot_certify(self):
        self.lock["records"][1]["version_id"] = None
        r = self.assess()["source_observations"]["protocol"]
        self.assertIsNone(r["version_match"])
        self.assertEqual(r["status"], "LOCK_METADATA_ONLY_UNVERIFIED")

    def test_even_matching_digest_not_promotion(self):
        for row, kind in zip(self.lock["records"], PATHS):
            row["sha256"] = hashlib.sha256(self.documents[kind]["bytes"]).hexdigest()
        r = self.assess()
        self.assertTrue(all(x["status"] == "SUPPLIED_LOCK_BYTES_MATCH_REVIEW_REQUIRED"
                            for x in r["source_observations"].values()))
        self.assertFalse(r["native_calibration_profile_promoted"])

    def test_digest_conflict(self):
        self.lock["records"][0]["sha256"] = "0" * 64
        self.assertEqual(self.assess()["source_observations"]["ge"]["status"], "LOCK_DIGEST_MISMATCH")

    def test_missing_control_is_not_ready(self):
        del self.documents["replay"]
        r = self.assess()
        self.assertEqual(r["status"], "SOURCE_RECOVERY_PENDING")
        self.assertFalse(r["v31_control_declarations_consistent"])

    def test_conflicting_calibration_crosslink(self):
        self.documents["simulator"]["bytes"] = self.documents["simulator"]["bytes"].replace(
            b"LT-RS-CAL-1.1-DUAL-TIMELINE", b"LT-RS-CAL-0.8")
        self.assertEqual(self.assess()["status"], "CONTROL_DECLARATION_CONFLICT_REVIEW_REQUIRED")

    def test_duplicate_markdown_label_rejected(self):
        self.documents["simulator"]["bytes"] += b"\n**Build:** other"
        with self.assertRaisesRegex(ValueError, "duplicate simulator"):
            self.assess()

    def test_path_swap_rejected(self):
        self.documents["ge"]["path"] = PATHS["simulator"]
        with self.assertRaisesRegex(ValueError, "namespace mismatch"):
            self.assess()

    def test_ge_horizon_mismatch_rejected(self):
        data = json.loads(self.documents["ge"]["bytes"])
        data["current_timeline_head"]["ingested_horizon"] = "2026-09-29T19:00:00-05:00"
        self.documents["ge"]["bytes"] = json.dumps(data).encode()
        with self.assertRaisesRegex(ValueError, "inconsistent GE"):
            self.assess()

    def test_unknown_lane_rejected(self):
        self.documents["global_head"] = self.documents["ge"]
        with self.assertRaisesRegex(ValueError, "unknown source namespace"):
            self.assess()


if __name__ == "__main__":
    unittest.main()
