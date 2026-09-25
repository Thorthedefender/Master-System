import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.identity.msc_identity_store import HumanIdentityStore
from services.migrations.msc_migration_store import MigrationStore


class MigrationRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_identity = server_runtime.IDENTITY_STORE
        cls.original_migrations = server_runtime.MIGRATION_STORE
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        server_runtime.IDENTITY_STORE = HumanIdentityStore(root / "identity.sqlite3")
        server_runtime.MIGRATION_STORE = MigrationStore(root / "migrations.sqlite3")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.IDENTITY_STORE = cls.original_identity
        server_runtime.MIGRATION_STORE = cls.original_migrations
        cls.temp.cleanup()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_source_inventory_is_read_only_and_owner_api_visible(self):
        source_root = Path(self.temp.name) / "legacy-sources"
        source_root.mkdir(exist_ok=True)
        (source_root / "identity.json").write_text(json.dumps({
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "runtime-api-test",
            "people": [{
                "person_id": "person-source-test",
                "display_name": "Source Test",
                "relationship_role": "self",
                "assertions": [],
            }],
        }), encoding="utf-8")
        previous = os.environ.get("MSC_MIGRATION_SOURCE_ROOTS")
        os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = str(source_root)
        try:
            status, state = self.request("GET", "/api/migrations/sources?max_files=20")
        finally:
            if previous is None:
                os.environ.pop("MSC_MIGRATION_SOURCE_ROOTS", None)
            else:
                os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = previous

        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-MIGRATION-SOURCE-DISCOVERY-1.0")
        self.assertEqual(state["summary"]["candidates"], 1)
        self.assertEqual(state["candidates"][0]["plan_capability"], "normalized_identity_bundle")
        self.assertTrue(state["policy"]["read_only"])
        self.assertFalse(state["policy"]["automatic_import"])

        previous = os.environ.get("MSC_MIGRATION_SOURCE_ROOTS")
        os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = str(source_root)
        try:
            status, preview = self.request("POST", "/api/migrations/translate", {
                "source_id": state["candidates"][0]["source_id"],
                "mapping": {"mode": "normalized_identity_bundle"},
            })
        finally:
            if previous is None:
                os.environ.pop("MSC_MIGRATION_SOURCE_ROOTS", None)
            else:
                os.environ["MSC_MIGRATION_SOURCE_ROOTS"] = previous
        self.assertEqual(status, 200)
        self.assertEqual(preview["schema"], "MSC-MIGRATION-TRANSLATION-PREVIEW-1.0")
        self.assertTrue(preview["policy"]["preview_only"])
        self.assertFalse(preview["policy"]["authoritative_writes"])
        with self.assertRaises(KeyError):
            server_runtime.IDENTITY_STORE.get_person("person-source-test")

    def test_hash_approval_apply_and_rollback_over_http(self):
        bundle = {
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "runtime-test",
            "people": [{
                "person_id": "person-runtime-migration",
                "display_name": "Runtime Migration",
                "relationship_role": "self",
                "assertions": [{
                    "subject_key": "preference.test",
                    "value": "kept-with-provenance",
                    "evidence_class": "first_person_self_attested",
                    "source_actor": "person-runtime-migration",
                    "confidence": 1.0,
                }],
            }],
        }

        status, created = self.request("POST", "/api/migrations/plans", {
            "bundle": bundle, "actor": "owner-admin"
        })
        self.assertEqual(status, 201)
        plan = created["plan"]
        self.assertEqual(plan["status"], "draft")

        status, approved = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/approve",
            {"actor": "owner-admin", "expected_sha256": plan["bundle_sha256"]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(approved["plan"]["status"], "approved")

        status, applied = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/apply",
            {"actor": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(applied["plan"]["status"], "applied")
        self.assertEqual(
            server_runtime.IDENTITY_STORE.get_person("person-runtime-migration")["person"]["status"],
            "active",
        )

        status, state = self.request("GET", "/api/migrations/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["summary"]["applied"], 1)
        self.assertFalse(state["policy"]["automatic_apply"])

        status, rolled = self.request(
            "POST", f"/api/migrations/plans/{plan['plan_id']}/rollback",
            {"actor": "owner-admin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(rolled["plan"]["status"], "rolled_back")
        self.assertEqual(
            server_runtime.IDENTITY_STORE.get_person("person-runtime-migration")["person"]["status"],
            "archived",
        )


if __name__ == "__main__":
    unittest.main()
