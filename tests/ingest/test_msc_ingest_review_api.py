import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestReviewApiTests(unittest.TestCase):
    def test_http_reroute_approve_and_ready_envelope(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-api-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )

            script = textwrap.dedent(
                r'''
                import json
                import threading
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                runtime.STORE.create_job(
                    job_id="ing_api_test",
                    source_name="project-export.zip",
                    source_path="/drop/project-export.zip",
                    source_sha256="c" * 64,
                    size_bytes=2048,
                    source_project="Project-Y",
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "art_api_growth",
                        "job_id": "ing_api_test",
                        "relative_path": "growth/alice.json",
                        "sha256": "d" * 64,
                        "size_bytes": 256,
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.80,
                        "proposed_route": "people/alice/growth/alice.json",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": "/data/staged/ing_api_test/routes/people/alice/growth/alice.json",
                        "reason": "test fixture",
                        "metadata": {},
                    }
                )
                runtime.STORE.finish_job(
                    "ing_api_test",
                    status="STAGED",
                    disposition="REVIEW_REQUIRED",
                    summary={"authoritative_write_performed": False},
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def post(path, payload):
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as response:
                        return json.load(response)

                def get(path):
                    with urllib.request.urlopen(base + path, timeout=3) as response:
                        return json.load(response)

                try:
                    jobs_page = get("/api/ingest/jobs?limit=1&offset=0")
                    assert jobs_page["ok"], jobs_page
                    assert jobs_page["total"] == 1, jobs_page
                    assert jobs_page["jobs"][0]["id"] == "ing_api_test", jobs_page
                    assert jobs_page["next_offset"] is None, jobs_page
                    assert jobs_page["complete"] is True, jobs_page

                    inventory = get("/api/ingest/inventory?limit=1&offset=0")
                    assert inventory["ok"], inventory
                    assert inventory["total"] == 1, inventory
                    assert inventory["artifact_ids"] == ["art_api_growth"], inventory
                    assert inventory["complete"] is True, inventory

                    reroute = post(
                        "/api/ingest/artifacts/art_api_growth/decision",
                        {
                            "action": "reroute",
                            "route": "people/alice/growth/imported/alice.json",
                            "actor": "control-center-test",
                        },
                    )
                    assert reroute["ok"], reroute
                    assert reroute["artifact"]["status"] == "STAGED", reroute
                    assert reroute["artifact"]["effective_route"].endswith("imported/alice.json")

                    approved = post(
                        "/api/ingest/artifacts/art_api_growth/approve",
                        {"actor": "control-center-test", "note": "looks correct"},
                    )
                    assert approved["ok"], approved
                    assert approved["artifact"]["status"] == "APPROVED", approved

                    ready = get("/api/ingest/ready")
                    assert ready["ok"], ready
                    assert ready["authoritative_writes"] is False, ready
                    assert len(ready["envelopes"]) == 1, ready
                    envelope = ready["envelopes"][0]
                    assert envelope["artifact_id"] == "art_api_growth", envelope
                    assert envelope["approval"]["effective_person_ref"] == "alice", envelope
                    assert envelope["authoritative_write_performed"] is False, envelope

                    detail = get("/api/ingest/artifacts/art_api_growth")
                    assert len(detail["artifact"]["latest_decision"]["decision_id"]) > 10

                    api.DELIVERY._insert_attempt(
                        envelope,
                        adapter_id="growth-engine",
                        endpoint="http://growth.invalid/import",
                        status="DELIVERED",
                        receipt_id="receipt-api-test",
                        response={"ok": True, "receipt_id": "receipt-api-test"},
                    )
                    after_delivery = get("/api/ingest/ready")
                    assert after_delivery["ok"], after_delivery
                    assert after_delivery["envelopes"] == [], after_delivery
                    assert api.DELIVERY.is_delivered(envelope) is True

                    # Approval/delivery must not freeze identity metadata. Add a
                    # second participant after delivery and verify the exact
                    # promotion envelope becomes pending again as a new revision.
                    people_update = post(
                        "/api/ingest/artifacts/art_api_growth/people",
                        {
                            "actor": "control-center-test",
                            "note": "identified Bob after approval",
                            "people": [
                                {
                                    "person_ref": "alice",
                                    "relationship_role": "subject",
                                    "confidence": 1.0,
                                    "source": "owner_review",
                                },
                                {
                                    "person_ref": "bob",
                                    "relationship_role": "participant",
                                    "confidence": 1.0,
                                    "source": "owner_review",
                                },
                            ],
                        },
                    )
                    assert people_update["ok"], people_update
                    assert people_update["artifact"]["status"] == "APPROVED", people_update
                    assert {
                        p["person_ref"]
                        for p in people_update["artifact"]["people"]
                    } == {"alice", "bob"}, people_update

                    revised_ready = get("/api/ingest/ready")
                    assert revised_ready["ok"], revised_ready
                    assert len(revised_ready["envelopes"]) == 1, revised_ready
                    revised = revised_ready["envelopes"][0]
                    assert {
                        p["person_ref"]
                        for p in revised["artifact"]["people"]
                    } == {"alice", "bob"}, revised
                    assert set(
                        revised["artifact"]["metadata"]["related_person_refs"]
                    ) == {"alice", "bob"}, revised
                    assert api.DELIVERY.is_delivered(revised) is False
                    print("MSC_INGEST_REVIEW_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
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
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_REVIEW_API_PASS", result.stdout)


    def test_review_update_can_route_to_activated_system_and_fix_project_type(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-review-update-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )
            script = textwrap.dedent(
                r"""
                import json
                import threading
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                runtime.STORE.create_job(
                    job_id="job-review-update",
                    source_name="conversation.json",
                    source_path="/drop/conversation.json",
                    source_sha256="a" * 64,
                    size_bytes=100,
                    source_project=None,
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "artifact-review-update",
                        "job_id": "job-review-update",
                        "relative_path": "conversation.json",
                        "sha256": "b" * 64,
                        "size_bytes": 50,
                        "media_type": "application/json",
                        "artifact_type": "unknown_artifact",
                        "domain": "knowledge",
                        "person_ref": None,
                        "confidence": 0.7,
                        "proposed_route": "review/unclassified",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": "/data/staged/job-review-update/conversation.json",
                        "reason": "owner review",
                        "metadata": {},
                    }
                )
                runtime.STORE.finish_job(
                    "job-review-update",
                    status="STAGED",
                    disposition="REVIEW_REQUIRED",
                    summary={},
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def post(path, payload):
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as response:
                        return json.load(response)

                def get(path):
                    with urllib.request.urlopen(base + path, timeout=3) as response:
                        return json.load(response)

                try:
                    created = post(
                        "/api/ingest/adapters",
                        {
                            "adapter_id": "system-conversation-decoder",
                            "title": "Conversation Decoder",
                            "endpoint": "http://decoder.internal/ingest",
                            "domains": [],
                            "route_prefixes": ["system/system-conversation-decoder"],
                            "description": "explicit owner-activated system route",
                            "enabled": True,
                        },
                    )
                    assert created["ok"], created

                    routing = get("/api/ingest/routing-options")
                    option = next(
                        x
                        for x in routing["destinations"]
                        if x["destination"] == "system:system-conversation-decoder"
                    )
                    assert option["system_adapter"] is True, option
                    assert option["route_prefix"] == "system/system-conversation-decoder", option

                    updated = post(
                        "/api/ingest/artifacts/artifact-review-update/review-update",
                        {
                            "actor": "owner-admin",
                            "destination": "system:system-conversation-decoder",
                            "artifact_type": "decoded_conversation",
                            "source_project": "Learning Thor",
                            "reanalyze": False,
                            "approve": False,
                        },
                    )
                    assert updated["ok"], updated
                    assert updated["artifact"]["effective_route"] == "system/system-conversation-decoder", updated
                    assert updated["artifact"]["effective_artifact_type"] == "decoded_conversation", updated
                    assert updated["artifact"]["artifact_type_override"] == "decoded_conversation", updated
                    assert updated["job"]["source_project"] == "Learning Thor", updated
                    print("MSC_INGEST_REVIEW_UPDATE_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
                """
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(
                result.returncode,
                0,
                msg=result.stdout + result.stderr,
            )
            self.assertIn("MSC_INGEST_REVIEW_UPDATE_PASS", result.stdout)

    def test_people_update_exposes_recycle_dead_letter_workflow(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-api-dead-letter-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )
            script = textwrap.dedent(
                r'''
                import json
                import threading
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                runtime.STORE.create_job(
                    job_id="job-dead-letter",
                    source_name="approved.json",
                    source_path="/drop/approved.json",
                    source_sha256="a" * 64,
                    size_bytes=100,
                    source_project="Project",
                )
                runtime.STORE.add_artifact(
                    {
                        "id": "artifact-dead-letter",
                        "job_id": "job-dead-letter",
                        "relative_path": "approved.json",
                        "sha256": "b" * 64,
                        "size_bytes": 50,
                        "media_type": "application/json",
                        "artifact_type": "knowledge_artifact",
                        "domain": "knowledge",
                        "person_ref": "alice",
                        "confidence": 1.0,
                        "proposed_route": "knowledge/alice",
                        "disposition": "APPROVED_FOR_DOWNSTREAM_IMPORT",
                        "status": "APPROVED",
                        "staged_path": "/data/staged/approved.json",
                        "reason": "fixture",
                        "metadata": {},
                    }
                )
                runtime.STORE.finish_job(
                    "job-dead-letter",
                    status="APPROVED",
                    disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
                    summary={},
                )
                runtime.STORE.transition_artifact_workflow(
                    "artifact-dead-letter",
                    stage="verified",
                    work_state="completed",
                    delta_hash="prior-delta",
                )
                with runtime.STORE.connect() as con:
                    con.execute(
                        """
                        UPDATE artifact_workflow
                        SET recycle_count=1,max_recycles=1
                        WHERE artifact_id=?
                        """,
                        ("artifact-dead-letter",),
                    )

                server = runtime.ThreadingHTTPServer(
                    ("127.0.0.1", 0),
                    api.Handler,
                )
                thread = threading.Thread(
                    target=server.serve_forever,
                    daemon=True,
                )
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                try:
                    req = urllib.request.Request(
                        base + "/api/ingest/artifacts/artifact-dead-letter/people",
                        data=json.dumps(
                            {
                                "actor": "owner",
                                "people": [
                                    {
                                        "person_ref": "alice",
                                        "relationship_role": "subject",
                                        "confidence": 1.0,
                                        "source": "owner_review",
                                    },
                                    {
                                        "person_ref": "bob",
                                        "relationship_role": "participant",
                                        "confidence": 1.0,
                                        "source": "owner_review",
                                    },
                                ],
                            }
                        ).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as response:
                        payload = json.load(response)
                    assert payload["ok"], payload
                    assert payload["workflow"]["work_state"] == "dead_letter", payload
                    assert payload["workflow"]["stage"] == "recycle_limit_reached", payload
                    assert payload["handoff"]["automatic"] is True, payload
                    assert payload["handoff"]["attempted"] is False, payload
                    assert payload["handoff"]["state"] == "WORKFLOW_STOPPED", payload
                    print("MSC_INGEST_DEAD_LETTER_RESPONSE_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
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
            self.assertEqual(
                result.returncode,
                0,
                msg=result.stdout + result.stderr,
            )
            self.assertIn(
                "MSC_INGEST_DEAD_LETTER_RESPONSE_PASS",
                result.stdout,
            )


if __name__ == "__main__":
    unittest.main()
