import io
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestResumeTests(unittest.TestCase):
    def test_interrupted_processing_job_resumes_verified_artifacts(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-resume-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
            })
            script = textwrap.dedent(
                r'''
                import io
                import pathlib
                import uuid
                import zipfile
                import msc_ingest_node as n

                drop = pathlib.Path(n.DROP_DIR)
                source = drop / "large-export.zip"
                with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("notes/one.txt", "first artifact")
                    zf.writestr("notes/two.txt", "second artifact")

                source_sha = n.sha256_file(source)
                job_id = "ing_interrupted_test"
                job_root = n.STAGE_DIR / job_id
                job_root.mkdir(parents=True)
                n.STORE.create_job(
                    job_id=job_id,
                    source_name=source.name,
                    source_path=str(source),
                    source_sha256=source_sha,
                    size_bytes=source.stat().st_size,
                    source_project=None,
                )

                work = n.new_work(n.STORE, job_id, job_root)
                digest, size, sample = n._stream_to_work(io.BytesIO(b"first artifact"), work)
                first = n._record_staged_artifact(
                    job_id=job_id,
                    job_root=job_root,
                    relative_path="notes/one.txt",
                    work_path=work,
                    sha256=digest,
                    size_bytes=size,
                    sample_text=sample,
                    manifest=None,
                    metadata={"container": "zip", "simulated_interruption": True},
                )
                first_path = pathlib.Path(first["staged_path"])
                assert first_path.is_file()

                # Simulate a process/container interruption: job remains PROCESSING.
                result = n.process_source(source)
                assert result["deduplicated"] is False, result
                job = result["job"]
                assert job["id"] == job_id, job
                assert job["status"] == "STAGED", job
                assert job["source_project"] == "large-export", job
                assert len(job["artifacts"]) == 2, job
                assert len([a for a in job["artifacts"] if a["relative_path"] == "notes/one.txt"]) == 1
                assert len([a for a in job["artifacts"] if a["relative_path"] == "notes/two.txt"]) == 1

                events = n.STORE.list_events(job_id=job_id, limit=100)
                kinds = [event["event_type"] for event in events]
                assert "JOB_RETRY_STARTED" in kinds, kinds
                assert "ARTIFACT_RESUME_VERIFIED" in kinds, kinds

                again = n.process_source(source)
                assert again["deduplicated"] is True, again
                print("MSC_INGEST_RESUME_PASS")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_RESUME_PASS", result.stdout)


    def test_exact_source_dedupe_preserves_dead_letter_until_explicit_retry(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-dedupe-terminal-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
            })
            for name in (
                "MSC_INGEST_PERSON_STORE_URL",
                "MSC_INGEST_GROWTH_URL",
                "MSC_INGEST_KNOWLEDGE_URL",
                "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
                "MSC_INGEST_ARCHIVE_URL",
            ):
                env.pop(name, None)

            script = textwrap.dedent(
                r'''
                import pathlib

                import msc_ingest_node as n
                from msc_ingest_review import IngestReview

                source = pathlib.Path(n.DROP_DIR) / "person__alice__growth.json"
                source.write_text('{"growth": 42}', encoding="utf-8")

                first = n.process_source(source)
                assert first["deduplicated"] is False, first
                first_job = first["job"]
                assert first_job["status"] == "APPROVED", first_job
                artifact_id = first_job["artifacts"][0]["id"]

                review = IngestReview(n.STORE, reconcile_existing=False)
                before_decisions = review.list_decisions(artifact_id)
                assert len(before_decisions) == 1, before_decisions
                assert before_decisions[0]["actor"] == "msc-auto-router", before_decisions

                queued = n.STORE.queue_projection_job(
                    first_job["id"],
                    reason="exercise terminal projection state",
                    max_attempts=1,
                )
                # Requeueing pending work must not shrink its existing retry budget.
                assert queued["max_attempts"] == 12, queued
                for attempt in range(queued["attempts"] + 1, queued["max_attempts"] + 1):
                    # Advance only the synthetic fixture's due timestamp; all
                    # reservations and acknowledgements use the actual lease path.
                    with n.STORE.connect() as c:
                        c.execute("UPDATE projection_outbox SET next_attempt_at=? WHERE job_id=? AND generation=? AND status='pending'",
                                  ("2000-01-01T00:00:00+00:00", first_job["id"], queued["generation"]))
                    claim = n.STORE.claim_projection(first_job["id"])
                    assert claim and claim["attempts"] == attempt, claim
                    assert n.STORE.begin_projection_dispatch(first_job["id"], claim["generation"], claim["lease_token"]), claim
                    stopped = n.STORE.record_projection_outbox_attempt(
                        first_job["id"],
                        lease_token=claim["lease_token"], reason_code="http_429",
                        generation=queued["generation"],
                        ok=False,
                        error="persistent projection failure",
                        failed_artifact_ids=[artifact_id],
                    )
                    expected = "dead_letter" if attempt == queued["max_attempts"] else "pending"
                    assert stopped["status"] == expected, stopped
                assert stopped["status"] == "dead_letter", stopped
                assert stopped["attempts"] == queued["max_attempts"], stopped
                terminal_generation = stopped["generation"]
                terminal_attempts = stopped["attempts"]

                workflow = n.STORE.workflow_for_artifact(artifact_id)
                assert workflow["work_state"] == "dead_letter", workflow
                assert workflow["stage"] == "projection_handoff_stopped", workflow

                second = n.process_source(source)
                third = n.process_source(source)
                assert second["deduplicated"] is True, second
                assert third["deduplicated"] is True, third

                inventory = n.STORE.projection_outbox_inventory(
                    status="dead_letter",
                    limit=100,
                )
                outbox = next(
                    item for item in inventory["items"]
                    if item["job_id"] == first_job["id"]
                )
                assert outbox["generation"] == terminal_generation, outbox
                assert outbox["attempts"] == terminal_attempts, outbox

                after_workflow = n.STORE.workflow_for_artifact(artifact_id)
                assert after_workflow["work_state"] == "dead_letter", after_workflow
                assert after_workflow["stage"] == "projection_handoff_stopped", after_workflow

                after_decisions = review.list_decisions(artifact_id)
                assert [item["decision_id"] for item in after_decisions] == [
                    item["decision_id"] for item in before_decisions
                ], after_decisions
                print("MSC_INGEST_DEDUPE_TERMINAL_STATE_PASS")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_DEDUPE_TERMINAL_STATE_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
