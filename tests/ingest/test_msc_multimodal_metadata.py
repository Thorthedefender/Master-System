import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_multimodal_metadata import analyze_artifact  # noqa: E402


class MultimodalMetadataTests(unittest.TestCase):
    def test_text_profiles_without_copying_raw_text(self):
        state = analyze_artifact(
            "notes/example.txt",
            media_type="text/plain",
            size_bytes=12,
            sample_text="hello world\n",
        )
        self.assertEqual(state["modality"], "text")
        self.assertEqual(state["extraction"]["status"], "text_sample_profiled")
        self.assertFalse(state["extraction"]["raw_text_copied_to_metadata"])
        self.assertFalse(state["extraction"]["model_required"])
        self.assertEqual(state["layers"]["searchable_metadata"], "available")

    def test_image_audio_video_are_honest_about_pending_models(self):
        for path, media, modality in (
            ("photo.jpg", "image/jpeg", "image"),
            ("voice.m4a", "audio/mp4", "audio"),
            ("clip.mp4", "video/mp4", "video"),
        ):
            state = analyze_artifact(path, media_type=media, size_bytes=1234)
            self.assertEqual(state["modality"], modality)
            self.assertTrue(state["extraction"]["model_required"])
            self.assertEqual(state["layers"]["embeddings_or_features"], "pending_model")
            self.assertEqual(state["layers"]["derived_knowledge"], "pending_learning_fabric")


if __name__ == "__main__":
    unittest.main()
