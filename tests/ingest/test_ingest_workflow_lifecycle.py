import tempfile
import sqlite3
import hashlib
import threading
import unittest
from pathlib import Path

from services.ingest.msc_ingest_store import IngestStore
from services.ingest.msc_ingest_projection_retry import fingerprint


class IngestWorkflowLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = IngestStore(Path(self.temp.name) / "ingest.sqlite3")
        self.store.create_job(
            job_id="job-workflow",
            source_name="source.json",
            source_path="/incoming/source.json",
            source_sha256="a" * 64,
            size_bytes=100,
            source_project="Generic",
        )
        self.store.finish_job("job-workflow",status="STAGED",disposition="AUTO_STAGE",summary={})

    def tearDown(self):
        self.temp.cleanup()

    def add_artifact(
        self,
        artifact_id="artifact-workflow",
        *,
        disposition="REVIEW_REQUIRED",
        status="STAGED",
    ):
        staged = Path(self.temp.name) / (artifact_id + ".json")
        staged.write_bytes(b"fixture" * 7 + b"!")
        self.store.add_artifact(
            {
                "id": artifact_id,
                "job_id": "job-workflow",
                "relative_path": artifact_id + ".json",
                "sha256": hashlib.sha256(staged.read_bytes()).hexdigest(),
                "size_bytes": staged.stat().st_size,
                "staged_path": str(staged),
                "media_type": "application/json",
                "artifact_type": "document",
                "domain": "knowledge",
                "person_ref": None,
                "confidence": 0.8,
                "proposed_route": "knowledge/candidates",
                "disposition": disposition,
                "status": status,
                "reason": "test",
                "metadata": {},
            }
        )

    def leased_attempt(self, job_id, *, generation, ok, error="", failed_artifact_ids=None):
        # Advance the synthetic clock/due row without waiting for real backoff.
        with self.store.connect() as c:
            c.execute("UPDATE projection_outbox SET next_attempt_at='2000-01-01T00:00:00+00:00' WHERE job_id=? AND generation=? AND status='pending'", (job_id,generation))
        lease = self.store.claim_projection(job_id)
        self.assertIsNotNone(lease)
        self.assertEqual(lease["generation"], generation)
        self.assertTrue(self.store.begin_projection_dispatch(job_id,generation,lease["lease_token"]))
        return self.store.record_projection_outbox_attempt(job_id,generation=generation,ok=ok,
            lease_token=lease["lease_token"],reason_code="http_429",failed_artifact_ids=failed_artifact_ids)

    def stopped_generation(self):
        queued=self.store.queue_projection_job("job-workflow",reason="fixture",max_attempts=1)
        stopped=self.leased_attempt("job-workflow",generation=queued["generation"],ok=False)
        self.assertEqual(stopped["status"],"dead_letter")
        return stopped["generation"]

    def authorized_replay(self,generation,key="fixture-replay"):
        snapshot=self.store.projection_replay_snapshot("job-workflow",generation)
        return self.store.authorize_projection_replay("job-workflow",generation,key,fingerprint(snapshot))

    def test_inventory_distinguishes_review_from_projectable_and_project_is_editable(self):
        self.add_artifact(
            artifact_id="artifact-review-inventory",
            disposition="REVIEW_REQUIRED",
            status="STAGED",
        )
        self.add_artifact(
            artifact_id="artifact-projectable-inventory",
            disposition="AUTO_STAGE",
            status="STAGED",
        )
        inventory = self.store.artifact_inventory(limit=20)
        self.assertIn(
            "artifact-review-inventory",
            inventory["review_artifact_ids"],
        )
        self.assertNotIn(
            "artifact-review-inventory",
            inventory["projectable_artifact_ids"],
        )
        self.assertIn(
            "artifact-projectable-inventory",
            inventory["projectable_artifact_ids"],
        )

        updated = self.store.update_job_project(
            "job-workflow",
            "Learning Thor",
            note="owner assigned source project",
        )
        self.assertTrue(updated["project_changed"])
        self.assertEqual(updated["source_project"], "Learning Thor")

    def test_active_queue_drains_after_verified_completion_without_deleting_history(self):
        self.add_artifact()
        initial = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(initial["stage"], "owner_review")
        self.assertEqual(initial["work_state"], "review")
        self.assertEqual(self.store.workflow_counts()["work_active_queue"], 1)

        self.store.update_artifact_status(
            "artifact-workflow",
            status="APPROVED",
            disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
        )
        approved = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(approved["stage"], "ready_for_projection")
        self.assertEqual(approved["work_state"], "active")

        completed = self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
            delta_hash="projection-v1",
        )
        self.assertEqual(completed["work_state"], "completed")
        self.assertIsNotNone(completed["completed_at"])

        active = self.store.workflow_inventory()
        self.assertEqual(active["total"], 0)
        history = self.store.workflow_inventory(include_history=True)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["items"][0]["artifact_id"], "artifact-workflow")
        counts = self.store.workflow_counts()
        self.assertEqual(counts["work_active_queue"], 0)
        self.assertEqual(counts["work_completed"], 1)

    def test_workflow_job_inventory_does_not_let_one_large_job_hide_other_jobs(self):
        self.add_artifact(
            artifact_id="artifact-review",
            disposition="REVIEW_REQUIRED",
            status="STAGED",
        )
        self.add_artifact(
            artifact_id="artifact-active",
            disposition="AUTO_STAGE",
            status="STAGED",
        )
        self.store.create_job(
            job_id="job-second",
            source_name="second.json",
            source_path="/incoming/second.json",
            source_sha256="d" * 64,
            size_bytes=50,
            source_project="Second",
        )
        self.store.add_artifact(
            {
                "id": "artifact-second",
                "job_id": "job-second",
                "relative_path": "second.json",
                "sha256": "e" * 64,
                "size_bytes": 50,
                "media_type": "application/json",
                "artifact_type": "knowledge_artifact",
                "domain": "knowledge",
                "person_ref": None,
                "confidence": 0.9,
                "proposed_route": "knowledge/second",
                "disposition": "AUTO_STAGE",
                "status": "STAGED",
                "staged_path": "/staged/second.json",
                "reason": "test",
                "metadata": {},
            }
        )

        first = self.store.workflow_job_inventory(limit=1, offset=0)
        second = self.store.workflow_job_inventory(limit=1, offset=1)
        self.assertEqual(first["total"], 2)
        self.assertEqual(second["total"], 2)
        ids = {first["jobs"][0]["id"], second["jobs"][0]["id"]}
        self.assertEqual(ids, {"job-workflow", "job-second"})

        combined = self.store.workflow_job_inventory(limit=10)
        by_id = {item["id"]: item for item in combined["jobs"]}
        self.assertEqual(by_id["job-workflow"]["artifact_count"], 2)
        self.assertEqual(by_id["job-workflow"]["active_artifact_count"], 2)
        self.assertEqual(by_id["job-workflow"]["status"], "WORKING + REVIEW")
        self.assertEqual(by_id["job-workflow"]["disposition"], "REVIEW_REQUIRED")
        self.assertEqual(
            by_id["job-workflow"]["summary"]["workflow_states"],
            {"active": 1, "review": 1},
        )

    def test_verified_auto_stage_work_stays_completed_during_parent_reconcile(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
        )
        self.store.reconcile_job("job-workflow")
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(workflow["work_state"], "completed")
        self.assertEqual(workflow["stage"], "verified")
        self.assertEqual(self.store.workflow_inventory()["total"], 0)

    def test_dead_letter_is_not_silently_reopened_by_reconcile(self):
        self.add_artifact(
            disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
            status="APPROVED",
        )
        self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="recycle_limit_reached",
            work_state="dead_letter",
            reason="safety bound reached",
        )
        self.store.reconcile_job("job-workflow")
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(workflow["work_state"], "dead_letter")
        self.assertEqual(workflow["stage"], "recycle_limit_reached")
        self.assertEqual(self.store.workflow_inventory()["total"], 1)
        self.assertEqual(
            self.store.workflow_inventory(include_history=True)["total"],
            0,
        )

    def test_stale_transition_cannot_reopen_terminal_workflow(self):
        self.add_artifact(
            disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
            status="APPROVED",
        )
        generation = self.stopped_generation()
        stopped = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(stopped["work_state"], "dead_letter")

        stale = self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
            reason="stale Master callback",
        )
        self.assertTrue(stale["transition_ignored"])
        self.assertEqual(stale["work_state"], "dead_letter")
        self.assertEqual(stale["stage"], "projection_handoff_stopped")

        with self.assertRaisesRegex(ValueError,"explicit_scoped_replay"):
            self.store.projection_outbox_retry("job-workflow")
        self.authorized_replay(generation)
        reopened = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(reopened["work_state"], "active")

        completed = self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
        )
        self.assertEqual(completed["work_state"], "completed")
        self.assertFalse(completed.get("transition_ignored", False))

    def test_recycle_is_bounded_and_identical_delta_stops_without_looping(self):
        self.add_artifact(disposition="AUTO_STAGE")
        first = self.store.request_artifact_recycle(
            "artifact-workflow",
            reason="new extraction",
            delta_hash="delta-1",
            max_recycles=2,
        )
        self.assertTrue(first["recycle_started"])
        self.assertEqual(first["recycle_count"], 1)
        self.assertEqual(first["pass_no"], 2)

        noop = self.store.request_artifact_recycle(
            "artifact-workflow",
            reason="unchanged extraction",
            delta_hash="delta-1",
            max_recycles=2,
        )
        self.assertFalse(noop["recycle_started"])
        self.assertEqual(noop["recycle_reason"], "no_new_delta")
        self.assertEqual(noop["recycle_count"], 1)
        self.assertEqual(noop["no_op_count"], 1)

        second = self.store.request_artifact_recycle(
            "artifact-workflow",
            reason="new learned routing",
            delta_hash="delta-2",
            max_recycles=2,
        )
        self.assertTrue(second["recycle_started"])
        self.assertEqual(second["recycle_count"], 2)

        stopped = self.store.request_artifact_recycle(
            "artifact-workflow",
            reason="third distinct pass",
            delta_hash="delta-3",
            max_recycles=2,
        )
        self.assertFalse(stopped["recycle_started"])
        self.assertEqual(stopped["recycle_reason"], "recycle_limit_reached")
        self.assertEqual(stopped["work_state"], "dead_letter")
        self.assertEqual(stopped["stage"], "recycle_limit_reached")

    def test_concurrent_recycle_requests_cannot_exceed_safety_bound(self):
        self.add_artifact(disposition="AUTO_STAGE")
        barrier = threading.Barrier(3)
        results = []
        errors = []

        def worker(delta):
            try:
                barrier.wait()
                results.append(
                    self.store.request_artifact_recycle(
                        "artifact-workflow",
                        reason="concurrent request",
                        delta_hash=delta,
                        max_recycles=1,
                    )
                )
            except Exception as exc:
                errors.append(exc)

        threads = [
            threading.Thread(target=worker, args=("delta-a",)),
            threading.Thread(target=worker, args=("delta-b",)),
        ]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(
            len([item for item in results if item["recycle_started"]]),
            1,
        )
        final = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(final["recycle_count"], 1)
        self.assertLessEqual(
            final["recycle_count"],
            final["max_recycles"],
        )
        self.assertEqual(final["work_state"], "dead_letter")
        self.assertEqual(final["stage"], "recycle_limit_reached")

    def test_projection_outbox_dead_letters_one_job_and_owner_retry_recovers_it(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        queued = self.store.queue_projection_job(
            "job-workflow",
            reason="new source",
            max_attempts=2,
        )
        self.assertEqual(queued["status"], "pending")
        self.assertEqual(
            self.store.projection_outbox_counts()[
                "projection_outbox_pending"
            ],
            1,
        )

        first = self.leased_attempt(
            "job-workflow",
            generation=queued["generation"],
            ok=False,
            error="master unavailable",
        )
        self.assertEqual(first["status"], "pending")
        self.assertEqual(first["attempts"], 1)

        stopped = self.leased_attempt(
            "job-workflow",
            generation=queued["generation"],
            ok=False,
            error="master still unavailable",
        )
        self.assertEqual(stopped["status"], "dead_letter")
        self.assertEqual(stopped["attempts"], 2)
        workflow = self.store.workflow_for_artifact(
            "artifact-workflow"
        )
        self.assertEqual(
            workflow["stage"],
            "projection_handoff_stopped",
        )
        self.assertEqual(workflow["work_state"], "dead_letter")

        inventory = self.store.projection_outbox_inventory(
            status="dead_letter"
        )
        self.assertEqual(inventory["total"], 1)
        self.assertEqual(
            inventory["items"][0]["job_id"],
            "job-workflow",
        )

        retried = self.authorized_replay(stopped["generation"])
        self.assertEqual(retried["status"], "pending")
        self.assertEqual(retried["attempts"], 0)
        workflow = self.store.workflow_for_artifact(
            "artifact-workflow"
        )
        self.assertEqual(workflow["stage"], "ready_for_projection")
        self.assertEqual(workflow["work_state"], "active")

        delivered = self.leased_attempt(
            "job-workflow",
            generation=retried["generation"],
            ok=True,
        )
        self.assertEqual(delivered["status"], "delivered")
        self.assertIsNotNone(delivered["delivered_at"])

    def test_projection_retry_reopens_workflows_before_queueing_generation(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        generation=self.stopped_generation()
        receipt=self.authorized_replay(generation)
        self.assertEqual(receipt["generation"],generation+1)
        self.assertEqual(receipt["status"],"pending")
        workflow=self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual((workflow["stage"],workflow["work_state"]),("ready_for_projection","active"))
        self.assertTrue(receipt["prior_failure_preserved"])

    def test_projection_retry_queue_failure_restores_stopped_workflow(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        generation=self.stopped_generation()
        snapshot=self.store.projection_replay_snapshot("job-workflow",generation)
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fixture_fault BEFORE UPDATE ON artifact_workflow
                WHEN NEW.work_state='active' BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError,"fixture fault"):
            self.store.authorize_projection_replay("job-workflow",generation,"fixture-fault",fingerprint(snapshot))
        self.assertEqual(self.store.projection_replay_snapshot("job-workflow",generation),snapshot)
        with self.store.connect() as c:
            c.execute("DROP TRIGGER fixture_fault")
        self.assertEqual(self.authorized_replay(generation)["status"],"pending")

    def test_projection_retry_queue_failure_does_not_clobber_concurrent_transition(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        generation=self.stopped_generation()
        snapshot=self.store.projection_replay_snapshot("job-workflow",generation)
        # An independently changed source revision invalidates the old preview.
        with self.store.connect() as c:
            c.execute("UPDATE artifacts SET sha256=? WHERE id='artifact-workflow'",("c"*64,))
        with self.assertRaisesRegex(ValueError,"stale_replay_preview"):
            self.store.authorize_projection_replay("job-workflow",generation,"stale-fixture",fingerprint(snapshot))
        self.assertEqual(self.store.workflow_for_artifact("artifact-workflow")["work_state"],"dead_letter")
        self.assertEqual(self.store.projection_outbox_inventory(status="dead_letter")["total"],1)

    def test_projection_dead_letter_targets_only_failed_artifacts(self):
        self.add_artifact(
            artifact_id="artifact-failed",
            disposition="AUTO_STAGE",
            status="STAGED",
        )
        self.add_artifact(
            artifact_id="artifact-review-sibling",
            disposition="REVIEW_REQUIRED",
            status="STAGED",
        )
        self.add_artifact(
            artifact_id="artifact-active-sibling",
            disposition="AUTO_STAGE",
            status="STAGED",
        )
        queued = self.store.queue_projection_job(
            "job-workflow",
            reason="mixed job projection",
            max_attempts=1,
        )
        stopped = self.leased_attempt(
            "job-workflow",
            generation=queued["generation"],
            ok=False,
            error="one artifact failed",
            failed_artifact_ids=["artifact-failed"],
        )
        self.assertEqual(stopped["status"], "dead_letter")

        failed = self.store.workflow_for_artifact("artifact-failed")
        review = self.store.workflow_for_artifact(
            "artifact-review-sibling"
        )
        active = self.store.workflow_for_artifact(
            "artifact-active-sibling"
        )
        self.assertEqual(failed["work_state"], "dead_letter")
        self.assertEqual(
            failed["stage"],
            "projection_handoff_stopped",
        )
        self.assertEqual(review["work_state"], "review")
        self.assertEqual(review["stage"], "owner_review")
        self.assertEqual(active["work_state"], "active")
        self.assertNotEqual(
            active["stage"],
            "projection_handoff_stopped",
        )

    def test_job_level_projection_failure_never_dead_letters_review_siblings(self):
        self.add_artifact(
            artifact_id="artifact-active",
            disposition="AUTO_STAGE",
            status="STAGED",
        )
        self.add_artifact(
            artifact_id="artifact-review",
            disposition="REVIEW_REQUIRED",
            status="STAGED",
        )
        queued = self.store.queue_projection_job(
            "job-workflow",
            reason="transport failure",
            max_attempts=1,
        )
        self.leased_attempt(
            "job-workflow",
            generation=queued["generation"],
            ok=False,
            error="master unavailable",
            failed_artifact_ids=[],
        )
        active = self.store.workflow_for_artifact("artifact-active")
        review = self.store.workflow_for_artifact("artifact-review")
        self.assertEqual(active["work_state"], "dead_letter")
        self.assertEqual(review["work_state"], "review")
        self.assertEqual(review["stage"], "owner_review")

    def test_stale_projection_ack_cannot_deliver_newer_generation(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        first = self.store.queue_projection_job(
            "job-workflow",
            reason="generation one",
        )
        second = self.store.queue_projection_job(
            "job-workflow",
            reason="generation two",
        )
        self.assertGreater(second["generation"], first["generation"])

        stale = self.store.record_projection_outbox_attempt(
            "job-workflow",
            generation=first["generation"],
            ok=False,
            error="stale generation must not stop current work",
            failed_artifact_ids=["artifact-workflow"],
        )
        self.assertTrue(stale["acknowledgement_ignored"])
        self.assertEqual(stale["generation"], second["generation"])
        self.assertEqual(stale["status"], "pending")
        self.assertIsNone(stale["delivered_at"])
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertNotEqual(workflow["work_state"], "dead_letter")
        self.assertNotEqual(workflow["stage"], "projection_handoff_stopped")

        delivered = self.leased_attempt(
            "job-workflow",
            generation=second["generation"],
            ok=True,
        )
        self.assertEqual(delivered["status"], "delivered")
        self.assertEqual(delivered["generation"], second["generation"])
        self.assertIsNotNone(delivered["delivered_at"])

    def test_background_bootstrap_enqueues_preexisting_projectable_work(self):
        self.add_artifact(disposition="AUTO_STAGE", status="STAGED")
        db_path = self.store.db_path
        with self.store.connect() as c:
            c.execute(
                "DELETE FROM projection_outbox WHERE job_id=?",
                ("job-workflow",),
            )
            c.execute(
                "DELETE FROM artifact_workflow WHERE artifact_id=?",
                ("artifact-workflow",),
            )

        restarted = IngestStore(db_path)
        self.assertEqual(
            restarted.projection_outbox_due(limit=20),
            [],
            "constructor must not perform historical data backfill",
        )
        self.assertIsNone(
            restarted.workflow_for_artifact("artifact-workflow"),
            "constructor must remain bounded to schema initialization",
        )

        first = restarted.bootstrap_legacy_workflow_batch(limit=10)
        self.assertTrue(first["complete"], first)
        self.assertEqual(first["inserted_workflow"], 1)
        self.assertEqual(first["inserted_outbox"], 1)

        due = restarted.projection_outbox_due(limit=20)
        item = next(
            row for row in due
            if row["job_id"] == "job-workflow"
        )
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["generation"], 1)
        self.assertIn("background migration", item["reason"])

        second = restarted.bootstrap_legacy_workflow_batch(limit=10)
        self.assertTrue(second["complete"], second)
        self.assertEqual(second["inserted_workflow"], 0)
        self.assertEqual(second["inserted_outbox"], 0)

    def test_automatic_people_recycle_uses_same_signature_as_explicit_recycle(self):
        self.add_artifact(
            disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
            status="APPROVED",
        )
        self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
        )
        self.store.replace_artifact_people(
            "artifact-workflow",
            [{
                "person_ref": "person-alice",
                "relationship_role": "subject",
                "confidence": 1.0,
                "source": "owner_review",
            }],
            actor="owner",
            note="resolved identity",
        )
        workflow = self.store.workflow_for_artifact(
            "artifact-workflow"
        )
        expected = self.store.artifact_recycle_signature(
            "artifact-workflow"
        )
        self.assertEqual(workflow["last_delta_hash"], expected)

        repeated = self.store.request_artifact_recycle(
            "artifact-workflow",
            reason="explicit unchanged recycle",
            delta_hash=expected,
        )
        self.assertFalse(repeated["recycle_started"])
        self.assertEqual(repeated["recycle_reason"], "no_new_delta")
        self.assertEqual(repeated["recycle_count"], 1)

    def test_unchanged_metadata_does_not_recycle_or_queue_projection(self):
        self.add_artifact(
            status="APPROVED",
            disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
        )
        self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
        )
        artifact = self.store.get_job(
            "job-workflow",
            include_artifacts=True,
        )["artifacts"][0]
        original_queue = self.store.queue_projection_job
        calls = []

        def record_queue(*args, **kwargs):
            calls.append((args, kwargs))
            return original_queue(*args, **kwargs)

        self.store.queue_projection_job = record_queue
        try:
            unchanged = self.store.replace_artifact_metadata(
                "artifact-workflow",
                dict(artifact.get("metadata") or {}),
                note="deterministic reanalysis produced identical metadata",
            )
        finally:
            self.store.queue_projection_job = original_queue

        self.assertFalse(unchanged["metadata_changed"])
        self.assertEqual(calls, [])
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(workflow["work_state"], "completed")
        self.assertEqual(workflow["stage"], "verified")

    def test_completed_artifact_reopens_when_people_assignment_changes(self):
        self.add_artifact(status="APPROVED", disposition="APPROVED_FOR_DOWNSTREAM_IMPORT")
        self.store.transition_artifact_workflow(
            "artifact-workflow",
            stage="verified",
            work_state="completed",
            delta_hash="projection-v1",
        )

        self.store.replace_artifact_people(
            "artifact-workflow",
            [
                {
                    "person_ref": "person-alice",
                    "relationship_role": "subject",
                    "confidence": 1.0,
                    "source": "owner_review",
                }
            ],
            actor="owner",
            note="resolved identity",
        )
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(workflow["work_state"], "active")
        self.assertEqual(workflow["stage"], "recycle_pending")
        self.assertEqual(workflow["recycle_count"], 1)
        self.assertEqual(workflow["pass_no"], 2)

    def test_rejected_artifact_retires_from_active_queue(self):
        self.add_artifact()
        self.store.update_artifact_status(
            "artifact-workflow",
            status="REJECTED",
            disposition="REJECTED",
        )
        workflow = self.store.workflow_for_artifact("artifact-workflow")
        self.assertEqual(workflow["work_state"], "retired")
        self.assertEqual(workflow["stage"], "retired")
        self.assertEqual(self.store.workflow_inventory()["total"], 0)
        self.assertEqual(
            self.store.workflow_inventory(include_history=True)["total"],
            1,
        )


if __name__ == "__main__":
    unittest.main()
