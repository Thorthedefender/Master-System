"""CAP-285: offline revision receipts for opaque derived artifacts.

No interpretation generation, text access, source discovery, identity
resolution, persistence, or relationship-state authority is provided.
Digests are caller-supplied references, not authenticated source bytes.
"""
import hashlib
import json
import re
from datetime import datetime, timezone

SCHEMA = "MSC-HISTORIAN-DERIVED-REVISION-RECEIPT-1.0"


def _digest(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("lowercase SHA-256 digest required")
    return value


def _stamp(value):
    if not isinstance(value, str):
        raise ValueError("aware revision timestamp required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError
        return parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError("aware revision timestamp required") from None


def _fingerprint(payload):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _record(*, source_sha256, artifact_sha256, context_manifest_sha256,
            recorded_at, version, predecessor_sha256):
    core = {
        "schema": SCHEMA,
        "version": version,
        "predecessor_sha256": predecessor_sha256,
        "source_sha256": _digest(source_sha256),
        "artifact_sha256": _digest(artifact_sha256),
        "context_manifest_sha256": _digest(context_manifest_sha256),
        "recorded_at": _stamp(recorded_at).isoformat(),
        "authority": "derived_only",
        "formal_reply_authority": False,
        "source_mutation_allowed": False,
        "state_mutation_allowed": False,
    }
    return dict(core, receipt_sha256=_fingerprint(core))


def verify_revision_chain(history):
    """Check internal consistency; does not authenticate or certify history."""
    prior = None
    for index, row in enumerate(history, 1):
        if not isinstance(row, dict):
            raise ValueError("invalid revision receipt")
        expected = _record(
            source_sha256=row.get("source_sha256"),
            artifact_sha256=row.get("artifact_sha256"),
            context_manifest_sha256=row.get("context_manifest_sha256"),
            recorded_at=row.get("recorded_at"),
            version=index,
            predecessor_sha256=prior["receipt_sha256"] if prior else None,
        )
        if row != expected or type(row.get("version")) is not int:
            raise ValueError("revision receipt mismatch")
        if prior:
            if row["source_sha256"] != prior["source_sha256"]:
                raise ValueError("immutable source digest changed")
            if _stamp(row["recorded_at"]) < _stamp(prior["recorded_at"]):
                raise ValueError("revision timestamp moved backward")
            if (row["artifact_sha256"], row["context_manifest_sha256"]) == (
                    prior["artifact_sha256"], prior["context_manifest_sha256"]):
                raise ValueError("unchanged revision")
        prior = row
    return True


def append_revision(history, *, source_sha256, artifact_sha256,
                    context_manifest_sha256, recorded_at):
    """Return a new independent chain without editing the supplied receipts."""
    prior_rows = list(history)
    verify_revision_chain(prior_rows)
    prior = prior_rows[-1] if prior_rows else None
    receipt = _record(
        source_sha256=source_sha256, artifact_sha256=artifact_sha256,
        context_manifest_sha256=context_manifest_sha256, recorded_at=recorded_at,
        version=len(prior_rows) + 1,
        predecessor_sha256=prior["receipt_sha256"] if prior else None,
    )
    result = [dict(row) for row in prior_rows] + [receipt]
    verify_revision_chain(result)
    return result
