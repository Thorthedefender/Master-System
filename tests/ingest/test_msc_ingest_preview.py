import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from PIL import Image  # noqa: E402
from msc_ingest_preview import PreviewError, render_image_preview  # noqa: E402


class IngestPreviewTests(unittest.TestCase):
    def test_preview_is_bounded_jpeg_inside_staging_root(self):
        with tempfile.TemporaryDirectory(prefix="msc-preview-") as td:
            root = Path(td) / "staged"
            source = root / "ing_test" / "photo.png"
            source.parent.mkdir(parents=True)
            Image.new("RGB", (1600, 900), (24, 48, 72)).save(source, format="PNG")

            raw, content_type = render_image_preview(
                {
                    "media_type": "image/png",
                    "staged_path": str(source),
                },
                staging_root=root,
                max_edge=320,
            )
            self.assertEqual(content_type, "image/jpeg")
            preview_path = Path(td) / "preview.jpg"
            preview_path.write_bytes(raw)
            with Image.open(preview_path) as preview:
                self.assertLessEqual(max(preview.size), 320)
                self.assertEqual(preview.format, "JPEG")

    def test_preview_refuses_non_image_and_paths_outside_staging(self):
        with tempfile.TemporaryDirectory(prefix="msc-preview-safe-") as td:
            root = Path(td) / "staged"
            root.mkdir()
            outside = Path(td) / "outside.jpg"
            Image.new("RGB", (10, 10), (1, 2, 3)).save(outside, format="JPEG")

            with self.assertRaises(PreviewError):
                render_image_preview(
                    {"media_type": "text/plain", "staged_path": str(outside)},
                    staging_root=root,
                )
            with self.assertRaises(PreviewError):
                render_image_preview(
                    {"media_type": "image/jpeg", "staged_path": str(outside)},
                    staging_root=root,
                )


if __name__ == "__main__":
    unittest.main()
