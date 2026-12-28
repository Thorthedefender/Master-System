"""Static CI-only interpreter lock reconciliation; no downloads or installs."""
import hashlib
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/planning/pr37-follow-up"
LOCK = ROOT / ".github/requirements/ci-python312-linux-x86_64.txt"
REVIEW = DOCS / "CI_PYTHON312_LOCK_REVIEW_20261228.json"
ORIGINAL = DOCS / "DEPENDENCY_CANDIDATE_20261227.json"
WORKFLOW = ROOT / ".github/workflows/ingest-node-tests.yml"

def sha(data):
    return hashlib.sha256(data).hexdigest()

class CIInterpreterLockTests(unittest.TestCase):
    def setUp(self):
        self.review = json.loads(REVIEW.read_bytes())
        self.original = json.loads(ORIGINAL.read_bytes())

    def test_ci_lock_exact_packages_and_artifact_pins(self):
        entries = self.review["packages"]
        self.assertEqual(len(entries), 5)
        self.assertEqual({p["name"] for p in entries},
                         {"cryptography", "cffi", "pycparser", "pyzipper", "pycryptodomex"})
        self.assertEqual(self.review["target"], {
            "python": "3.12", "implementation": "CPython", "os": "linux", "architecture": "x86_64"})
        expected = "".join(f'{p["name"]}=={p["version"]} --hash=sha256:{p["sha256"]}\n' for p in entries)
        self.assertEqual(LOCK.read_text(), expected)
        self.assertEqual(sha(LOCK.read_bytes()), self.review["lock_sha256"])

    def test_only_cffi_artifact_differs_from_reviewed_runtime_packages(self):
        prior = {p["name"]: p for group in self.original["lanes"].values() for p in group["packages"]}
        current = {p["name"]: p for p in self.review["packages"]}
        self.assertEqual(set(prior), set(current))
        for name in current:
            self.assertEqual(current[name]["version"], prior[name]["version"])
            if name == "cffi":
                self.assertIn("-cp312-cp312-", current[name]["filename"])
                self.assertIn("-cp313-cp313-", prior[name]["filename"])
                self.assertNotEqual(current[name]["sha256"], prior[name]["sha256"])
            else:
                self.assertEqual(current[name]["filename"], prior[name]["filename"])
                self.assertEqual(current[name]["sha256"], prior[name]["sha256"])

    def test_runtime_locks_remain_exact_reviewed_artifact_sets(self):
        self.assertEqual(sha(ORIGINAL.read_bytes()), self.review["previous_manifest_sha256"])
        for lane, data in self.original["lanes"].items():
            expected = "".join(f'{p["name"]}=={p["version"]} --hash=sha256:{p["sha256"]}\n' for p in data["packages"])
            self.assertEqual((ROOT / f"services/{lane}/requirements.txt").read_text(), expected)
        self.assertEqual(self.original["lanes"]["connector"]["python"], "3.13")
        self.assertEqual(self.original["lanes"]["ingest"]["python"], "3.12")

    def test_runner_uses_its_own_hash_and_binary_enforced_lock(self):
        source = WORKFLOW.read_text()
        self.assertIn("python-version: \"3.12\"", source)
        commands = re.findall(r'^\s*run: "python -m pip install .*"$', source, re.M)
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0].strip(),
            'run: "python -m pip install --require-hashes --only-binary=:all: -r .github/requirements/ci-python312-linux-x86_64.txt"')

    def test_review_receipt_does_not_claim_host_or_deployment_acceptance(self):
        self.assertTrue(self.review["wheel_bytes_metadata_and_transitive_requirements_verified"])
        resolver = self.review["isolated_resolver_dry_run"]
        self.assertEqual(resolver["selected_artifacts"], 5)
        self.assertTrue(resolver["original_lock_rejected"])
        self.assertTrue(resolver["candidate_lock_resolved"])
        self.assertFalse(resolver["installed"])
        self.assertFalse(resolver["network_used_by_resolver"])
        for field in ("independent_build_provenance_verified", "runtime_install_performed",
                      "hosted_ci_executed", "deployment_authorized"):
            self.assertIs(self.review[field], False)

if __name__ == "__main__":
    unittest.main()
