import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_people import routing_snapshot  # noqa: E402
from msc_ingest_review import IngestReview  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestPeopleTests(unittest.TestCase):
    def _artifact(self, artifact_id, job_id, path, domain, person, disposition="AUTO_STAGE"):
        return {
            "id": artifact_id,
            "job_id": job_id,
            "relative_path": path,
            "sha256": artifact_id[-1] * 64,
            "size_bytes": 12,
            "media_type": "application/json",
            "artifact_type": f"{domain}_artifact",
            "domain": domain,
            "person_ref": person,
            "confidence": 0.9,
            "proposed_route": f"{domain}/{person or 'unassigned'}",
            "disposition": disposition,
            "status": "STAGED",
            "staged_path": f"/data/staged/{job_id}/{path}",
            "reason": "test",
            "metadata": {},
        }

    def test_snapshot_uses_effective_review_person_without_person_db_access(self):
        with tempfile.TemporaryDirectory(prefix="msc-people-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            review = IngestReview(store)
            store.create_job(
                job_id="ing_people_test",
                source_name="export.zip",
                source_path="/drop/export.zip",
                source_sha256="a" * 64,
                size_bytes=100,
                source_project="Project-X",
            )
            store.add_artifact(self._artifact("art_people_a", "ing_people_test", "growth.json", "growth", "alice"))
            store.add_artifact(self._artifact("art_people_b", "ing_people_test", "notes.json", "knowledge", None, "REVIEW_REQUIRED"))
            store.add_artifact(self._artifact("art_people_c", "ing_people_test", "unknown.bin", "unclassified", None, "QUARANTINE"))
            store.finish_job(
                "ing_people_test",
                status="STAGED",
                disposition="REVIEW_REQUIRED",
                summary={"authoritative_write_performed": False},
            )

            review.decide(
                "art_people_b",
                action="reroute",
                route="knowledge/bob",
                person_ref="bob",
                actor="control-center",
            )

            snapshot = routing_snapshot(store)
            self.assertFalse(snapshot["authoritative_writes"])
            self.assertEqual(snapshot["summary"]["people_known"], 2)
            self.assertEqual(snapshot["summary"]["artifacts_total"], 3)
            self.assertEqual(snapshot["summary"]["artifacts_returned"], 3)
            self.assertFalse(snapshot["summary"]["inventory_truncated"])
            self.assertEqual(
                set(snapshot["artifact_ids"]),
                {"art_people_a", "art_people_b", "art_people_c"},
            )
            self.assertEqual(snapshot["summary"]["unassigned_artifacts"], 1)
            by_label = {row["label"]: row for row in snapshot["people"]}
            self.assertIn("alice", by_label)
            self.assertIn("bob", by_label)
            self.assertIn("Unassigned", by_label)
            bob_route = by_label["bob"]["routes"][0]
            self.assertEqual(bob_route["classification_person_ref"], None)
            self.assertEqual(bob_route["effective_person_ref"], "bob")
            self.assertEqual(bob_route["effective_route"], "knowledge/bob")
            self.assertTrue(bob_route["needs_review"])

            limited = routing_snapshot(store, limit=2)
            self.assertEqual(limited["summary"]["artifacts_total"], 3)
            self.assertEqual(limited["summary"]["artifacts_returned"], 2)
            self.assertTrue(limited["summary"]["inventory_truncated"])
            self.assertEqual(len(limited["artifact_ids"]), 2)

            first_page = store.artifact_inventory(limit=2, offset=0)
            self.assertEqual(first_page["total"], 3)
            self.assertEqual(len(first_page["artifact_ids"]), 2)
            self.assertEqual(first_page["next_offset"], 2)
            self.assertFalse(first_page["complete"])
            second_page = store.artifact_inventory(
                limit=2,
                offset=first_page["next_offset"],
            )
            self.assertEqual(len(second_page["artifact_ids"]), 1)
            self.assertIsNone(second_page["next_offset"])
            self.assertTrue(second_page["complete"])
            self.assertEqual(
                set(first_page["artifact_ids"] + second_page["artifact_ids"]),
                {"art_people_a", "art_people_b", "art_people_c"},
            )


if __name__ == "__main__":
    unittest.main()
