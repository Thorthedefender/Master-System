import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_review import IngestReview, normalize_route  # noqa: E402
from msc_ingest_store import IngestStore  # noqa: E402


class IngestReviewTests(unittest.TestCase):
    def _build_store(self, root: Path) -> tuple[IngestStore, IngestReview]:
        store = IngestStore(root / "ingest.sqlite3")
        store.create_job(
            job_id="ing_review_test",
            source_name="export.zip",
            source_path="/drop/export.zip",
            source_sha256="a" * 64,
            size_bytes=1024,
            source_project="Project-X",
        )
        store.add_artifact(
            {
                "id": "art_calibration",
                "job_id": "ing_review_test",
                "relative_path": "calibration/new.json",
                "sha256": "b" * 64,
                "size_bytes": 128,
                "media_type": "application/json",
                "artifact_type": "calibration_candidate",
                "domain": "calibration",
                "person_ref": "bob",
                "confidence": 0.95,
                "proposed_route": "calibration/candidates/bob/new.json",
                "disposition": "REVIEW_REQUIRED",
                "status": "STAGED",
                "staged_path": "/data/staged/ing_review_test/routes/calibration/candidates/bob/new.json",
                "reason": "calibration always requires review",
                "metadata": {},
            }
        )
        store.finish_job(
            "ing_review_test",
            status="STAGED",
            disposition="REVIEW_REQUIRED",
            summary={"authoritative_write_performed": False},
        )
        return store, IngestReview(store)

    def test_active_queue_metrics_follow_review_without_rewriting_history(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))
            counts = store.queue_counts()
            self.assertEqual(counts["artifacts_review_required"], 1)
            self.assertEqual(counts["artifacts_active_review_required"], 1)
            self.assertEqual(counts["jobs_active_review_or_quarantine"], 1)
            review.decide(
                "art_calibration", action="approve",
                actor="control-center", note="approved as candidate only",
            )
            counts = store.queue_counts()
            # Approval changes the stored disposition. The legacy counters
            # group all statuses, not an immutable original-classifier history.
            self.assertEqual(counts.get("artifacts_review_required", 0), 0)
            self.assertEqual(counts["artifacts_approved_for_downstream_import"], 1)
            self.assertEqual(counts["artifacts_active_review_required"], 0)
            self.assertEqual(counts["jobs_active_review_or_quarantine"], 0)
            with store.connect() as conn:
                receipts = conn.execute(
                    "SELECT from_lane,to_lane,change_kind FROM ingest_queue_transitions ORDER BY seq"
                ).fetchall()
            self.assertEqual([tuple(row) for row in receipts], [
                ("", "REVIEW_REQUIRED", "insert"),
                ("REVIEW_REQUIRED", "", "update"),
            ])

    def test_reroute_then_approve_builds_handoff_without_mutating_classifier_output(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))

            reroute = review.decide(
                "art_calibration",
                action="reroute",
                route="people/bob/calibration/candidates/new.json",
                actor="control-center",
                note="person scope confirmed",
            )
            self.assertEqual(reroute["status"], "STAGED")
            self.assertEqual(reroute["disposition"], "REVIEW_REQUIRED")
            self.assertFalse(reroute["authoritative_write_performed"])

            artifact = review.get_artifact("art_calibration")
            self.assertEqual(
                artifact["proposed_route"],
                "calibration/candidates/bob/new.json",
            )
            self.assertEqual(
                artifact["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )

            approval = review.decide(
                "art_calibration",
                action="approve",
                actor="control-center",
                note="approved as candidate only",
            )
            self.assertEqual(approval["status"], "APPROVED")
            self.assertEqual(
                approval["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )

            job = store.get_job("ing_review_test")
            self.assertEqual(job["status"], "APPROVED")
            self.assertEqual(job["disposition"], "APPROVED_FOR_DOWNSTREAM_IMPORT")
            self.assertEqual(job["summary"]["staged_count"], 0)
            self.assertEqual(job["summary"]["approved_count"], 1)
            self.assertEqual(job["summary"]["review_required_count"], 0)

            ready = review.ready_for_promotion()
            self.assertEqual(len(ready), 1)
            envelope = ready[0]
            self.assertEqual(envelope["schema"], "MSC-INGEST-PROMOTION-ENVELOPE-1.0")
            self.assertEqual(envelope["mode"], "HANDOFF_ONLY")
            self.assertEqual(envelope["artifact_id"], "art_calibration")
            self.assertEqual(envelope["approval"]["effective_person_ref"], "bob")
            self.assertEqual(
                envelope["approval"]["effective_route"],
                "people/bob/calibration/candidates/new.json",
            )
            self.assertFalse(envelope["authoritative_write_performed"])

            events = store.list_events(job_id="ing_review_test")
            review_events = [e for e in events if e["event_type"] == "ARTIFACT_REVIEW_DECISION"]
            self.assertEqual(len(review_events), 2)

    def test_legacy_people_prefixed_route_preserves_person_scope_and_nested_domain(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            _store, review = self._build_store(Path(td))
            rerouted = review.decide(
                "art_calibration",
                action="reroute",
                route="people/bob/growth/archive/import.json",
                person_ref="bob",
                actor="owner",
                note="legacy person-scoped route",
            )
            self.assertEqual(rerouted["effective_person_ref"], "bob")
            artifact = review.get_artifact("art_calibration")
            self.assertEqual(artifact["effective_domain"], "growth")
            self.assertEqual(artifact["effective_person_ref"], "bob")

            approved = review.decide(
                "art_calibration",
                action="approve",
                actor="owner",
            )
            self.assertEqual(approved["effective_person_ref"], "bob")
            envelope = review.promotion_for_artifact("art_calibration")
            self.assertEqual(envelope["artifact"]["domain"], "growth")
            self.assertEqual(
                envelope["approval"]["effective_person_ref"],
                "bob",
            )

    def test_guided_destination_can_correct_approved_artifact_and_preserve_classifier_output(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))
            review.decide(
                "art_calibration",
                action="approve",
                actor="owner",
                note="initial approval",
            )
            store.transition_artifact_workflow(
                "art_calibration",
                stage="verified",
                work_state="completed",
                delta_hash="projection-before-correction",
            )

            corrected = review.decide_destination(
                "art_calibration",
                destination="medical",
                person_ref="",
                actor="owner",
                note="this belongs in Medical review",
            )
            self.assertEqual(corrected["status"], "STAGED")
            self.assertEqual(corrected["disposition"], "REVIEW_REQUIRED")
            self.assertEqual(
                corrected["effective_route"],
                "medical/candidates/unassigned",
            )
            self.assertIsNone(corrected["effective_person_ref"])

            artifact = review.get_artifact("art_calibration")
            self.assertEqual(artifact["classification_domain"], "calibration")
            self.assertEqual(
                artifact["classification_artifact_type"],
                "calibration_candidate",
            )
            self.assertEqual(artifact["effective_domain"], "medical")
            self.assertEqual(
                artifact["effective_artifact_type"],
                "medical_candidate",
            )
            self.assertIsNone(artifact["effective_person_ref"])
            workflow = store.workflow_for_artifact("art_calibration")
            self.assertEqual(workflow["work_state"], "review")
            self.assertEqual(workflow["stage"], "owner_review")

            approval = review.decide(
                "art_calibration",
                action="approve",
                actor="owner",
                note="corrected destination approved",
            )
            self.assertEqual(
                approval["effective_route"],
                "medical/candidates/unassigned",
            )
            self.assertIsNone(approval["effective_person_ref"])

            enriched = review.enrich_job(
                store.get_job("ing_review_test", include_artifacts=True)
            )
            enriched_artifact = enriched["artifacts"][0]
            self.assertEqual(enriched_artifact["effective_domain"], "medical")
            self.assertEqual(
                enriched_artifact["effective_artifact_type"],
                "medical_candidate",
            )

            envelope = review.promotion_for_artifact("art_calibration")
            self.assertIsNotNone(envelope)
            self.assertEqual(envelope["artifact"]["domain"], "medical")
            self.assertEqual(
                envelope["artifact"]["artifact_type"],
                "medical_candidate",
            )
            self.assertEqual(
                envelope["artifact"]["classification_domain"],
                "calibration",
            )
            self.assertIsNone(
                envelope["approval"]["effective_person_ref"]
            )

    def test_non_person_destination_clears_classifier_person_context(self):
        for destination, expected_route in (
            ("calibration", "calibration/candidates"),
            ("archive", "archive/project"),
        ):
            with self.subTest(destination=destination):
                with tempfile.TemporaryDirectory(
                    prefix="msc-ingest-review-"
                ) as td:
                    store, review = self._build_store(Path(td))
                    corrected = review.decide_destination(
                        "art_calibration",
                        destination=destination,
                        actor="owner",
                        note="not person scoped",
                    )
                    self.assertEqual(
                        corrected["effective_route"],
                        expected_route,
                    )
                    self.assertIsNone(
                        corrected["effective_person_ref"]
                    )

                    artifact = review.get_artifact(
                        "art_calibration"
                    )
                    self.assertEqual(
                        artifact["classification_person_ref"],
                        "bob",
                    )
                    self.assertIsNone(
                        artifact["effective_person_ref"]
                    )

                    approved = review.decide(
                        "art_calibration",
                        action="approve",
                        actor="owner",
                    )
                    self.assertIsNone(
                        approved["effective_person_ref"]
                    )
                    envelope = review.promotion_for_artifact(
                        "art_calibration"
                    )
                    self.assertIsNone(
                        envelope["approval"][
                            "effective_person_ref"
                        ]
                    )

    def test_ready_queue_pagination_ignores_legacy_approved_rows_without_approval_decision(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))

            # The legacy artifact approve route can mark a row APPROVED without
            # creating an immutable review decision. Such a row is not actually
            # promotable and must not consume a LIMIT/OFFSET slot.
            store.update_artifact_status(
                "art_calibration",
                status="APPROVED",
                disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
                note="legacy approve path without decision",
            )

            store.add_artifact(
                {
                    "id": "art_ready",
                    "job_id": "ing_review_test",
                    "relative_path": "knowledge/ready.json",
                    "sha256": "c" * 64,
                    "size_bytes": 64,
                    "media_type": "application/json",
                    "artifact_type": "knowledge_artifact",
                    "domain": "knowledge",
                    "person_ref": None,
                    "confidence": 0.9,
                    "proposed_route": "knowledge/project/ready",
                    "disposition": "REVIEW_REQUIRED",
                    "status": "STAGED",
                    "staged_path": "/data/staged/ing_review_test/routes/knowledge/ready.json",
                    "reason": "owner review",
                    "metadata": {},
                }
            )
            review.decide("art_ready", action="approve", actor="owner")

            ready = review.ready_for_promotion(limit=1, offset=0)
            self.assertEqual(len(ready), 1)
            self.assertEqual(ready[0]["artifact_id"], "art_ready")

    def test_direct_promotion_lookup_does_not_depend_on_ready_queue_scan(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            _store, review = self._build_store(Path(td))
            review.decide("art_calibration", action="approve", actor="owner")

            original = review.ready_for_promotion
            review.ready_for_promotion = lambda **_kwargs: (_ for _ in ()).throw(
                AssertionError("direct lookup must not scan the capped ready queue")
            )
            try:
                envelope = review.promotion_for_artifact("art_calibration")
            finally:
                review.ready_for_promotion = original
            self.assertEqual(envelope["artifact_id"], "art_calibration")

    def test_people_relationships_can_change_after_approval_and_feed_promotion(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            store, review = self._build_store(Path(td))
            review.decide(
                "art_calibration",
                action="approve",
                actor="owner",
            )

            people = store.replace_artifact_people(
                "art_calibration",
                [
                    {
                        "person_ref": "thor",
                        "relationship_role": "participant",
                        "confidence": 1.0,
                        "source": "owner_review",
                    },
                    {
                        "person_ref": "els",
                        "relationship_role": "subject",
                        "confidence": 1.0,
                        "source": "owner_review",
                    },
                    {
                        "person_ref": "mike",
                        "relationship_role": "mentioned",
                        "confidence": 0.9,
                        "source": "owner_review",
                    },
                ],
                actor="owner",
                note="identified participants after approval",
            )
            self.assertEqual(len(people), 3)

            artifact = review.get_artifact("art_calibration")
            self.assertEqual(artifact["status"], "APPROVED")
            self.assertEqual(
                set(artifact["related_person_refs"]),
                {"thor", "els", "mike"},
            )
            self.assertEqual(artifact["effective_person_ref"], "bob")

            # Remove the classifier's original subject relation and make Els the
            # sole subject. The original immutable classifier person_ref remains
            # available for provenance, but current relationships drive metadata.
            store.replace_artifact_people(
                "art_calibration",
                [
                    {
                        "person_ref": "thor",
                        "relationship_role": "participant",
                        "confidence": 1.0,
                        "source": "owner_review",
                    },
                    {
                        "person_ref": "els",
                        "relationship_role": "subject",
                        "confidence": 1.0,
                        "source": "owner_review",
                    },
                ],
                actor="owner",
                note="corrected people after approval",
            )
            ready = review.ready_for_promotion()
            self.assertEqual(len(ready), 1)
            envelope = ready[0]
            self.assertEqual(
                set(envelope["artifact"]["metadata"]["related_person_refs"]),
                {"thor", "els"},
            )
            self.assertEqual(len(envelope["artifact"]["people"]), 2)
            revisions = store.artifact_people_revisions("art_calibration")
            self.assertEqual(len(revisions), 2)
            events = store.list_events(job_id="ing_review_test")
            self.assertEqual(
                len([e for e in events if e["event_type"] == "ARTIFACT_PEOPLE_UPDATED"]),
                2,
            )

    def test_rejection_removes_artifact_from_ready_queue_and_is_terminal(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            _store, review = self._build_store(Path(td))
            review.decide("art_calibration", action="approve")
            self.assertEqual(len(review.ready_for_promotion()), 1)

            review.decide("art_calibration", action="reject", note="withdraw approval")
            self.assertEqual(review.ready_for_promotion(), [])

            with self.assertRaises(ValueError):
                review.decide("art_calibration", action="approve")

    def test_superseded_artifact_is_terminal_and_cannot_be_resurrected(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-") as td:
            root = Path(td)
            store, review = self._build_store(root)

            replacement_job = "ing_trusted_replacement"
            store.create_job(
                job_id=replacement_job,
                source_name="trusted-package.zip",
                source_path="/drop/trusted-package.zip",
                source_sha256="c" * 64,
                size_bytes=2048,
                source_project="Learning Thor",
            )
            store.add_artifact(
                {
                    "id": "art_trusted",
                    "job_id": replacement_job,
                    "relative_path": "raw_project/calibration/new.json",
                    "sha256": "b" * 64,
                    "size_bytes": 128,
                    "media_type": "application/json",
                    "artifact_type": "knowledge_artifact",
                    "domain": "knowledge",
                    "person_ref": None,
                    "confidence": 0.99,
                    "proposed_route": "knowledge/learning-thor/current",
                    "disposition": "AUTO_STAGE",
                    "status": "STAGED",
                    "staged_path": "/data/staged/ing_trusted/routes/knowledge/new.json",
                    "reason": "trusted package provenance",
                    "metadata": {
                        "package": {
                            "trusted_package_manifest": True,
                            "package_version": "MSC-LT-INGEST-1.0",
                        }
                    },
                }
            )

            superseded = store.supersede_unresolved_by_sha(
                "b" * 64,
                winner_artifact_id="art_trusted",
                winner_job_id=replacement_job,
            )
            self.assertEqual(superseded, ["art_calibration"])

            artifact = review.get_artifact("art_calibration")
            self.assertEqual(artifact["status"], "SUPERSEDED")
            self.assertEqual(
                artifact["disposition"],
                "SUPERSEDED_BY_TRUSTED_PACKAGE",
            )

            for action in ("approve", "reroute", "reject"):
                with self.assertRaisesRegex(ValueError, "superseded artifacts are terminal"):
                    review.decide(
                        "art_calibration",
                        action=action,
                        route="people/bob/revived" if action == "reroute" else None,
                    )

            old_job = store.get_job("ing_review_test")
            self.assertEqual(old_job["status"], "SUPERSEDED")
            self.assertEqual(
                old_job["disposition"],
                "SUPERSEDED_BY_TRUSTED_PACKAGE",
            )
            self.assertEqual(old_job["summary"]["review_required_count"], 0)
            self.assertEqual(old_job["summary"]["superseded_count"], 1)
            queue = store.queue_counts()
            self.assertEqual(queue.get("artifacts_review_required", 0), 0)
            self.assertEqual(
                queue.get("artifacts_superseded_by_trusted_package", 0),
                1,
            )

            events = store.list_events(job_id="ing_review_test")
            self.assertTrue(
                any(event["event_type"] == "JOB_STATE_RECONCILED" for event in events)
            )

    def test_unsafe_reroute_is_rejected(self):
        self.assertEqual(normalize_route("people/alice/growth"), "people/alice/growth")
        with self.assertRaises(ValueError):
            normalize_route("../../somewhere")
        with self.assertRaises(ValueError):
            normalize_route("/absolute/path")


if __name__ == "__main__":
    unittest.main()
