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

    def test_selected_person_filter_uses_single_curated_subject(self):
        with tempfile.TemporaryDirectory(prefix="msc-people-subject-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            store.create_job(
                job_id="ing_people_subject",
                source_name="subject.zip",
                source_path="/drop/subject.zip",
                source_sha256="c" * 64,
                size_bytes=100,
                source_project="Project-Subject",
            )
            store.add_artifact(
                self._artifact(
                    "art_people_subject",
                    "ing_people_subject",
                    "subject.json",
                    "knowledge",
                    None,
                    "REVIEW_REQUIRED",
                )
            )
            store.replace_artifact_people(
                "art_people_subject",
                [{
                    "person_ref": "carol",
                    "relationship_role": "subject",
                    "confidence": 1.0,
                    "source": "owner_review",
                }],
                actor="owner",
                note="curated sole subject",
            )

            carol = routing_snapshot(
                store,
                person_ref="carol",
                limit=10,
                offset=0,
            )
            self.assertEqual(carol["total"], 1)
            self.assertEqual(
                carol["people"][0]["person_ref"],
                "carol",
            )
            route = carol["people"][0]["routes"][0]
            self.assertIsNone(route["classification_person_ref"])
            self.assertEqual(route["effective_person_ref"], "carol")

    def test_routing_overlay_reports_effective_destination_after_reroute(self):
        with tempfile.TemporaryDirectory(prefix="msc-people-route-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            review = IngestReview(store)
            store.create_job(
                job_id="ing_people_route",
                source_name="route.zip",
                source_path="/drop/route.zip",
                source_sha256="d" * 64,
                size_bytes=100,
                source_project="Project-Route",
            )
            store.add_artifact(
                self._artifact(
                    "art_people_route",
                    "ing_people_route",
                    "finance.json",
                    "financial",
                    "alice",
                    "REVIEW_REQUIRED",
                )
            )
            store.finish_job("ing_people_route",status="STAGED",disposition="REVIEW_REQUIRED",summary={})
            review.decide(
                "art_people_route",
                action="reroute",
                route="knowledge/alice",
                person_ref="alice",
                actor="owner",
            )

            snapshot = routing_snapshot(
                store,
                person_ref="alice",
                limit=10,
                offset=0,
            )
            self.assertEqual(snapshot["total"], 1)
            route = snapshot["people"][0]["routes"][0]
            self.assertEqual(route["classification_domain"], "financial")
            self.assertEqual(
                route["classification_artifact_type"],
                "financial_artifact",
            )
            self.assertEqual(route["effective_domain"], "knowledge")
            self.assertEqual(route["domain"], "knowledge")
            self.assertEqual(
                route["effective_artifact_type"],
                "knowledge_artifact",
            )
            self.assertEqual(route["artifact_type"], "knowledge_artifact")
            self.assertEqual(
                snapshot["people"][0]["domains"],
                {"knowledge": 1},
            )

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
            self.assertEqual(snapshot["artifacts_returned"], 3)
            self.assertTrue(snapshot["complete"])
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

            limited = routing_snapshot(store, limit=2, offset=0)
            self.assertEqual(limited["summary"]["artifacts_total"], 3)
            self.assertEqual(limited["total"], 3)
            self.assertEqual(limited["artifacts_returned"], 2)
            self.assertEqual(limited["next_offset"], 2)
            self.assertFalse(limited["complete"])

            second_page = routing_snapshot(
                store,
                limit=2,
                offset=limited["next_offset"],
            )
            self.assertEqual(second_page["artifacts_returned"], 1)
            self.assertIsNone(second_page["next_offset"])
            self.assertTrue(second_page["complete"])
            self.assertEqual(
                set(limited["artifact_ids"] + second_page["artifact_ids"]),
                {"art_people_a", "art_people_b", "art_people_c"},
            )

            bob_only = routing_snapshot(
                store,
                person_ref="bob",
                limit=1,
                offset=0,
            )
            self.assertEqual(bob_only["total"], 1)
            self.assertEqual(
                bob_only["people"][0]["person_ref"],
                "bob",
            )

            review.decide(
                "art_people_a",
                action="reroute",
                route="knowledge/unassigned",
                person_ref="",
                actor="control-center",
            )
            unassigned = routing_snapshot(
                store,
                person_ref="",
                limit=10,
                offset=0,
            )
            self.assertEqual(unassigned["total"], 2)
            self.assertEqual(
                {item["artifact_id"] for item in unassigned["people"][0]["routes"]},
                {"art_people_a", "art_people_c"},
            )


if __name__ == "__main__":
    unittest.main()
