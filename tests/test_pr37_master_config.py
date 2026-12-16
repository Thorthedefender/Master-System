import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_config import ConfigError, parse_master_config


class MasterConfigTests(unittest.TestCase):
    def test_defaults_and_explicit_values(self):
        config = parse_master_config("server_runtime", Path("."), {})
        self.assertEqual(config.values["MASTER_PORT"], 8000)
        self.assertEqual(config.values["MASTER_INGEST_UPLOAD_MAX_BODY"], 8589934592)
        self.assertFalse(config.values["MSC_REQUIRE_PERSON_AUTH"])
        selected = parse_master_config("server_runtime", Path("."), {
            "MASTER_PORT": "8010", "MSC_REQUIRE_PERSON_AUTH": "true",
            "MSC_CONNECTOR_INTERNAL_URL": "http://connector:8443/",
            "MSC_CONNECTOR_INTERNAL_TOKEN": "fixture"})
        self.assertEqual(selected.values["MASTER_PORT"], 8010)
        self.assertEqual(selected.values["MSC_CONNECTOR_INTERNAL_URL"], "http://connector:8443")
        self.assertEqual(selected.sources["MASTER_PORT"], "environment")
        self.assertTrue(selected.values["MSC_REQUIRE_PERSON_AUTH"])
        with self.assertRaises(TypeError):
            selected.values["MASTER_PORT"] = 1

    def test_invalid_and_conflicting_values_are_rejected(self):
        for env in ({"MASTER_PORT": "70000"}, {"MASTER_INGEST_PROXY_TIMEOUT_SECONDS": "nan"},
                    {"MASTER_INGEST_PROXY_MAX_BODY": "1024", "MASTER_INGEST_UPLOAD_MAX_BODY": "512"},
                    {"MASTER_CONFIG_UNRECOGNIZED_SECRET_MARKER": "secret"},
                    {"MSC_REQUIRE_PERSON_AUTH": "tru"},
                    {"MASTER_INGEST_URL": "http://secret:secret@host"},
                    {"MSC_CONNECTOR_INTERNAL_URL": "http://connector"}):
            with self.subTest(env=env):
                with self.assertRaises(ConfigError) as caught:
                    parse_master_config("server_runtime", Path("."), env)
                self.assertNotIn("secret", str(caught.exception).lower())
                self.assertNotIn("UNRECOGNIZED_SECRET_MARKER", str(caught.exception))
