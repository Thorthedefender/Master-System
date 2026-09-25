import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import server_runtime
from services.identity.msc_identity_store import HumanIdentityStore


class PersonAuthorizationRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_store = server_runtime.IDENTITY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        server_runtime.IDENTITY_STORE = HumanIdentityStore(Path(cls.temp.name) / "identity.sqlite3")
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

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = dict(headers or {})
        if raw is not None:
            request_headers.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=raw, headers=request_headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        status = response.status
        conn.close()
        return status, payload

    def test_guardian_profile_and_self_controlled_profile_are_distinct(self):
        admin_unbound = {
            "X-MSC-Device-ID": "device-owner",
            "X-MSC-Device-Role": "owner_admin",
        }
        owner_headers = {
            **admin_unbound,
            "X-MSC-Person-ID": "person-owner",
        }
        adult_headers = {
            "X-MSC-Device-ID": "device-adult",
            "X-MSC-Device-Role": "owner_mobile",
            "X-MSC-Person-ID": "person-adult",
        }

        with patch.dict("os.environ", {"MSC_REQUIRE_PERSON_AUTH": "true"}, clear=False):
            status, owner = self.request("POST", "/api/identity/people", {
                "person_id": "person-owner",
                "display_name": "Owner",
                "relationship_role": "self",
                "authority_mode": "self_controlled",
            }, headers=admin_unbound)
            self.assertEqual(status, 201)
            self.assertEqual(owner["person"]["authority_mode"], "self_controlled")

            status, child = self.request("POST", "/api/identity/people", {
                "person_id": "person-dependent",
                "display_name": "Dependent",
                "relationship_role": "household_member",
                "authority_mode": "guardian_managed",
            }, headers=admin_unbound)
            self.assertEqual(status, 201)
            self.assertEqual(child["person"]["authority_mode"], "guardian_managed")

            status, adult = self.request("POST", "/api/identity/people", {
                "person_id": "person-adult",
                "display_name": "Adult Household Member",
                "relationship_role": "household_member",
                "authority_mode": "self_controlled",
            }, headers=admin_unbound)
            self.assertEqual(status, 201)
            self.assertEqual(adult["person"]["authority_mode"], "self_controlled")

            # Device role does not let an owner self-grant authority over a
            # self-controlled adult profile.
            status, denied_grant = self.request("POST", "/api/identity/relationships", {
                "source_person_id": "person-owner",
                "target_person_id": "person-adult",
                "role": "caregiver",
                "permissions": ["view", "add", "validate", "correct", "administer"],
            }, headers=owner_headers)
            self.assertEqual(status, 403)
            self.assertEqual(denied_grant["error"], "identity_permission_denied")

            # Guardian-managed dependents may receive an explicit guardian bootstrap.
            status, guardian = self.request("POST", "/api/identity/relationships", {
                "source_person_id": "person-owner",
                "target_person_id": "person-dependent",
                "role": "parent",
                "permissions": ["view", "add", "validate", "correct", "administer"],
                "provenance": "guardian-declared",
            }, headers=owner_headers)
            self.assertEqual(status, 201)
            self.assertIn("correct", guardian["relationship"]["permissions"])

            # Owner can contribute pending observations/inferences to the adult
            # profile without gaining validation/correction authority.
            status, observation = self.request("POST", "/api/identity/assertions", {
                "person_id": "person-adult",
                "subject_key": "preference.observed_example",
                "value": "candidate",
                "evidence_class": "inferred",
                "source_actor": "spoofed-person",
                "review_state": "confirmed",
                "confidence": 0.55,
            }, headers=owner_headers)
            self.assertEqual(status, 201)
            self.assertEqual(observation["assertion"]["source_actor"], "person-owner")
            self.assertEqual(observation["assertion"]["review_state"], "pending")

            status, forbidden_first_person = self.request("POST", "/api/identity/assertions", {
                "person_id": "person-adult",
                "subject_key": "internal.feeling",
                "value": "spoofed",
                "evidence_class": "first_person_self_attested",
                "source_actor": "person-owner",
            }, headers=owner_headers)
            self.assertEqual(status, 403)
            self.assertIn("first-person", forbidden_first_person["detail"])

            assertion_id = observation["assertion"]["assertion_id"]

            # Owner cannot validate the adult's ungranted profile.
            status, owner_review = self.request(
                "POST", f"/api/identity/assertions/{assertion_id}/review",
                {"action": "confirmed", "reviewer": "person-owner"},
                headers=owner_headers,
            )
            self.assertEqual(status, 403)

            # The adult can validate/reject their own evidence, and the runtime
            # derives the reviewer from the bound person rather than request JSON.
            status, adult_review = self.request(
                "POST", f"/api/identity/assertions/{assertion_id}/review",
                {"action": "rejected", "reviewer": "spoofed-person"},
                headers=adult_headers,
            )
            self.assertEqual(status, 200)
            self.assertEqual(adult_review["assertion"]["reviewed_by"], "person-adult")

            # Guardian can correct dependent evidence, but the new value is
            # third-party provenance rather than a false self-correction.
            status, child_inference = self.request("POST", "/api/identity/assertions", {
                "person_id": "person-dependent",
                "subject_key": "preference.example",
                "value": "old",
                "evidence_class": "inferred",
                "source_actor": "spoof",
                "confidence": 0.5,
            }, headers=owner_headers)
            self.assertEqual(status, 201)
            child_assertion_id = child_inference["assertion"]["assertion_id"]

            status, child_corrected = self.request(
                "POST", f"/api/identity/assertions/{child_assertion_id}/review",
                {"action": "corrected", "reviewer": "spoof", "corrected_value": "guardian value"},
                headers=owner_headers,
            )
            self.assertEqual(status, 200)
            self.assertEqual(child_corrected["correction"]["source_actor"], "person-owner")
            self.assertEqual(child_corrected["correction"]["evidence_class"], "third_party_reported")

            status, access = self.request(
                "GET", "/api/identity/access?person_id=person-dependent", headers=owner_headers
            )
            self.assertEqual(status, 200)
            self.assertIn("administer", access["permissions"])
            self.assertFalse(access["self_access"])

            status, me = self.request("GET", "/api/identity/me", headers=adult_headers)
            self.assertEqual(status, 200)
            self.assertTrue(me["bound"])
            self.assertEqual(me["person_id"], "person-adult")


if __name__ == "__main__":
    unittest.main()
