import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestCorpusIntegrationTests(unittest.TestCase):
    def test_verified_corpus_repairs_old_flattened_backlog_and_auto_resolves(self):
        with tempfile.TemporaryDirectory(prefix="msc-corpus-integration-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            for name in (
                "MSC_INGEST_DECODER_URL",
                "MSC_INGEST_PERSON_STORE_URL",
                "MSC_INGEST_GROWTH_URL",
                "MSC_INGEST_KNOWLEDGE_URL",
                "MSC_INGEST_CALIBRATION_CANDIDATE_URL",
                "MSC_INGEST_ARCHIVE_URL",
            ):
                env.pop(name, None)

            script = textwrap.dedent(
                r'''
                import hashlib
                import json
                import pathlib
                import zipfile
                import msc_ingest_node as n

                def sha(raw):
                    return hashlib.sha256(raw).hexdigest()

                data = pathlib.Path(n.DATA_DIR)
                drop = pathlib.Path(n.DROP_DIR)
                image = b"real-regression-placeholder-image-bytes"
                timeline = (
                    "# Thor-Ellie Timeline\n"
                    "### Source archive\n"
                    "- /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
                ).encode()
                calibration = b'{"threshold":0.5}'

                old_stage = data / "staged" / "ing-old" / "routes" / "multimodal" / "unassigned" / "15621.jpg"
                old_stage.parent.mkdir(parents=True, exist_ok=True)
                old_stage.write_bytes(image)
                n.STORE.create_job(
                    job_id="ing-old",
                    source_name="15621.jpg",
                    source_path="/legacy/15621.jpg",
                    source_sha256="f" * 64,
                    size_bytes=len(image),
                    source_project=None,
                )
                n.STORE.add_artifact({
                    "id": "art-old",
                    "job_id": "ing-old",
                    "relative_path": "15621.jpg",
                    "sha256": sha(image),
                    "size_bytes": len(image),
                    "media_type": "image/jpeg",
                    "artifact_type": "image_media",
                    "domain": "multimodal",
                    "person_ref": None,
                    "confidence": 0.95,
                    "proposed_route": "multimodal/unassigned",
                    "disposition": "REVIEW_REQUIRED",
                    "status": "STAGED",
                    "staged_path": str(old_stage),
                    "reason": "legacy multimodal gate",
                    "metadata": {},
                })
                n.STORE.finish_job("ing-old", status="STAGED", disposition="REVIEW_REQUIRED", summary={"artifact_count":1})

                rows = [
                    {
                        "relative_path":"Source Screenshots/2026-09-15 Live/15621.jpg",
                        "filename":"15621.jpg","extension":".jpg","size_bytes":len(image),"sha256":sha(image),
                        "event_date_from_path":"2026-09-15","era":"CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class":"RAW_SCREENSHOT","source_tier":"TIER_1","ellie_side_evidence":True,
                        "thor_growth_evidence":False,"raw_source":True,"notes":""
                    },
                    {
                        "relative_path":"Thor-Ellie Timeline 2026-09-15.md",
                        "filename":"Thor-Ellie Timeline 2026-09-15.md","extension":".md","size_bytes":len(timeline),"sha256":sha(timeline),
                        "event_date_from_path":"2026-09-15","era":"CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class":"CURRENT_TIMELINE","source_tier":"TIER_2","ellie_side_evidence":True,
                        "thor_growth_evidence":False,"raw_source":False,"notes":""
                    },
                    {
                        "relative_path":"GE_Calibration_State.json",
                        "filename":"GE_Calibration_State.json","extension":".json","size_bytes":len(calibration),"sha256":sha(calibration),
                        "event_date_from_path":"","era":"CROSS_ERA_OR_MODEL",
                        "artifact_class":"CALIBRATION","source_tier":"MODEL","ellie_side_evidence":False,
                        "thor_growth_evidence":False,"raw_source":False,"notes":"candidate"
                    },
                ]
                root_name = "MSC_Learning_Thor_Ingest"
                package = drop / "learning-thor.zip"
                with zipfile.ZipFile(package, "w") as zf:
                    zf.writestr(root_name + "/01_FILE_MANIFEST.jsonl", "\n".join(json.dumps(x) for x in rows))
                    zf.writestr(root_name + "/04_PACKAGE_SUMMARY.json", json.dumps({"package_version":"MSC-LT-INGEST-1.0"}))
                    prefix = root_name + "/raw_project/"
                    zf.writestr(prefix + rows[0]["relative_path"], image)
                    zf.writestr(prefix + rows[1]["relative_path"], timeline)
                    zf.writestr(prefix + rows[2]["relative_path"], calibration)

                result = n.process_source(package, assume_settled=True)
                assert result["corpus"]["project_ref"] == "learning-thor", result
                assert result["corpus"]["reconciliation"]["reconciled_artifacts"] == 1, result
                old = n.STORE.get_job("ing-old")
                art = old["artifacts"][0]
                assert art["status"] == "APPROVED", art
                assert art["domain"] == "archive", art
                assert art["relative_path"].endswith("/15621.jpg"), art
                assert art["metadata"]["decoder"]["status"] == "linked_prior_canonical_decode", art

                package_job = result["job"]
                assert package_job["status"] == "APPROVED", package_job
                assert not any(a["disposition"] == "REVIEW_REQUIRED" for a in package_job["artifacts"]), package_job
                assert any(a["domain"] == "calibration" for a in package_job["artifacts"]), package_job
                assert any(a["artifact_type"] == "ingest_package_control" for a in package_job["artifacts"]), package_job
                assert sum(1 for a in package_job["artifacts"] if a["relative_path"].endswith("15621.jpg")) == 0, package_job
                print("MSC_CORPUS_INTEGRATION_PASS")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_CORPUS_INTEGRATION_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
