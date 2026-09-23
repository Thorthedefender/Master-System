import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import server_runtime
from services.generation.msc_generation_provider import (
    GenerationProviderRegistry,
    ProviderConfig,
)
from services.generation.msc_generation_store import GenerationStore


class _ProviderHandler(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        self.__class__.received.append({
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "payload": payload,
        })
        body = json.dumps({
            "ok": True,
            "status": "completed",
            "provider_job_ref": "provider-job-1",
            "output_refs": ["file:///outputs/result.txt"],
            "metadata": {"engine": "ci-provider"},
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class GenerationProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider_server = ThreadingHTTPServer(("127.0.0.1", 0), _ProviderHandler)
        cls.provider_thread = threading.Thread(target=cls.provider_server.serve_forever, daemon=True)
        cls.provider_thread.start()
        host, port = cls.provider_server.server_address
        cls.endpoint = f"http://{host}:{port}/generate"

    @classmethod
    def tearDownClass(cls):
        cls.provider_server.shutdown()
        cls.provider_server.server_close()
        cls.provider_thread.join(timeout=3)

    def setUp(self):
        _ProviderHandler.received = []

    def test_http_provider_requires_explicit_adult_opt_in_and_hides_token(self):
        provider = ProviderConfig(
            provider_id="writing-test",
            generator_kind="writing",
            endpoint=self.endpoint,
            token="secret-token",
            adult_mode_allowed=True,
            timeout_seconds=5,
        )
        registry = GenerationProviderRegistry([provider])
        state = registry.state()
        self.assertEqual(state["summary"]["providers"], 1)
        self.assertTrue(state["providers"][0]["credential_configured"])
        self.assertFalse(state["providers"][0]["credential_exposed"])
        self.assertNotIn("secret-token", json.dumps(state))

        result = registry.execute({
            "job_id": "gen-test",
            "generator_kind": "writing",
            "prompt": "provider contract test",
            "adult_mode": True,
            "subjects": [{
                "name": "Fictional Adult",
                "identity_type": "fictional",
                "age": 25,
                "consent_asserted": False,
            }],
            "person_ids": [],
            "style": {"tone": "test"},
            "context": {"medical_included": False, "approved_learning": []},
            "provider": "writing-test",
        })
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["output_refs"], ["file:///outputs/result.txt"])
        self.assertEqual(_ProviderHandler.received[0]["authorization"], "Bearer secret-token")
        self.assertFalse(_ProviderHandler.received[0]["payload"]["policy"]["medical_included"])

        blocked = GenerationProviderRegistry([ProviderConfig(
            provider_id="writing-no-adult",
            generator_kind="writing",
            endpoint=self.endpoint,
            adult_mode_allowed=False,
            timeout_seconds=5,
        )])
        with self.assertRaises(ValueError):
            blocked.execute({
                "job_id": "gen-blocked",
                "generator_kind": "writing",
                "prompt": "test",
                "adult_mode": True,
                "subjects": [{"name": "Adult", "identity_type": "fictional", "age": 22}],
                "person_ids": [],
                "style": {},
                "context": {"medical_included": False},
                "provider": "writing-no-adult",
            })

    def test_runtime_execute_is_owner_triggered_and_records_output_lineage(self):
        original_store = server_runtime.GENERATION_STORE
        try:
            with tempfile.TemporaryDirectory() as td:
                server_runtime.GENERATION_STORE = GenerationStore(Path(td) / "generation.sqlite3")
                env = {
                    "MSC_WRITING_PROVIDER_ID": "writing-http",
                    "MSC_WRITING_PROVIDER_URL": self.endpoint,
                    "MSC_WRITING_PROVIDER_TOKEN": "runtime-secret",
                    "MSC_WRITING_PROVIDER_ALLOW_ADULT": "true",
                    "MSC_WRITING_PROVIDER_TIMEOUT": "5",
                }
                with patch.dict(os.environ, env, clear=False):
                    runtime = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
                    thread = threading.Thread(target=runtime.serve_forever, daemon=True)
                    thread.start()
                    host, port = runtime.server_address

                    def request(method, path, body=None):
                        conn = http.client.HTTPConnection(host, port, timeout=10)
                        raw = None if body is None else json.dumps(body).encode("utf-8")
                        headers = {"Content-Type": "application/json"} if raw is not None else {}
                        conn.request(method, path, body=raw, headers=headers)
                        response = conn.getresponse()
                        payload = json.loads(response.read().decode("utf-8") or "{}")
                        status = response.status
                        conn.close()
                        return status, payload

                    try:
                        status, providers = request("GET", "/api/generation/providers")
                        self.assertEqual(status, 200)
                        self.assertEqual(providers["providers"][0]["provider_id"], "writing-http")
                        self.assertNotIn("runtime-secret", json.dumps(providers))

                        status, created = request("POST", "/api/generation/jobs", {
                            "generator_kind": "writing",
                            "prompt": "runtime provider test",
                            "adult_mode": False,
                            "subjects": [],
                            "person_ids": [],
                            "style": {"mode": "test"},
                            "provider": "writing-http",
                            "created_by": "owner-admin",
                        })
                        self.assertEqual(status, 201)
                        job_id = created["job"]["job_id"]
                        self.assertEqual(created["job"]["status"], "draft")

                        status, executed = request(
                            "POST", f"/api/generation/jobs/{job_id}/execute",
                            {"actor": "owner-admin"},
                        )
                        self.assertEqual(status, 200)
                        self.assertEqual(executed["job"]["status"], "completed")
                        self.assertEqual(executed["job"]["output_refs"], ["file:///outputs/result.txt"])
                        self.assertEqual(executed["provider_result"]["provider_job_ref"], "provider-job-1")
                    finally:
                        runtime.shutdown()
                        runtime.server_close()
                        thread.join(timeout=3)
        finally:
            server_runtime.GENERATION_STORE = original_store


if __name__ == "__main__":
    unittest.main()
