import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestAdapterRegistryApiTests(unittest.TestCase):
    def test_http_adapter_add_edit_and_disable(self):
        with tempfile.TemporaryDirectory(prefix="msc-adapter-api-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            for name in (
                "MSC_INGEST_PERSON_STORE_URL",
                "MSC_INGEST_GROWTH_URL",
                "MSC_INGEST_KNOWLEDGE_URL",
                "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
                "MSC_INGEST_FINANCIAL_CANDIDATE_URL",
                "MSC_INGEST_MEDICAL_CANDIDATE_URL",
                "MSC_INGEST_CALENDAR_CANDIDATE_URL",
                "MSC_INGEST_RELATIONAL_CANDIDATE_URL",
                "MSC_INGEST_ARCHIVE_URL",
            ):
                env.pop(name, None)
            script = textwrap.dedent(r"""
                import hashlib
                import json
                import threading
                import time
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def request(method, path, payload=None):
                    data = None if payload is None else json.dumps(payload).encode()
                    req = urllib.request.Request(
                        base + path,
                        data=data,
                        headers={"Content-Type":"application/json"} if data is not None else {},
                        method=method,
                    )
                    with urllib.request.urlopen(req, timeout=3) as response:
                        return response.status, json.load(response)

                try:
                    status, created = request("POST", "/api/ingest/adapters", {
                        "adapter_id": "relationship-engine",
                        "title": "Relationship Engine",
                        "endpoint": "http://relationship.internal/ingest",
                        "domains": ["relationship"],
                        "route_prefixes": ["relationship"],
                        "description": "Owner-managed specialist lane.",
                        "enabled": True,
                    })
                    assert status == 201, (status, created)
                    assert created["adapter"]["configured"] is True, created
                    assert created["adapter"]["endpoint_source"] == "registry", created

                    status, listed = request("GET", "/api/ingest/adapters")
                    assert status == 200, (status, listed)
                    row = next(x for x in listed["adapters"] if x["adapter_id"] == "relationship-engine")
                    assert row["endpoint"] == "http://relationship.internal/ingest", row

                    status, edited = request("POST", "/api/ingest/adapters/relationship-engine", {
                        "title": "Relationship Engine v2",
                        "endpoint": "http://relationship-v2.internal/import",
                        "domains": ["relationship", "relational"],
                        "route_prefixes": ["relationship", "relational"],
                        "description": "Remapped lane.",
                        "enabled": True,
                    })
                    assert status == 200, (status, edited)
                    assert edited["adapter"]["endpoint"] == "http://relationship-v2.internal/import", edited
                    assert "relational" in edited["adapter"]["domains"], edited

                    status, disabled = request("DELETE", "/api/ingest/adapters/relationship-engine")
                    assert status == 200, (status, disabled)
                    assert disabled["adapter"]["enabled"] is False, disabled
                    assert disabled["adapter"]["configured"] is False, disabled

                    raw = b'{"growth": true, "person": "alice"}'
                    staged = runtime.STAGE_DIR / "adapter-retry-growth.json"
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    staged.write_bytes(raw)
                    digest = hashlib.sha256(raw).hexdigest()
                    runtime.STORE.create_job(
                        job_id="adapter-retry-job",
                        source_name="adapter-retry.json",
                        source_path="/drop/adapter-retry.json",
                        source_sha256="a" * 64,
                        size_bytes=len(raw),
                        source_project="Adapter Retry",
                    )
                    runtime.STORE.add_artifact({
                        "id": "adapter-retry-artifact",
                        "job_id": "adapter-retry-job",
                        "relative_path": "people/alice/growth.json",
                        "sha256": digest,
                        "size_bytes": len(raw),
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.99,
                        "proposed_route": "growth/alice",
                        "disposition": "AUTO_STAGE",
                        "status": "STAGED",
                        "staged_path": str(staged),
                        "reason": "adapter retry regression",
                        "metadata": {},
                    })
                    runtime.STORE.finish_job(
                        "adapter-retry-job",
                        status="STAGED",
                        disposition="AUTO_STAGE",
                        summary={"authoritative_write_performed": False},
                    )
                    blocked = api.auto_resolve_job(
                        runtime.STORE,
                        "adapter-retry-job",
                    )
                    assert blocked["handoff"]["status"] == "BLOCKED", blocked
                    # Explicit synthetic destination contract; no external network calls.
                    import hmac
                    import os
                    import msc_ingest_delivery as delivery_module
                    from msc_ingest_handoff_contract import SCHEMA, RECEIPT_SCHEMA, identity
                    from msc_ingest_delivery_recovery import sha
                    token="fixture-token-"+"t"*32
                    signing="fixture-key-"+"s"*32
                    endpoint="http://growth-specialist.internal/import"
                    os.environ["MSC_INGEST_DESTINATION_TOKEN_FIXTURE"]=token
                    os.environ["MSC_INGEST_RECEIPT_KEY_FIXTURE"]=signing
                    os.environ["MSC_INGEST_HANDOFF_CONTRACTS"]=json.dumps({"growth-specialist":{
                        "endpoint":endpoint,"capability_url":endpoint+"/capability",
                        "token_env":"MSC_INGEST_DESTINATION_TOKEN_FIXTURE",
                        "receipt_key_env":"MSC_INGEST_RECEIPT_KEY_FIXTURE","allow_internal_http":True}})
                    def capability(url,payload,timeout,*,method,headers):
                        assert url==endpoint+"/capability" and payload is None and method=="GET"
                        assert headers["Authorization"]=="Bearer "+token
                        return {"schema":SCHEMA,"adapter_id":"growth-specialist","authenticated":True,
                            "mode":"HANDOFF_ONLY","receipt_schema":RECEIPT_SCHEMA,"atomic_idempotency":True,
                            "authoritative_write_permitted":False}
                    def transport(url,payload,timeout):
                        assert url==endpoint
                        receipt={"schema":RECEIPT_SCHEMA,"ok":True,"mode":"HANDOFF_ONLY",
                            "authoritative_write_performed":False,
                            "receipt_id":"fixture-"+sha(payload),**identity(payload,sha(payload))}
                        receipt["receipt_signature"]=hmac.new(signing.encode(),
                            json.dumps(receipt,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),
                            hashlib.sha256).hexdigest()
                        return receipt
                    delivery_module.request_json=capability
                    api.DELIVERY.transport=transport
                    api.DELIVERY._custom_transport=True

                    status, resumed = request("POST", "/api/ingest/adapters", {
                        "adapter_id": "growth-specialist",
                        "title": "Growth Specialist",
                        "endpoint": "http://growth-specialist.internal/import",
                        "domains": [],
                        "route_prefixes": ["growth/alice"],
                        "description": "Specific lane that should resume approved work.",
                        "enabled": True,
                    })
                    assert status == 201, (status, resumed)
                    assert resumed["handoff_retry_scheduled"] is True, resumed

                    deadline = time.time() + 3
                    retry_envelope = api.REVIEW.promotion_for_artifact(
                        "adapter-retry-artifact"
                    )
                    while (
                        time.time() < deadline
                        and not api.DELIVERY.is_delivered(retry_envelope)
                    ):
                        time.sleep(0.02)
                    assert api.DELIVERY.is_delivered(retry_envelope), (
                        api.DELIVERY.list_attempts(
                            artifact_id="adapter-retry-artifact",
                            limit=20,
                        )
                    )
                    attempts = api.DELIVERY.list_attempts(
                        artifact_id="adapter-retry-artifact",
                        limit=20,
                    )
                    delivered = next(
                        x for x in attempts if x["status"] == "DELIVERED"
                    )
                    assert delivered["adapter_id"] == "growth-specialist", delivered

                    deadline = time.time() + 3
                    handoff = {}
                    while time.time() < deadline:
                        handoff = (
                            runtime.STORE.get_job("adapter-retry-job") or {}
                        ).get("summary", {}).get("handoff", {})
                        if handoff.get("status") == "DELIVERED":
                            break
                        time.sleep(0.02)
                    assert handoff["status"] == "DELIVERED", handoff
                    assert handoff["delivered_count"] == 1, handoff
                    assert handoff["blocked_count"] == 0, handoff

                    raw2 = b'{"growth": true, "person": "alice", "new": true}'
                    staged2 = runtime.STAGE_DIR / "adapter-ready-growth.json"
                    staged2.write_bytes(raw2)
                    digest2 = hashlib.sha256(raw2).hexdigest()
                    runtime.STORE.create_job(
                        job_id="adapter-ready-job",
                        source_name="adapter-ready.json",
                        source_path="/drop/adapter-ready.json",
                        source_sha256="b" * 64,
                        size_bytes=len(raw2),
                        source_project="Adapter Retry",
                    )
                    runtime.STORE.add_artifact({
                        "id": "adapter-ready-artifact",
                        "job_id": "adapter-ready-job",
                        "relative_path": "people/alice/growth-new.json",
                        "sha256": digest2,
                        "size_bytes": len(raw2),
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.99,
                        "proposed_route": "growth/alice/new",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": str(staged2),
                        "reason": "ready queue pagination regression",
                        "metadata": {},
                    })
                    runtime.STORE.finish_job(
                        "adapter-ready-job",
                        status="STAGED",
                        disposition="REVIEW_REQUIRED",
                        summary={"authoritative_write_performed": False},
                    )
                    api.REVIEW.decide(
                        "adapter-ready-artifact",
                        action="approve",
                        actor="owner-test",
                    )
                    ready = api._ready_rows(limit=1)
                    assert len(ready) == 1, ready
                    assert ready[0]["artifact_id"] == "adapter-ready-artifact", ready

                    raw3 = b'{"growth": true, "person": "alice", "auto": true}'
                    staged3 = runtime.STAGE_DIR / "adapter-auto-growth.json"
                    staged3.write_bytes(raw3)
                    digest3 = hashlib.sha256(raw3).hexdigest()
                    runtime.STORE.create_job(
                        job_id="adapter-auto-job",
                        source_name="adapter-auto.json",
                        source_path="/drop/adapter-auto.json",
                        source_sha256="c" * 64,
                        size_bytes=len(raw3),
                        source_project="Adapter Retry",
                    )
                    runtime.STORE.add_artifact({
                        "id": "adapter-auto-artifact",
                        "job_id": "adapter-auto-job",
                        "relative_path": "people/alice/growth-auto.json",
                        "sha256": digest3,
                        "size_bytes": len(raw3),
                        "media_type": "application/json",
                        "artifact_type": "growth_data",
                        "domain": "growth",
                        "person_ref": "alice",
                        "confidence": 0.99,
                        "proposed_route": "growth/alice/auto",
                        "disposition": "REVIEW_REQUIRED",
                        "status": "STAGED",
                        "staged_path": str(staged3),
                        "reason": "automatic approved handoff regression",
                        "metadata": {},
                    })
                    runtime.STORE.finish_job(
                        "adapter-auto-job",
                        status="STAGED",
                        disposition="REVIEW_REQUIRED",
                        summary={"authoritative_write_performed": False},
                    )
                    status, approved = request(
                        "POST",
                        "/api/ingest/artifacts/adapter-auto-artifact/approve",
                        {"actor": "owner-test", "note": "approved for configured lane"},
                    )
                    assert status == 200, (status, approved)
                    assert approved["ok"] is True, approved
                    assert approved["handoff"]["automatic"] is True, approved
                    assert approved["handoff"]["attempted"] is True, approved
                    assert approved["handoff"]["ok"] is True, approved
                    assert approved["handoff"]["state"] == "DELIVERED", approved
                    auto_envelope = api.REVIEW.promotion_for_artifact(
                        "adapter-auto-artifact"
                    )
                    assert api.DELIVERY.is_delivered(auto_envelope), approved

                    status, people_revised = request(
                        "POST",
                        "/api/ingest/artifacts/adapter-auto-artifact/people",
                        {
                            "actor": "owner-test",
                            "note": "add participant after approval",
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
                    assert status == 200, (status, people_revised)
                    assert people_revised["handoff"]["automatic"] is True, people_revised
                    revised_auto = api.REVIEW.promotion_for_artifact("adapter-auto-artifact")
                    # A revised envelope may not silently reuse a receipt or duplicate
                    # an already delivered effect without explicit reconciliation.
                    assert not api.DELIVERY.is_delivered(revised_auto), people_revised
                    delivered_revisions = [
                        item for item in api.DELIVERY.list_attempts(
                            artifact_id="adapter-auto-artifact",limit=20)
                        if item["status"] == "DELIVERED"
                    ]
                    assert len(delivered_revisions) == 1, delivered_revisions

                    print("MSC_ADAPTER_REGISTRY_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_ADAPTER_REGISTRY_API_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
