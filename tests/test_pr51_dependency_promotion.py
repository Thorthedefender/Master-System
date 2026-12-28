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

    def test_base_tags_not_silently_promoted_to_unreviewed_image(self):
        for lane,version in (("connector","3.13"),("ingest","3.12")):
            recipe=(ROOT/f"docker/msc-{lane}/Dockerfile").read_text()
            self.assertEqual(recipe.splitlines()[0],f"FROM python:{version}-slim")
