import http.client
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.identity.msc_identity_store import HumanIdentityStore


class IdentityRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_store = server_runtime.IDENTITY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.IDENTITY_STORE = cls.original_store
        cls.temp.cleanup()

    def setUp(self):
        server_runtime.IDENTITY_STORE = HumanIdentityStore(
            Path(self.temp.name) / f"{self._testMethodName}.sqlite3"
        )

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = dict(headers or {})
        if raw is not None:
            request_headers.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=raw, headers=request_headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_alias_and_ingest_mention_resolution_api(self):
        status, created = self.request("POST", "/api/identity/people", {
            "person_id": "person-els-api",
            "display_name": "Elizabeth API",
            "relationship_role": "household_member",
        })
        self.assertEqual(status, 201)

        status, alias = self.request(
            "POST",
            "/api/identity/people/person-els-api/aliases",
            {"alias": "Els", "source": "owner_declared"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(alias["alias"]["alias"], "Els")

        resolved = server_runtime.IDENTITY_STORE.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-api-conversation",
            relationship_role="participant",
            confidence=0.99,
            provenance={"relative_path": "conversation.png"},
        )
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(resolved["resolved_person_id"], "person-els-api")

        unknown = server_runtime.IDENTITY_STORE.register_mention(
            "Unknown Historical Person",
            source_kind="ingest_artifact",
            source_ref="art-api-conversation",
            relationship_role="mentioned",
            confidence=0.7,
        )
        self.assertEqual(unknown["status"], "unresolved")

        status, state = self.request("GET", "/api/identity/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["summary"]["people"], 1)
        self.assertEqual(state["summary"]["mentions"], 2)
        self.assertEqual(state["summary"]["unresolved_mentions"], 1)

        status, second = self.request("POST", "/api/identity/people", {
            "person_id": "person-history-api",
            "display_name": "Historical Person",
            "relationship_role": "household_member",
        })
        self.assertEqual(status, 201)

        status, mention = self.request(
            "POST",
            f"/api/identity/mentions/{unknown['mention_id']}/resolve",
            {
                "person_id": "person-history-api",
                "actor": "owner-admin",
                "note": "owner resolved from source context",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(mention["mention"]["status"], "resolved")
        self.assertEqual(
            mention["mention"]["resolved_person_id"],
            "person-history-api",
        )

        status, final_state = self.request("GET", "/api/identity/state")
        self.assertEqual(status, 200)
        self.assertEqual(final_state["summary"]["unresolved_mentions"], 0)
        self.assertEqual(final_state["summary"]["people"], 2)

    def test_create_person_from_ingest_mention_schedules_reprojection(self):
        mention = server_runtime.IDENTITY_STORE.register_mention(
            "Jamie Runtime",
            source_kind="ingest_artifact",
            source_ref="art-jamie-runtime",
            relationship_role="participant",
            confidence=0.85,
            provenance={"relative_path": "jamie-runtime.png"},
        )
        self.assertEqual(mention["status"], "unresolved")

        artifact_scheduled = []
        reference_scheduled = []
        original_artifacts = server_runtime._reproject_ingest_artifacts_async
        original_reference = server_runtime._reproject_identity_reference_async
        server_runtime._reproject_ingest_artifacts_async = (
            lambda artifact_ids: artifact_scheduled.append(list(artifact_ids))
        )
        server_runtime._reproject_identity_reference_async = (
            lambda reference: reference_scheduled.append(str(reference))
        )
        try:
            status, created = self.request(
                "POST",
                f"/api/identity/mentions/{mention['mention_id']}/create",
                {
                    "person_id": "person-jamie-runtime",
                    "display_name": "Jamie Runtime",
                    "relationship_role": "household_member",
                    "authority_mode": "self_controlled",
                    "actor": "owner-admin",
                    "note": "owner created person from historical mention",
                },
            )
        finally:
            server_runtime._reproject_ingest_artifacts_async = original_artifacts
            server_runtime._reproject_identity_reference_async = original_reference

        self.assertEqual(status, 200, created)
        self.assertEqual(
            created["person"]["person"]["person_id"],
            "person-jamie-runtime",
        )
        self.assertEqual(
            created["mention"]["resolved_person_id"],
            "person-jamie-runtime",
        )
        self.assertTrue(created["ingest_reprojection_scheduled"])
        self.assertEqual(
            artifact_scheduled,
            [["art-jamie-runtime"]],
        )
        self.assertEqual(
            reference_scheduled,
            ["Jamie Runtime", "person-jamie-runtime"],
        )

    def test_identity_resolution_schedules_exact_ingest_reprojection(self):
        status, _created = self.request("POST", "/api/identity/people", {
            "person_id": "person-identity-refresh",
            "display_name": "Identity Refresh",
            "relationship_role": "household_member",
        })
        self.assertEqual(status, 201)

        mention = server_runtime.IDENTITY_STORE.register_mention(
            "Unresolved Participant",
            source_kind="ingest_artifact",
            source_ref="art-identity-refresh",
            relationship_role="participant",
            confidence=0.8,
        )
        self.assertEqual(mention["status"], "unresolved")

        scheduled = []
        original = server_runtime._reproject_ingest_artifacts_async
        server_runtime._reproject_ingest_artifacts_async = (
            lambda artifact_ids: scheduled.append(list(artifact_ids))
        )
        try:
            status, resolved = self.request(
                "POST",
                f"/api/identity/mentions/{mention['mention_id']}/resolve",
                {
                    "person_id": "person-identity-refresh",
                    "actor": "owner-admin",
                    "note": "resolved from historical screenshot",
                },
            )
        finally:
            server_runtime._reproject_ingest_artifacts_async = original

        self.assertEqual(status, 200)
        self.assertEqual(
            resolved["mention"]["resolved_person_id"],
            "person-identity-refresh",
        )
        self.assertTrue(resolved["ingest_reprojection_scheduled"])
        self.assertEqual(scheduled, [["art-identity-refresh"]])

    def test_alias_api_schedules_ingest_reference_reprojection(self):
        status, _created = self.request("POST", "/api/identity/people", {
            "person_id": "person-alias-refresh",
            "display_name": "Elizabeth Alias",
            "relationship_role": "household_member",
        })
        self.assertEqual(status, 201)

        mention = server_runtime.IDENTITY_STORE.register_mention(
            "Els",
            source_kind="ingest_artifact",
            source_ref="art-alias-refresh",
            relationship_role="participant",
            confidence=0.9,
        )
        self.assertEqual(mention["status"], "unresolved")

        scheduled = []
        original = server_runtime._reproject_identity_reference_async
        server_runtime._reproject_identity_reference_async = (
            lambda reference: scheduled.append(str(reference))
        )
        try:
            status, alias = self.request(
                "POST",
                "/api/identity/people/person-alias-refresh/aliases",
                {"alias": "Els", "source": "owner_declared"},
            )
        finally:
            server_runtime._reproject_identity_reference_async = original

        self.assertEqual(status, 201)
        self.assertEqual(alias["alias"]["alias"], "Els")
        self.assertTrue(alias["ingest_reprojection_scheduled"])
        self.assertEqual(scheduled, ["Els"])

        refreshed = next(
            item
            for item in server_runtime.IDENTITY_STORE.list_mentions(limit=20)
            if item["mention_id"] == mention["mention_id"]
        )
        self.assertEqual(refreshed["status"], "resolved")
        self.assertEqual(
            refreshed["resolved_person_id"],
            "person-alias-refresh",
        )

    def test_identity_http_lifecycle(self):
        status, created = self.request("POST", "/api/identity/people", {
            "person_id": "person-api-example",
            "display_name": "API Example",
            "relationship_role": "self",
        })
        self.assertEqual(status, 201)
        self.assertEqual(created["person"]["person_id"], "person-api-example")

        status, asserted = self.request("POST", "/api/identity/assertions", {
            "person_id": "person-api-example",
            "subject_key": "preference.response_style",
            "value": "brief",
            "evidence_class": "inferred",
            "source_actor": "msc-learning-fabric",
            "confidence": 0.6,
        })
        self.assertEqual(status, 201)
        assertion_id = asserted["assertion"]["assertion_id"]
        self.assertEqual(asserted["assertion"]["review_state"], "pending")

        status, reviewed = self.request("POST", f"/api/identity/assertions/{assertion_id}/review", {
            "action": "corrected",
            "reviewer": "person-api-example",
            "corrected_value": "detailed",
            "note": "Self correction",
        })
        self.assertEqual(status, 200)
        self.assertEqual(reviewed["assertion"]["review_state"], "corrected")
        self.assertEqual(reviewed["correction"]["evidence_class"], "self_corrected")

        status, person = self.request("GET", "/api/identity/people/person-api-example")
        self.assertEqual(status, 200)
        self.assertEqual(len(person["assertions"]), 2)

        status, profile = self.request("GET", "/api/identity/profile?person_id=person-api-example")
        self.assertEqual(status, 200)
        self.assertEqual(profile["profile"]["preference.response_style"]["value"], "detailed")
        self.assertEqual(profile["profile"]["preference.response_style"]["evidence_class"], "self_corrected")

        status, second = self.request("POST", "/api/identity/people", {
            "person_id": "person-api-second",
            "display_name": "Second Example",
            "relationship_role": "household_member",
        })
        self.assertEqual(status, 201)

        status, linked = self.request("POST", "/api/identity/relationships", {
            "source_person_id": "person-api-example",
            "target_person_id": "person-api-second",
            "role": "caregiver",
            "permissions": ["view", "validate"],
            "provenance": "owner-declared",
        })
        self.assertEqual(status, 201)
        self.assertEqual(linked["relationship"]["permissions"], ["validate", "view"])

        status, state = self.request("GET", "/api/identity/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["schema"], "MSC-HUMAN-IDENTITY-1.0")
        self.assertEqual(state["summary"]["people"], 2)
        self.assertEqual(state["summary"]["assertions"], 2)
        self.assertEqual(state["summary"]["relationships"], 1)
        self.assertEqual(state["summary"]["reviews"], 1)
        self.assertTrue(state["policy"]["append_only_corrections"])
        self.assertTrue(state["policy"]["review_history_append_only"])


if __name__ == "__main__":
    unittest.main()
