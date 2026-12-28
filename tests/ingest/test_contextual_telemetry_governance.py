import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class ContextualTelemetryGovernanceTests(unittest.TestCase):
    def test_ingest_persists_explicit_presence_as_low_weight_context(self):
        with tempfile.TemporaryDirectory(prefix="msc-context-telemetry-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_AUTO_SCAN": "false",
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                }
            )

            script = textwrap.dedent(
                r"""
                import json
                import pathlib
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "presence.json"
                source.write_text(
                    json.dumps(
                        {
                            "observed_at": "2026-09-23T17:58:00-05:00",
                            "status": "online",
                        }
                    ),
                    encoding="utf-8",
                )
                sidecar = source.with_name(source.name + ".ingest.json")
                sidecar.write_text(
                    json.dumps(
                        {
                            "schema": "MSC-INGEST-MANIFEST-1.0",
                            "artifacts": [
                                {
                                    "path": "presence.json",
                                    "artifact_class": "UI_TELEMETRY",
                                    "source_tier": "UI_TELEMETRY",
                                    "raw_source": True,
                                    "telemetry_kind": "presence",
                                    "source_kind": "profile_status",
                                    "content_origin": "telegram_profile_status",
                                }
                            ],
                        }
                    ),
                    encoding="utf-8",
                )

                result = n.process_source(
                    source,
                    assume_settled=True,
                    source_project="Learning Thor",
                )
                assert result["deduplicated"] is False, result
                artifact = result["job"]["artifacts"][0]
                metadata = artifact["metadata"]
                tier = metadata["source_tier_assignment"]
                policy = metadata["contextual_telemetry_governance"]

                assert tier["normalized_tier"] == "tier1", tier
                assert policy["schema"] == (
                    "MSC-EVIDENCE-CONTEXTUAL-TELEMETRY-1.0"
                )
                assert policy["status"] == "governed"
                assert policy["telemetry_kind"] == "presence"
                assert policy["lane"] == "low_weight_contextual"
                assert policy["weight_class"] == "low"
                assert policy["source_tier"] == "tier1"
                assert policy["numeric_weight"] is None
                assert policy["numeric_weight_invented"] is False
                assert policy[
                    "source_tier_is_separate_from_semantic_weight"
                ] is True
                assert policy[
                    "may_independently_establish_behavioral_claim"
                ] is False
                assert policy["proves_specific_message_seen"] is False
                assert policy["proves_reply"] is False
                assert policy["proves_consent"] is False
                assert policy["moves_relational_state"] is False
                assert policy["derived_engines_may_promote_lane"] is False

                print("MSC_CONTEXTUAL_TELEMETRY_GOVERNANCE_PASS")
                """
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(
                result.returncode,
                0,
                msg=result.stdout + result.stderr,
            )
            self.assertIn(
                "MSC_CONTEXTUAL_TELEMETRY_GOVERNANCE_PASS",
                result.stdout,
            )


if __name__ == "__main__":
    unittest.main()
