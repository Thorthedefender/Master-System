"""Candidate wheel review with disposable byte/metadata fixtures only."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import pr51_dependency_candidate_review as review


class CandidateReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = review.MANIFEST.read_bytes()

    def wheel(self, meta="Name: fixture\nVersion: 1.0\nRequires-Python: >=3.11\n", tag="py3-none-any", extra=None):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr("fixture-1.0.dist-info/METADATA", meta)
            z.writestr("fixture-1.0.dist-info/WHEEL", f"Wheel-Version: 1.0\nTag: {tag}\n")
            if extra: z.writestr(extra, "fixture")
        b = stream.getvalue()
        name = "fixture-1.0-py3-none-any.whl"
        (self.root / name).write_bytes(b)
        return {"filename":name,"name":"fixture","version":"1.0","size":len(b),
                "sha256":hashlib.sha256(b).hexdigest(),"applicable_requirements":[]}

    def test_manifest_exact_pin_and_target_lanes(self):
        d=review.parse_manifest(self.raw)
        self.assertEqual(set(d["lanes"]),{"connector","ingest"})
        self.assertEqual([d["lanes"][l]["python"] for l in ("connector","ingest")],["3.13","3.12"])
        with self.assertRaises(ValueError):review.parse_manifest(self.raw+b" ")

    def test_rejects_duplicate_packages_and_wrong_target(self):
        d=json.loads(self.raw)
        for bad in ("duplicate","version"):
            candidate=copy.deepcopy(d)
            row=candidate["lanes"]["connector"]
            if bad=="duplicate":row["packages"][1]=row["packages"][0]
            else:row["python"]="3.11"
            raw=json.dumps(candidate).encode()
            with self.assertRaises(ValueError):review.parse_manifest(raw, hashlib.sha256(raw).hexdigest())

    def test_exact_valid_fixture_metadata(self):
        self.assertEqual(review.verify_wheel(self.root,self.wheel(),"3.13"),{})

    def test_changed_artifact_held_before_zip_parser(self):
        p=self.wheel();path=self.root/p["filename"];path.write_bytes(b"x"*p["size"])
        with patch.object(review.zipfile,"ZipFile",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"artifact_hash_mismatch"):
                review.verify_wheel(self.root,p,"3.13")

    def test_wrong_metadata_or_tag_denied_even_hash_matches(self):
        for options in ({"meta":"Name: fixture\nVersion: 2.0\n"},
                        {"tag":"cp313-cp313-manylinux2014_x86_64"},
                        {"meta":"Name: fixture\nVersion: 1.0\nRequires-Python: <3.13\n"}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                review.verify_wheel(self.root,self.wheel(**options),"3.13")

    def test_undeclared_transitive_and_traversal_denied(self):
        for options in ({"meta":"Name: fixture\nVersion: 1.0\nRequires-Dist: extra-package>=1\n"},
                        {"extra":"../outside"}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                review.verify_wheel(self.root,self.wheel(**options),"3.13")

    def test_missing_candidate_wheels_never_implies_provenance(self):
        r=review.review(self.root,self.raw)
        self.assertEqual(r["status"],"held")
        self.assertEqual(len(r["packages"]),5)
        self.assertFalse(r["artifact_build_provenance_verified"])
        self.assertFalse(r["base_image_identity_verified"])
        self.assertFalse(r["activation_authorized"])
