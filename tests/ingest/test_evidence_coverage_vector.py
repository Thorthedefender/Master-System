from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_projection_store import IngestProjectionStore


class EvidenceCoverageVectorTests(unittest.TestCase):
    def _artifact(self, *, canonical=True):
        digest = "a" * 64
        metadata = {
            "source_identity": {
                "content_identity": "sha256:" + digest,
                "occurrence_identity": "source-occurrence:sha256:" + ("b" * 64),
            },
            "source_tier_assignment": {
                "normalized_tier": "tier1",
            },
            "package": {
                "event_date_from_path": "2026-09-22",
            },
        }
        if canonical:
            metadata["package"]["canonical_interaction_decode"] = [
                {
                    "group_id": "group-1",
                    "section_sha256": "c" * 64,
                    "reference_path": (
                        "Learning Thor/Timeline/current.md"
                    ),
                    "event_date": "2026-09-22",
                    "channel": "direct_dm",
                    "source_timezone": "America/Chicago",
                    "messages": [
                        {
                            "message_key": "m1",
                            "event_time": "2026-09-22T10:00:00",
                            "source_timezone": "America/Chicago",
                            "speaker_label": "Thor",
                            "target_label": "Els",
                            "formal_reply": True,
                            "text": "Exact source text one",
                        },
                        {
                            "message_key": "m2",
                            "event_time": "2026-09-22T10:02:00",
                            "source_timezone": "America/Chicago",
                            "speaker_label": "Els",
                            "target_label": None,
                            "formal_reply": False,
                            "text": "Exact source text two",
                        },
                    ],
                }
            ]
        return {
            "id": "artifact-1",
            "job_id": "job-1",
            "relative_path": (
                "Learning Thor/Source Screenshots/example.jpg"
            ),
            "sha256": digest,
            "domain": "multimodal",
            "artifact_type": "image",
            "media_type": "image/jpeg",
            "people": [],
            "related_person_refs": [],
            "status": "APPROVED",
            "disposition": "AUTO_STAGE",
            "metadata": metadata,
        }

    @staticmethod
    def _job():
        return {
            "id": "job-1",
            "source_name": "Learning Thor.zip",
            "source_sha256": "d" * 64,
            "source_project": "Learning Thor",
        }

    def test_sample_window_and_unknowns_do_not_become_negative_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = IngestProjectionStore(Path(tmp) / "projection.sqlite3")
            store.register_evidence(self._job(), self._artifact())

            vector = store.evidence_coverage_vector("artifact-1")
            self.assertTrue(vector["ok"])
            self.assertEqual(
                vector["schema"],
                "MSC-EVIDENCE-COVERAGE-VECTOR-1.0",
            )
            self.assertEqual(vector["status"], "partial")
            self.assertEqual(vector["declared_sample_count"], 2)
            self.assertIsNone(vector["coverage_percentage"])

            self.assertEqual(len(vector["sample_windows"]), 1)
            window = vector["sample_windows"][0]
            self.assertEqual(window["sample_count"], 2)
            self.assertEqual(
                window["event_time_start"],
                "2026-09-22T10:00:00",
            )
            self.assertEqual(
                window["event_time_end"],
                "2026-09-22T10:02:00",
            )
            self.assertEqual(window["channel"], "direct_dm")

            reply = vector["dimensions"]["reply_target"]
            self.assertEqual(reply["state"], "partial")
            self.assertEqual(reply["observed_count"], 1)
            self.assertEqual(reply["unknown_count"], 1)
            self.assertFalse(reply["absence_is_negative_evidence"])
            self.assertIn("reply_target", vector["unknown_dimensions"])

            for dimension in (
                "canonical_message_text",
                "event_time",
                "channel",
                "speaker",
                "source_timezone",
            ):
                self.assertEqual(
                    vector["dimensions"][dimension]["state"],
                    "observed",
                )

            self.assertTrue(
                vector["policy"]["unknown_is_not_negative_evidence"]
            )
            self.assertTrue(
                vector["policy"]["unsampled_is_not_inactivity"]
            )
            self.assertTrue(
                vector["policy"]["pipeline_completion_coverage_is_separate"]
            )
            self.assertFalse(
                vector["policy"]["derived_engines_may_rewrite"]
            )

            state = store.artifact_state("artifact-1")
            self.assertEqual(
                state["evidence_coverage_vector"]["schema"],
                vector["schema"],
            )
            coverage_projection = next(
                item
                for item in state["projections"]
                if item["destination"] == "evidence_coverage"
            )
            self.assertEqual(coverage_projection["status"], "partial")
            self.assertEqual(
                coverage_projection["detail"]["schema"],
                vector["schema"],
            )

    def test_source_only_artifact_stays_unsampled_not_inactive(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = IngestProjectionStore(Path(tmp) / "projection.sqlite3")
            store.register_evidence(
                self._job(),
                self._artifact(canonical=False),
            )

            vector = store.evidence_coverage_vector("artifact-1")
            self.assertEqual(vector["status"], "unsampled")
            self.assertEqual(vector["declared_sample_count"], 0)
            self.assertEqual(
                vector["dimensions"]["source_material"]["state"],
                "observed",
            )
            self.assertEqual(
                vector["dimensions"]["canonical_message_text"]["state"],
                "unsampled",
            )
            self.assertEqual(
                vector["dimensions"]["reply_target"]["state"],
                "unsampled",
            )
            self.assertTrue(
                vector["policy"]["unsampled_is_not_inactivity"]
            )
            self.assertIsNone(vector["coverage_percentage"])
            self.assertEqual(
                vector["sample_windows"][0]["event_date"],
                "2026-09-22",
            )


if __name__ == "__main__":
    unittest.main()
