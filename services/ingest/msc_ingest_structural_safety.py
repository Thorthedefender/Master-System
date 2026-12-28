"""Bounded text, CSV and binary structural evidence; no semantic inference."""
import codecs
import csv
import io
import re
from pathlib import PurePosixPath

TEXT_DECODING_SCHEMA = "MSC-INGEST-TEXT-DECODING-1.0"
BINARY_SCHEMA = "MSC-INGEST-BINARY-METADATA-1.0"
CSV_MAX_ROWS = 10000
CSV_MAX_COLUMNS = 512


def decode_text(raw, *, complete=True):
    """Accept strict UTF or explicit Unicode BOM; incomplete prefixes may end mid-character."""
    encoding = "utf-8"
    for bom, candidate in (
        (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
    ):
        if raw.startswith(bom):
            encoding = candidate
            break
    try:
        decoder = codecs.getincrementaldecoder(encoding)(errors="strict")
        text = decoder.decode(raw, final=complete)
        if "\x00" in text:
            raise UnicodeError("unexpected NUL in decoded text")
        return text, {"schema": TEXT_DECODING_SCHEMA, "status": "decoded",
                      "encoding": encoding, "bytes": len(raw),
                      "lossy": False, "structured_parse_allowed": True}
    except UnicodeError:
        # No guesses at legacy code pages; never parse replacement text as data.
        return None, {"schema": TEXT_DECODING_SCHEMA, "status": "decode_failed",
                      "encoding": encoding, "bytes": len(raw), "lossy": False,
                      "structured_parse_allowed": False, "recoverable": True,
                      "error_code": "invalid_unicode_or_binary_text"}


def csv_structure(text, *, delimiter=","):
    """Strict, bounded structural profile without cell values or identity candidates."""
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    rows = columns = ragged = 0
    first_width = None
    for row in reader:
        if rows >= CSV_MAX_ROWS:
            return {"rows": rows, "columns_max": columns, "ragged_rows": ragged,
                    "truncated": True, "cell_values_copied": False}
        if len(row) > CSV_MAX_COLUMNS:
            raise ValueError("csv_column_limit")
        if first_width is None:
            first_width = len(row)
        elif len(row) != first_width:
            ragged += 1
        rows += 1
        columns = max(columns, len(row))
    return {"rows": rows, "columns_max": columns, "ragged_rows": ragged,
            "truncated": False, "cell_values_copied": False}


def binary_metadata(relative_path, media_type, size_bytes, format_evidence, modality):
    """Record only normalized technical facts. Never parse EXIF or location."""
    if modality == "text":
        return None
    suffix = PurePosixPath(relative_path).suffix.lower()
    suffix = suffix if re.fullmatch(r"\.[a-z0-9]{1,16}", suffix) else None
    mime = str(media_type or "").split(";", 1)[0].strip().lower()
    if not re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", mime):
        mime = "application/octet-stream"
    allowed_conditions = {"signature_mismatch", "unknown_format", "signature_consistent", "not_verified"}
    families = {"pdf", "png", "jpeg", "gif", "zip", "gzip", "bzip2", "xz", "7z", "rar", "ole", "executable"}
    condition = format_evidence.get("condition")
    family = format_evidence.get("signature_family")
    return {"schema": BINARY_SCHEMA, "parser_version": "MSC-INGEST-FORMAT-EVIDENCE-1.0",
            "modality": modality if modality in {"image", "audio", "video", "binary"} else "binary",
            "extension": suffix, "declared_media_type": mime,
            "size_bytes": max(0, int(size_bytes)),
            "signature_condition": condition if condition in allowed_conditions else "not_verified",
            "signature_family": family if family in families else None,
            "full_content_validated": False, "embedded_metadata_extracted": False,
            "identity_or_location_inferred": False}
