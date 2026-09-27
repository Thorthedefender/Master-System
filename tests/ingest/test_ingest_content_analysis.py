import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_content_analysis import analyze_content


class IngestContentAnalysisTests(unittest.TestCase):
    def test_json_engine_config_is_structurally_parsed_and_secrets_are_redacted(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "engine-config.json"
            path.write_text(
                """{
  "engine": {"name": "Thor Decoder", "build_type": "local"},
  "runtime": {"model": "example-model", "enabled": true},
  "api_token": "do-not-copy-this",
  "nested": {"password": "also-secret", "workers": 4}
}""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="engines/thor-decoder/engine-config.json",
                media_type="application/json",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["parser"], "json")
            self.assertTrue(result["complete_file"])
            self.assertFalse(result["raw_text_copied_to_metadata"])
            self.assertTrue(result["secret_like_values_redacted"])
            self.assertTrue(result["system_definition_candidate"])
            self.assertIn("engine", result["system_signals"])
            values = result["structure"]["safe_scalar_values"]
            self.assertEqual(values["engine.name"], "Thor Decoder")
            self.assertEqual(values["runtime.enabled"], True)
            self.assertEqual(values["api_token"], "[REDACTED_SECRET_LIKE_KEY]")
            self.assertEqual(
                values["nested.password"],
                "[REDACTED_SECRET_LIKE_KEY]",
            )
            self.assertNotIn("do-not-copy-this", str(result))
            self.assertNotIn("also-secret", str(result))


    def test_json_conversation_extracts_text_and_people_without_promoting_identity(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "conversation.json"
            path.write_text(
                """{
  "title": "Planning chat",
  "messages": [
    {"author": {"name": "Thor"}, "content": {"parts": ["Ship the ingest fix first."]}},
    {"author": {"name": "Els"}, "content": {"parts": ["Then verify Memory and World."]}}
  ],
  "api_token": "do-not-copy-this"
}""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="raw_project/conversation.json",
                media_type="application/json",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertTrue(result["review_candidate_text_extracted"])
            self.assertIn("Ship the ingest fix first.", result["document_candidate"]["text"])
            self.assertIn("Then verify Memory and World.", result["document_candidate"]["text"])
            self.assertNotIn("do-not-copy-this", str(result))
            people = {item["raw_text"]: item for item in result["person_candidates"]}
            self.assertIn("Thor", people)
            self.assertIn("Els", people)
            self.assertEqual(people["Thor"]["relationship_role"], "author")
            self.assertFalse(result["document_candidate"]["authoritative"])

    def test_structured_message_redacts_secret_like_lines(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "message.json"
            path.write_text(
                json.dumps({
                    "messages": [{
                        "content": {
                            "parts": [
                                "safe line\napi_token: do-not-store\nstill safe"
                            ]
                        }
                    }]
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="message.json",
                media_type="application/json",
            )
            document = result["document_candidate"]
            self.assertIn("safe line", document["text"])
            self.assertIn("still safe", document["text"])
            self.assertNotIn("do-not-store", document["text"])
            self.assertEqual(document["secret_like_lines_redacted"], 1)

    def test_python_module_extracts_symbols_without_copying_source(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "decoder_engine.py"
            source = (
                "import json\n"
                "from pathlib import Path\n"
                "ENGINE_NAME = 'Thor'\n"
                "class DecoderEngine:\n"
                "    def decode(self, payload):\n"
                "        return payload\n"
            )
            path.write_text(source, encoding="utf-8")
            result = analyze_content(
                path,
                relative_path="engines/decoder_engine.py",
                media_type="text/x-python",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["parser"], "python-ast")
            self.assertIn("DecoderEngine", result["symbols"]["classes"])
            self.assertIn("decode", result["symbols"]["functions"])
            self.assertIn("ENGINE_NAME", result["symbols"]["assignments"])
            self.assertTrue(result["system_definition_candidate"])
            self.assertNotIn(source, str(result))

    def test_markdown_extracts_bounded_review_candidate_and_redacts_secret_lines(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Learning Thor Notes.md"
            path.write_text(
                "# Calibration notes\n"
                "BehavioralSelection is distinct from FormalSelection.\n"
                "api_token: super-secret-value\n"
                "OperationalWall is not the CalibrationOverlay.\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="raw_project/Learning Thor Notes.md",
                media_type="text/markdown",
            )
            self.assertEqual(result["status"], "profiled")
            self.assertTrue(result["review_candidate_text_extracted"])
            candidate = result["document_candidate"]
            self.assertFalse(candidate["authoritative"])
            self.assertEqual(candidate["review_state"], "candidate_only")
            self.assertIn(
                "BehavioralSelection is distinct from FormalSelection.",
                candidate["text"],
            )
            self.assertIn(
                "OperationalWall is not the CalibrationOverlay.",
                candidate["text"],
            )
            self.assertNotIn("super-secret-value", candidate["text"])
            self.assertNotIn("api_token", candidate["text"])
            self.assertEqual(candidate["secret_like_lines_redacted"], 1)

    def test_large_text_is_explicitly_deferred_not_marked_understood(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "large-config.json"
            path.write_bytes(b"x" * (70 * 1024))
            result = analyze_content(
                path,
                relative_path="engine/large-config.json",
                media_type="application/json",
                max_bytes=64 * 1024,
            )
            self.assertEqual(result["status"], "deferred_too_large")
            self.assertFalse(result["complete_file"])
            self.assertTrue(result["owner_review_required_for_learning"])


if __name__ == "__main__":
    unittest.main()
