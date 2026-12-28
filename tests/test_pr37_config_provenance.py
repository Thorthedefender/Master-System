import json
import unittest
from pathlib import Path

from services.system.msc_master_config import parse_master_config
from services.system.msc_master_config_provenance import configuration_provenance


class ConfigProvenanceTests(unittest.TestCase):
    def test_redacted_diff_and_deterministic_public_projection(self):
        root = Path(".")
        initial = {"MASTER_PORT": "8000", "MASTER_DATA_DIR": "/secret-marker-path",
                   "MSC_CONNECTOR_INTERNAL_URL": "http://secret-marker-host",
                   "MSC_CONNECTOR_INTERNAL_TOKEN": "secret-marker-token"}
        active = parse_master_config("server_runtime", root, initial)
        changed = dict(initial, MASTER_PORT="8010",
                       MSC_CONNECTOR_INTERNAL_TOKEN="secret-marker-new-token")
        result = configuration_provenance("server_runtime", root, environ=changed, startup=(active, "fixture"))
        self.assertEqual(result["activation_revision"], "fixture")
        self.assertEqual({row["key"] for row in result["changes"]},
                         {"MASTER_PORT", "MSC_CONNECTOR_INTERNAL_TOKEN"})
        self.assertNotIn("secret-marker", json.dumps(result))
        self.assertFalse(result["activation_performed"])
        token_change = dict(initial, MSC_CONNECTOR_INTERNAL_TOKEN="secret-marker-other")
        private = configuration_provenance("server_runtime", root, environ=token_change, startup=(active, "fixture"))
        self.assertEqual(private["public_fingerprint"], private["candidate_public_fingerprint"])
        self.assertTrue(private["changes"][0]["value_changed"])
        same = configuration_provenance("server_runtime", root, environ=dict(reversed(list(initial.items()))),
                                        startup=(active, "fixture"))
        self.assertEqual(same["changes"], [])
        self.assertEqual(same["public_fingerprint"], result["public_fingerprint"])

    def test_source_only_change_and_invalid_candidate(self):
        root = Path(".")
        active = parse_master_config("server", root, {})
        result = configuration_provenance("server", root, environ={"MASTER_PORT": "8000"}, startup=(active, "fixture"))
        self.assertEqual(len(result["changes"]), 1)
        self.assertTrue(result["changes"][0]["source_changed"])
        self.assertFalse(result["changes"][0]["value_changed"])
        invalid = configuration_provenance("server", root, environ={"MASTER_PORT": "secret-marker"},
                                            startup=(active, "fixture"))
        self.assertFalse(invalid["candidate_valid"])
        self.assertNotIn("secret-marker", json.dumps(invalid))
        self.assertEqual(invalid["active"], result["active"])
        unmanaged = configuration_provenance("server", root, environ={}, startup=(None, None))
        self.assertFalse(unmanaged["managed_startup"])
        self.assertIsNone(unmanaged["activation_revision"])
