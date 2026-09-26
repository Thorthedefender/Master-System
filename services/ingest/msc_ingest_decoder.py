from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional


REQUEST_SCHEMA = "MSC-INGEST-DECODER-REQUEST-1.0"
RESPONSE_SCHEMA = "MSC-INGEST-DECODER-RESPONSE-1.0"
_ALLOWED_DERIVATIONS = {"observed", "extracted", "inferred", "documented"}


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except ValueError:
        return default


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


def decoder_status() -> dict[str, Any]:
    endpoint = os.environ.get("MSC_INGEST_DECODER_URL", "").strip()
    identity_url = os.environ.get("MSC_INGEST_IDENTITY_URL", "").strip()
    return {
        "schema": "MSC-INGEST-DECODER-STATUS-1.0",
        "configured": bool(endpoint),
        "endpoint_configured": bool(endpoint),
        "credential_configured": bool(os.environ.get("MSC_INGEST_DECODER_TOKEN")),
        "credential_exposed": False,
        "identity_roster_configured": bool(identity_url),
        "timeout_seconds": _float_env("MSC_INGEST_DECODER_TIMEOUT_SECONDS", 120.0),
        "max_bytes": _int_env("MSC_INGEST_DECODER_MAX_BYTES", 20 * 1024 * 1024),
        "automatic_authoritative_write": False,
        "semantic_outputs_are_candidates": True,
    }


def _identity_roster() -> list[dict[str, str]]:
    url = os.environ.get("MSC_INGEST_IDENTITY_URL", "").strip()
    if not url:
        return []
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"Accept": "application/json", "User-Agent": "MSC-Ingest-Decoder/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
    except Exception:
        return []
    people = payload.get("people") if isinstance(payload, dict) else None
    if not isinstance(people, list):
        return []
    result = []
    for item in people:
        if not isinstance(item, dict):
            continue
        person_id = str(item.get("person_id") or "").strip()
        display_name = str(item.get("display_name") or "").strip()
        if person_id:
            result.append({"person_id": person_id, "display_name": display_name})
    return result


def _resolve_people(labels: list[str], roster: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    index: dict[str, set[str]] = {}
    for person in roster:
        pid = person["person_id"]
        for raw in (pid, person.get("display_name") or ""):
            key = raw.strip().casefold()
            if key:
                index.setdefault(key, set()).add(pid)
    resolved: list[str] = []
    unresolved: list[str] = []
    for label in labels:
        raw = str(label or "").strip()
        if not raw:
            continue
        matches = index.get(raw.casefold(), set())
        if len(matches) == 1:
            pid = next(iter(matches))
            if pid not in resolved:
                resolved.append(pid)
        else:
            unresolved.append(raw)
    return resolved, unresolved


def _validated_observations(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    clean = []
    for item in raw[:500]:
        if not isinstance(item, dict):
            continue
        feature_type = str(item.get("feature_type") or "").strip()[:200]
        if not feature_type:
            continue
        try:
            confidence = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))
        derivation = str(item.get("derivation_type") or "extracted").strip().lower()
        if derivation not in _ALLOWED_DERIVATIONS:
            derivation = "extracted"
        clean.append({
            "feature_type": feature_type,
            "value": item.get("value"),
            "confidence": confidence,
            "derivation_type": derivation,
        })
    return clean


def decode_image(
    path: Path | str,
    *,
    artifact_id: str,
    relative_path: str,
    sha256: str,
    media_type: str,
    context: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    endpoint = os.environ.get("MSC_INGEST_DECODER_URL", "").strip()
    context = context if isinstance(context, dict) else {}
    prior_refs = context.get("canonical_decode_refs")
    if isinstance(prior_refs, list) and prior_refs:
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "linked_prior_canonical_decode",
            "canonical_decode_refs": [str(x) for x in prior_refs if str(x).strip()],
            "provider_invoked": False,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
        }
    if not endpoint:
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": False,
            "provider_configured": False,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
            "reason": "semantic decoder provider is not configured",
        }

    source = Path(path)
    max_bytes = _int_env("MSC_INGEST_DECODER_MAX_BYTES", 20 * 1024 * 1024)
    size = source.stat().st_size
    if size > max_bytes:
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": False,
            "provider_configured": True,
            "requires_review": True,
            "observations": [],
            "related_person_refs": [],
            "reason": f"artifact size {size} exceeds decoder inline limit {max_bytes}",
        }

    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != sha256:
        raise ValueError("decoder source SHA-256 mismatch")

    roster = _identity_roster()
    payload = {
        "schema": REQUEST_SCHEMA,
        "artifact": {
            "artifact_id": artifact_id,
            "relative_path": relative_path,
            "sha256": sha256,
            "media_type": media_type,
            "size_bytes": len(raw),
        },
        "content": {
            "encoding": "base64",
            "data": base64.b64encode(raw).decode("ascii"),
        },
        "identity_roster": roster,
        "context": context,
        "protocol": {
            "name": "MSC Screenshot Decoder",
            "source_hierarchy": [
                "tier1_visible_pixels_text_timestamps_ui",
                "tier2_owner_report",
                "tier3_derived_inference",
            ],
            "order": [
                "visible_source_content",
                "delivery_read_state",
                "exact_view_timing",
                "channel_context",
                "presence_ui_metadata",
                "behavioral_model_interpretation",
            ],
            "rules": [
                "preserve ambiguity as unresolved",
                "do not convert UI metadata into relational evidence",
                "do not infer hidden intent from nonresponse while unseen",
                "return observable/extracted facts separately from inference",
                "use identity_roster person ids when a person can be resolved",
            ],
        },
    }
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "MSC-Ingest-Decoder/1.0",
    }
    token = os.environ.get("MSC_INGEST_DECODER_TOKEN", "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    timeout = _float_env("MSC_INGEST_DECODER_TIMEOUT_SECONDS", 120.0)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read(4 * 1024 * 1024 + 1)
            status = int(response.status)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace")
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": True,
            "provider_configured": True,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
            "reason": f"decoder provider HTTP {exc.code}: {detail[:1000]}",
        }
    except Exception as exc:
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": True,
            "provider_configured": True,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
            "reason": f"decoder provider unavailable: {exc}",
        }
    if status < 200 or status >= 300 or len(body) > 4 * 1024 * 1024:
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": True,
            "provider_configured": True,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
            "reason": f"invalid decoder provider response status={status}",
        }
    try:
        result = json.loads(body.decode("utf-8") or "{}")
    except Exception:
        result = {}
    if not isinstance(result, dict) or result.get("ok") is not True or str(result.get("status") or "").lower() != "completed":
        return {
            "schema": RESPONSE_SCHEMA,
            "status": "pending_decoder",
            "provider_invoked": True,
            "provider_configured": True,
            "requires_review": False,
            "observations": [],
            "related_person_refs": [],
            "reason": str(result.get("error") if isinstance(result, dict) else "") or "decoder provider returned invalid completion payload",
        }

    raw_people = result.get("related_people")
    labels: list[str] = []
    if isinstance(raw_people, list):
        for item in raw_people:
            if isinstance(item, dict):
                labels.append(str(item.get("person_id") or item.get("display_name") or item.get("label") or ""))
            else:
                labels.append(str(item))
    primary_label = str(result.get("primary_person") or "").strip()
    if primary_label:
        labels.append(primary_label)
    resolved, unresolved = _resolve_people(labels, roster)
    primary_resolved = None
    if primary_label:
        primary_matches, _ = _resolve_people([primary_label], roster)
        primary_resolved = primary_matches[0] if len(primary_matches) == 1 else None

    try:
        overall_confidence = float(result.get("confidence", 0.5))
    except (TypeError, ValueError):
        overall_confidence = 0.5
    overall_confidence = max(0.0, min(1.0, overall_confidence))
    provider_review = bool(result.get("requires_review"))
    return {
        "schema": RESPONSE_SCHEMA,
        "status": "decoded",
        "provider_invoked": True,
        "provider_configured": True,
        "confidence": overall_confidence,
        "requires_review": provider_review or bool(unresolved),
        "primary_person_ref": primary_resolved,
        "related_person_refs": resolved,
        "unresolved_person_labels": unresolved,
        "channel": result.get("channel") if isinstance(result.get("channel"), dict) else {},
        "timeline": result.get("timeline") if isinstance(result.get("timeline"), list) else [],
        "observations": _validated_observations(result.get("observations")),
        "project_ref": str(result.get("project_ref") or "").strip() or None,
        "source_preserved": True,
        "authoritative_write_performed": False,
    }


def reprocess_pending_decoders(store: Any, *, limit: int = 100) -> dict[str, Any]:
    limit = max(1, min(int(limit), 1000))
    with store.connect() as c:
        rows = c.execute(
            """
            SELECT * FROM artifacts
            WHERE media_type LIKE 'image/%' AND status!='REJECTED'
            ORDER BY updated_at,id
            LIMIT ?
            """,
            (limit * 4,),
        ).fetchall()
    processed = 0
    decoded = 0
    pending = 0
    affected: set[str] = set()
    for row in rows:
        if processed >= limit:
            break
        artifact = dict(row)
        try:
            metadata = json.loads(artifact.get("metadata_json") or "{}")
        except json.JSONDecodeError:
            metadata = {}
        decoder = metadata.get("decoder") if isinstance(metadata.get("decoder"), dict) else {}
        status = str(decoder.get("status") or "pending_decoder")
        if status not in {"pending_decoder", "provider_not_configured", "decoder_failed"}:
            continue
        staged_path = str(artifact.get("staged_path") or "")
        if not staged_path or not Path(staged_path).is_file():
            continue
        corpus = metadata.get("corpus") if isinstance(metadata.get("corpus"), dict) else {}
        result = decode_image(
            staged_path,
            artifact_id=str(artifact["id"]),
            relative_path=str(artifact["relative_path"]),
            sha256=str(artifact["sha256"]),
            media_type=str(artifact["media_type"]),
            context={
                "project_ref": corpus.get("project_ref"),
                "artifact_class": corpus.get("artifact_class"),
                "era": corpus.get("era"),
                "source_tier": corpus.get("source_tier"),
                "canonical_decode_refs": decoder.get("canonical_decode_refs") or [],
            },
        )
        metadata["decoder"] = result
        metadata["related_person_refs"] = result.get("related_person_refs") or []
        from msc_ingest_store import utc_now
        with store.connect() as c:
            c.execute(
                "UPDATE artifacts SET metadata_json=?,updated_at=? WHERE id=?",
                (json.dumps(metadata, sort_keys=True), utc_now(), artifact["id"]),
            )
        store.event(
            job_id=artifact["job_id"],
            artifact_id=artifact["id"],
            event_type="ARTIFACT_DECODER_UPDATED",
            detail={
                "status": result.get("status"),
                "requires_review": result.get("requires_review"),
                "related_person_refs": result.get("related_person_refs") or [],
            },
        )
        processed += 1
        affected.add(str(artifact["job_id"]))
        if result.get("status") == "decoded":
            decoded += 1
        else:
            pending += 1
    return {
        "ok": True,
        "processed": processed,
        "decoded": decoded,
        "pending": pending,
        "affected_job_ids": sorted(affected),
        "decoder": decoder_status(),
    }
