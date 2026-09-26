from __future__ import annotations

import io
import warnings
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps


class PreviewError(ValueError):
    pass


Image.MAX_IMAGE_PIXELS = 100_000_000


def _contained_file(path_value: str, staging_root: Path) -> Path:
    path = Path(str(path_value or ""))
    if not path.is_file():
        raise PreviewError("staged artifact is unavailable")
    root = staging_root.resolve()
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise PreviewError("staged artifact is outside the ingest staging root")
    return resolved


def render_image_preview(
    artifact: dict[str, Any],
    *,
    staging_root: Path,
    max_edge: int = 512,
    max_source_bytes: int = 128 * 1024 * 1024,
) -> tuple[bytes, str]:
    """Render a bounded JPEG preview from an ingest-owned staged image."""
    media_type = str(artifact.get("media_type") or "").lower()
    if not media_type.startswith("image/"):
        raise PreviewError("artifact is not an image")

    source = _contained_file(str(artifact.get("staged_path") or ""), staging_root)
    size = int(source.stat().st_size)
    if size <= 0:
        raise PreviewError("staged image is empty")
    if size > int(max_source_bytes):
        raise PreviewError("staged image exceeds preview source limit")

    edge = max(64, min(int(max_edge), 1024))
    output = io.BytesIO()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as image:
                image.seek(0)
                frame = ImageOps.exif_transpose(image)
                frame.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                if frame.mode not in {"RGB", "L"}:
                    if "A" in frame.getbands():
                        rgba = frame.convert("RGBA")
                        background = Image.new("RGB", rgba.size, (255, 255, 255))
                        background.paste(rgba, mask=rgba.getchannel("A"))
                        frame = background
                    else:
                        frame = frame.convert("RGB")
                elif frame.mode == "L":
                    frame = frame.convert("RGB")
                frame.save(output, format="JPEG", quality=82, optimize=True)
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise PreviewError(f"image preview failed: {exc}") from exc

    return output.getvalue(), "image/jpeg"
