"""Conservative multimodal metadata extraction for MSC ingest.

This layer identifies modality and records what can be established without
pretending that unavailable image/audio/video models have already analyzed the
content. Raw source bytes remain in ingest-owned staging/source archives.
"""
from __future__ import annotations

import hashlib
import mimetypes
from pathlib import PurePosixPath
from typing import Any


SCHEMA = "MSC-MULTIMODAL-METADATA-1.0"


def modality_for(media_type: str, relative_path: str) -> str:
    media = str(media_type or "").lower()
    if media.startswith("image/"):
        return "image"
    if media.startswith("audio/"):
        return "audio"
    if media.startswith("video/"):
        return "video"
    if media.startswith("text/"):
        return "text"
    suffix = PurePosixPath(relative_path).suffix.lower()
    if suffix in {".json", ".md", ".txt", ".csv", ".log", ".yaml", ".yml", ".xml", ".html", ".htm"}:
        return "text"
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic"}:
        return "image"
    if suffix in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}:
        return "audio"
    if suffix in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
        return "video"
    return "binary"


def planned_features(modality: str) -> list[str]:
    return {
        "text": [
            "language_and_writing_patterns",
            "entities_relationships_and_lore",
            "semantic_embeddings",
        ],
        "image": [
            "visual_characteristics",
            "clothing_and_scene_continuity",
            "species_and_anatomy_features",
            "visual_style_embeddings",
        ],
        "audio": [
            "speech_transcription",
            "voice_cadence_and_prosody",
            "speaker_and_audio_embeddings",
        ],
        "video": [
            "speech_transcription",
            "voice_cadence_and_prosody",
            "visual_characteristics",
            "scene_and_motion_continuity",
            "species_and_anatomy_features",
            "audio_visual_embeddings",
        ],
        "binary": ["format_specific_extraction"],
    }.get(modality, ["format_specific_extraction"])


def analyze_artifact(
    relative_path: str,
    *,
    media_type: str | None = None,
    size_bytes: int = 0,
    sample_text: str = "",
) -> dict[str, Any]:
    detected_media = media_type or mimetypes.guess_type(relative_path)[0] or "application/octet-stream"
    modality = modality_for(detected_media, relative_path)
    sample = sample_text[:32768]

    extraction: dict[str, Any] = {
        "status": "metadata_only",
        "planned_features": planned_features(modality),
        "model_required": modality in {"image", "audio", "video", "binary"},
    }
    if modality == "text":
        extraction.update({
            "status": "text_sample_profiled",
            "model_required": False,
            "sample_characters": len(sample),
            "sample_lines": 0 if not sample else sample.count("\n") + 1,
            "sample_words": len(sample.split()),
            "sample_sha256": hashlib.sha256(sample.encode("utf-8")).hexdigest() if sample else None,
            "raw_text_copied_to_metadata": False,
        })

    return {
        "schema": SCHEMA,
        "modality": modality,
        "media_type": detected_media,
        "extension": PurePosixPath(relative_path).suffix.lower() or None,
        "size_bytes": int(size_bytes),
        "source_preserved": True,
        "extraction": extraction,
        "layers": {
            "original_asset": "staged/source-archive",
            "searchable_metadata": "available",
            "transcription_or_extracted_data": "pending_model" if extraction["model_required"] else "profiled",
            "embeddings_or_features": "pending_model",
            "entity_relationship_links": "pending_learning_fabric",
            "derived_knowledge": "pending_learning_fabric",
        },
    }
