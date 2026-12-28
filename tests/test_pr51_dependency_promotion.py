"""Read-only checks for the approved PR51 hash-locked build recipes."""
import pathlib
import json
import re
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
DOCS=ROOT/"docs/planning/pr37-follow-up"

class DependencyPromotionTests(unittest.TestCase):
    def test_active_pins_equal_reviewed_candidate(self):
        manifest=json.loads((DOCS/"DEPENDENCY_CANDIDATE_20261227.json").read_bytes())
        for lane, candidate in (("connector","CONNECTOR_CANDIDATE_LOCK.txt"),("ingest","INGEST_CANDIDATE_LOCK.txt")):
            active=(ROOT/f"services/{lane}/requirements.txt").read_bytes()
            self.assertEqual(active,(DOCS/candidate).read_bytes())
            expected="".join(f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}\n" for p in manifest["lanes"][lane]["packages"]).encode()
            self.assertEqual(active,expected)

    def test_build_install_requires_hashes_binary_only(self):
        for lane in ("connector","ingest"):
            recipe=(ROOT/f"docker/msc-{lane}/Dockerfile").read_text()
            steps=re.findall(r"^RUN pip install .*",recipe,re.M)
            self.assertEqual(len(steps),1)
            self.assertIn("--require-hashes",steps[0].split())
            self.assertIn("--only-binary=:all:",steps[0].split())
            self.assertNotIn("--trusted-host",steps[0].split())
            self.assertIn(f"COPY services/{lane}/requirements.txt ",recipe)

    def test_base_images_match_exact_reviewed_platform_manifests(self):
        pins = {
            "connector": "FROM python:3.13-slim@sha256:493c6c74ffc9a9c235ac232846b1fef2820e08dcdf3ac3218b31a9ca074ff66d",
            "ingest": "FROM python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd",
        }
        for lane, expected in pins.items():
            recipe=(ROOT/f"docker/msc-{lane}/Dockerfile").read_text()
            self.assertEqual([line for line in recipe.splitlines() if line.startswith("FROM ")],[expected])

    def test_base_pin_receipt_matches_prior_registry_identity_and_recipe(self):
        import hashlib
        prior=json.loads((DOCS/"DEPENDENCY_PROMOTION_EVIDENCE_20261227.json").read_bytes())
        receipt=json.loads((DOCS/"DEPENDENCY_BASE_PIN_EVIDENCE_20261227.json").read_bytes())
        self.assertFalse(prior["immutable_base_identity_promoted"])
        self.assertTrue(receipt["immutable_base_identity_promoted"])
        for lane,base in zip(("connector","ingest"),prior["observed_official_base_identities"]):
            pin=receipt["platform_pins"][lane]
            recipe=(ROOT/f"docker/msc-{lane}/Dockerfile").read_bytes()
            self.assertEqual(pin["platform"],"linux/amd64")
            self.assertEqual(pin["platform_manifest_digest"],base["platform_manifest_digest"])
            self.assertEqual(pin["config_digest"],base["config_digest"])
            self.assertEqual(pin["from"],f"FROM {base['tag']}@{base['platform_manifest_digest']}")
            self.assertEqual(recipe.decode().splitlines()[0],pin["from"])
            self.assertEqual(pin["dockerfile_git_blob"],hashlib.sha1(b"blob "+str(len(recipe)).encode()+b"\0"+recipe).hexdigest())
        for field in ("rootfs_layers_verified","publisher_attestation_verified","actual_container_image_built","actual_candidate_image_provenance_verified","actual_service_runtime_tested","production_activation_authorized"):
            self.assertFalse(receipt[field])
