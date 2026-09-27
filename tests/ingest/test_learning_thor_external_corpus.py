import hashlib
import os
import sys
import unittest
import zipfile
from collections import Counter
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_classifier import classify_artifact
from msc_ingest_delivery import select_adapter, validate_envelope
from msc_ingest_package import parse_learning_thor_package, verify_manifest_artifact


class LearningThorExternalCorpusTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("MSC_LT_REGRESSION_ZIP"),
        "set MSC_LT_REGRESSION_ZIP to run the private Learning Thor golden corpus",
    )
    def test_real_package_is_fully_manifest_routable(self):
        path = Path(os.environ["MSC_LT_REGRESSION_ZIP"])
        self.assertTrue(path.is_file(), path)
        with zipfile.ZipFile(path, "r") as zf:
            manifest = parse_learning_thor_package(zf)
            self.assertIsNotNone(manifest)
            package = manifest["package"]

            metadata_only = package.get("metadata_only_members") or []
            self.assertEqual(len(metadata_only), 1)
            control = metadata_only[0]
            control_bytes = zf.read(control["path"])
            self.assertEqual(len(control_bytes), control["size_bytes"])
            self.assertEqual(hashlib.sha256(control_bytes).hexdigest(), control["sha256"])

            declared = [
                item for item in manifest["artifacts"]
                if item.get("artifact_class") != "PACKAGE_CONTROL"
            ]
            for item in declared:
                info = zf.getinfo(item["path"])
                digest = hashlib.sha256()
                with zf.open(info, "r") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                verify_manifest_artifact(
                    item,
                    sha256=digest.hexdigest(),
                    size_bytes=int(info.file_size),
                )

        self.assertIsNotNone(manifest)
        package = manifest["package"]
        self.assertEqual(package["version"], "MSC-LT-INGEST-1.0")
        self.assertEqual(package["raw_project_file_count"], 452)
        self.assertEqual(package["raw_screenshot_count"], 299)

        all_artifacts = list(manifest["artifacts"])
        artifacts = [
            item for item in all_artifacts
            if item.get("artifact_class") != "PACKAGE_CONTROL"
        ]
        self.assertEqual(len(artifacts), 452)
        self.assertEqual(len(all_artifacts), 460)
        classes = Counter(item.get("artifact_class") for item in artifacts)
        self.assertEqual(classes["RAW_SCREENSHOT"], 299)

        duplicate_groups = {}
        for item in artifacts:
            if int(item.get("duplicate_group_size") or 1) <= 1:
                continue
            duplicate_groups.setdefault(item["evidence_group_sha256"], []).append(item)
        self.assertEqual(len(duplicate_groups), 9)
        for digest, members in duplicate_groups.items():
            self.assertEqual(len(members), 2, (digest, members))
            eligible = [item for item in members if item.get("evidence_credit") == "eligible_once"]
            zero_credit = [item for item in members if item.get("evidence_credit") == "zero_additional_credit"]
            self.assertEqual(len(eligible), 1, (digest, members))
            self.assertEqual(len(zero_credit), 1, (digest, members))
            self.assertEqual(
                eligible[0]["project_relative_path"],
                eligible[0]["duplicate_group_canonical_path"],
            )
            self.assertTrue(all(
                item["duplicate_group_canonical_path"] == eligible[0]["project_relative_path"]
                for item in members
            ))

        unresolved = []
        legacy_auto_stage = []
        canonical_screenshots = 0
        for item in artifacts:
            legacy = classify_artifact(item["path"])
            if legacy.disposition == "AUTO_STAGE":
                legacy_auto_stage.append((item["path"], legacy.domain, legacy.reason))
            classification = classify_artifact(item["path"], hints=item)
            if classification.disposition != "AUTO_STAGE":
                unresolved.append((item["path"], classification.disposition, classification.reason))
            if item.get("artifact_class") == "RAW_SCREENSHOT" and item.get("canonical_decode_available"):
                canonical_screenshots += 1

        self.assertEqual(unresolved, [])
        self.assertEqual(
            legacy_auto_stage,
            [],
            "the real corpus must remain safely recoverable from legacy folder ingest without auto-approved ambiguity",
        )
        self.assertGreaterEqual(
            canonical_screenshots,
            250,
            "real corpus should recover the large majority of historical screenshot decode references",
        )

        adapter_counts = Counter()
        domain_counts = Counter()
        for index, item in enumerate(all_artifacts):
            classification = classify_artifact(item["path"], hints=item)
            domain_counts[classification.domain] += 1
            envelope = {
                "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
                "mode": "HANDOFF_ONLY",
                "job_id": "ing-real-corpus-contract",
                "artifact_id": f"art-real-{index:04d}",
                "source": {
                    "name": path.name,
                    "sha256": "f" * 64,
                    "project": "Learning Thor",
                },
                "artifact": {
                    "relative_path": item["path"],
                    "sha256": item.get("expected_sha256") or ("e" * 64),
                    "size_bytes": int(item.get("manifest_size_bytes") or 1),
                    "staged_path": f"/data/staged/real/{index:04d}",
                    "domain": classification.domain,
                    "artifact_type": classification.artifact_type,
                    "classification_person_ref": classification.person_ref,
                    "classification_route": classification.proposed_route,
                    "confidence": classification.confidence,
                    "metadata": {
                        "related_person_refs": list(item.get("related_person_refs") or []),
                        "package": {
                            "trusted_package_manifest": bool(item.get("trusted_package_manifest")),
                            "project_scoped": bool(item.get("project_scoped")),
                            "artifact_class": item.get("artifact_class"),
                        },
                    },
                },
                "approval": {
                    "decision_id": f"dec-real-{index:04d}",
                    "actor": "msc-auto-router",
                    "approved_at": "2026-09-27T00:00:00+00:00",
                    "effective_route": classification.proposed_route,
                    "effective_person_ref": classification.person_ref,
                },
                "authoritative_write_performed": False,
            }
            adapter, problems = validate_envelope(envelope)
            self.assertEqual(problems, [], (item["path"], adapter.adapter_id, problems))
            self.assertEqual(select_adapter(envelope).adapter_id, adapter.adapter_id)
            adapter_counts[adapter.adapter_id] += 1

        self.assertEqual(
            domain_counts,
            Counter({
                "knowledge": 325,
                "timeline": 11,
                "growth": 67,
                "archive": 57,
            }),
        )
        self.assertEqual(
            adapter_counts,
            Counter({
                "knowledge-fabric": 336,
                "growth-engine": 67,
                "project-artifact-archive": 57,
            }),
        )


if __name__ == "__main__":
    unittest.main()
