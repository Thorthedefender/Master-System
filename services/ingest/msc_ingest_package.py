from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any, Iterable


LT_SUMMARY = "04_PACKAGE_SUMMARY.json"
LT_MANIFEST = "01_FILE_MANIFEST.jsonl"
LT_README = "00_MSC_INGEST_README.md"
LT_PACKAGE_PREFIX = "MSC-LT-INGEST-"

_SCREENSHOT_CLASSES = {
    "RAW_SCREENSHOT",
    "RAW_SCREENSHOT_CURRENT_RECOVERED",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
}

CONVERSATION_RECOVERY_SCHEMA = "MSC-LT-CONVERSATION-RECOVERY-1.0"
_CONVERSATION_SUPPLEMENT_SPECS = {
    "05_growth_fix_repair_conversation_supplement.md": {
        "canonical_source_label": (
            "Growth_Repair_Conversation_Supplement_2026-09-27"
        ),
        "recovery_scope": "growth_repair",
    },
    "06_cross_era_conversation_supplement.md": {
        "canonical_source_label": "Cross_Era_Conversation_Supplement",
        "recovery_scope": "cross_era",
    },
}


def _truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9._-]+", "-", str(value or "").strip().lower())
    return re.sub(r"-{2,}", "-", value).strip("-._") or "unknown"


def _conversation_recovery_descriptor(
    filename: str,
) -> dict[str, Any] | None:
    spec = _CONVERSATION_SUPPLEMENT_SPECS.get(
        str(filename or "").strip().casefold()
    )
    if not spec:
        return None
    return {
        "schema": CONVERSATION_RECOVERY_SCHEMA,
        "status": "conversation_derived_supplement",
        "source_role": "supplement",
        "canonical_source_label": spec["canonical_source_label"],
        "recovery_scope": spec["recovery_scope"],
        "content_origin": "conversation_derived_recovery",
        "source_kind": "conversation_recovery_supplement",
        "conversation_derived": True,
        "original_standalone_artifact_present": False,
        "original_standalone_artifact_identity_established": False,
        "supplement_bytes_are_not_original_artifact_bytes": True,
        "source_identity_applies_to": "supplement_bytes_only",
        "may_masquerade_as_original_artifact": False,
        "may_claim_original_artifact_hash": False,
        "may_claim_original_artifact_timestamp": False,
        "may_create_direct_evidence_by_provenance_alone": False,
        "semantic_promotion_requires_owner_review": True,
        "derived_engines_may_relabel_as_original": False,
    }


def _find_member(names: Iterable[str], basename: str) -> str | None:
    matches = [name for name in names if PurePosixPath(name).name == basename]
    if not matches:
        return None
    return sorted(matches, key=lambda value: (value.count("/"), len(value), value))[0]


def _raw_project_prefix(manifest_member: str) -> str:
    root = str(PurePosixPath(manifest_member).parent)
    return (root + "/raw_project/").lstrip("./")


def _project_route(artifact_class: str, era: str) -> tuple[str, str, str]:
    cls = str(artifact_class or "").strip().upper()
    era_slug = _slug(era)

    if cls in {
        "RAW_SCREENSHOT",
        "RAW_SCREENSHOT_CURRENT_RECOVERED",
        "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
    }:
        lane = (
            "raw-screenshots"
            if cls == "RAW_SCREENSHOT"
            else "recovered-current-screenshots"
            if cls == "RAW_SCREENSHOT_CURRENT_RECOVERED"
            else "recovered-historical-screenshots"
        )
        return (
            "knowledge",
            "raw_evidence",
            f"knowledge/learning-thor/{era_slug}/{lane}",
        )
    if cls == "CURRENT_TIMELINE":
        return "timeline", "timeline_or_event_data", f"timeline/learning-thor/{era_slug}"
    if cls in {"CURRENT_WALL_OR_RECALCULATION", "CANONICAL_HISTORICAL_RECONSTRUCTION"}:
        return "knowledge", "knowledge_artifact", f"knowledge/learning-thor/{era_slug}"
    if cls in {"GROWTH_ENGINE_RUNTIME_OR_CONFIG", "PERSONAL_GROWTH_RUNTIME"}:
        return "growth", "growth_data", "growth/Thor"
    if cls == "DECODER":
        return "archive", "decoder_model", "project/learning-thor/decoder"
    if cls == "CALIBRATION":
        return "archive", "calibration_model", "project/learning-thor/calibration"
    if cls in {"FORECAST_OR_PREDICTION", "SIMULATION_OR_SANDBOX"}:
        return "archive", "model_output", "project/learning-thor/non-observational-model-output"
    if cls in {"PROTOCOL_OR_ARCHITECTURE", "PROJECT_CONTROL_LIST", "MODEL_OR_PROJECT_ARTIFACT"}:
        return "archive", "project_artifact", "project/learning-thor/model-and-control"
    return "archive", "project_artifact", "project/learning-thor/package"


def _related_people(row: dict[str, Any]) -> list[str]:
    related: list[str] = []
    if _truthy(row.get("ellie_side_evidence")):
        related.extend(["Thor", "Els"])
    if _truthy(row.get("thor_growth_evidence")) and "Thor" not in related:
        related.append("Thor")
    return related


def _primary_person(row: dict[str, Any]) -> str | None:
    if _truthy(row.get("thor_growth_evidence")) and not _truthy(row.get("ellie_side_evidence")):
        return "Thor"
    return None


def _reference_map(zf: Any, manifest_rows: list[dict[str, Any]], raw_prefix: str) -> dict[str, list[str]]:
    screenshot_names = {
        PurePosixPath(str(row.get("relative_path") or "")).name
        for row in manifest_rows
        if str(row.get("artifact_class") or "").upper()
        in _SCREENSHOT_CLASSES
    }
    screenshot_names.discard("")
    if not screenshot_names:
        return {}

    refs: dict[str, list[str]] = {}
    text_suffixes = {".md", ".txt", ".json", ".jsonl", ".csv"}
    for row in manifest_rows:
        rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        suffix = PurePosixPath(rel).suffix.lower()
        if not rel or suffix not in text_suffixes:
            continue
        member = raw_prefix + rel
        try:
            info = zf.getinfo(member)
        except KeyError:
            continue
        if int(info.file_size) > 8 * 1024 * 1024:
            continue
        try:
            text = zf.read(member).decode("utf-8", errors="ignore")
        except Exception:
            continue
        for name in set(re.findall(r"(?<![A-Za-z0-9_.-])(\d+\.(?:jpg|jpeg|png|webp))(?![A-Za-z0-9_.-])", text, flags=re.I)):
            canonical = next((x for x in screenshot_names if x.lower() == name.lower()), None)
            if canonical:
                refs.setdefault(canonical, []).append(rel)

    for key, values in list(refs.items()):
        refs[key] = sorted(set(values))[:100]
    return refs



def _canonical_channel(heading: str) -> str | None:
    lowered = str(heading or "").casefold()
    if "direct dm" in lowered or "direct-dm" in lowered:
        return "direct_dm"
    if any(
        token in lowered
        for token in ("private group", "private-group")
    ):
        return "private_group"
    if any(
        token in lowered
        for token in (
            "big group",
            "big-group",
            "large group",
            "large-group",
            "public group",
        )
    ):
        return "big_group"
    if any(
        token in lowered
        for token in ("presence only", "online status", "last seen")
    ):
        return "presence"
    if "the squad" in lowered or "group" in lowered:
        return "group_unspecified"
    return None


def _canonical_timezone(text: str) -> str | None:
    match = re.search(
        r"\*\*Timezone:\*\*\s*([^\n]+)",
        text[:8000],
        flags=re.IGNORECASE,
    )
    return match.group(1).strip()[:200] if match else None


def _canonical_date(
    *,
    heading: str,
    relative_path: str,
    text: str,
) -> str | None:
    for value in (heading, relative_path, text[:2000]):
        match = re.search(r"20\d\d-\d\d-\d\d", str(value or ""))
        if match:
            return match.group(0)
    return None


def _canonical_messages(
    section: str,
    *,
    event_date: str,
    source_timezone: str | None,
    group_id: str,
) -> list[dict[str, Any]]:
    """Extract exact transcript text while excluding interpretive decode prose."""
    message_region = re.split(
        r"(?mi)^###\s+(?:decode|wall handling|wall result)\b",
        section,
        maxsplit=1,
    )[0]
    lines = message_region.splitlines()
    messages: list[dict[str, Any]] = []
    message_re = re.compile(
        r"^\s*(?:[-*]\s*)?\*\*"
        r"(\d{1,2}):(\d{2})\s+(.+?)\*\*(.*)$"
    )
    for index, line in enumerate(lines):
        match = message_re.match(line)
        if not match:
            continue
        hour, minute, bold_label, tail = match.groups()
        bold_label = str(bold_label or "").strip().rstrip(":")
        tail = str(tail or "").strip()

        reply_marker = re.search(
            r"\s*[—–-]\s*(?:formal\s+)?reply\b",
            bold_label,
            flags=re.IGNORECASE,
        )
        if reply_marker:
            speaker = bold_label[: reply_marker.start()].strip()
            descriptor = (
                bold_label[reply_marker.start() :].strip()
                + " "
                + tail
            ).strip()
        else:
            speaker = bold_label
            descriptor = tail
        if not speaker or len(speaker) > 120:
            continue

        reply_descriptor = re.sub(
            r"`[^`]*`",
            "",
            descriptor,
        ).strip()
        reply_descriptor = reply_descriptor.rstrip(":").strip() or None
        target_match = re.search(
            r"(?:formal\s+)?reply(?:\s+to)?\s+"
            r"([A-Za-z][A-Za-z0-9_.-]{0,80})"
            r"(?:\s+(\d{1,2}:\d{2}))?",
            reply_descriptor or "",
            flags=re.IGNORECASE,
        )
        target = target_match.group(1) if target_match else None
        target_time_label = (
            target_match.group(2) if target_match else None
        )
        reply_target_metadata = (
            {
                "schema": "MSC-LT-TELEGRAM-REPLY-METADATA-1.0",
                "explicit_reply_metadata": True,
                "formal_reply": True,
                "target_label": target,
                "target_time_label": target_time_label,
                "target_message_key": None,
                "raw_reply_descriptor": reply_descriptor,
                "source_confidence": (
                    "canonical_reference_explicit_reply_metadata"
                ),
                "adjacency_inferred": False,
            }
            if target
            else None
        )

        # Only exact backtick-quoted source-visible message text crosses this
        # bridge. Bracketed image descriptions remain derived timeline content.
        content = [
            " ".join(str(value).split())
            for value in re.findall(r"`([^`]+)`", tail)
            if str(value or "").strip()
        ]
        if not content:
            for following in lines[
                index + 1 : min(len(lines), index + 8)
            ]:
                clean = following.strip()
                if not clean:
                    if content:
                        break
                    continue
                if clean.startswith("#") or message_re.match(following):
                    break
                content.extend(
                    " ".join(str(value).split())
                    for value in re.findall(r"`([^`]+)`", clean)
                    if str(value or "").strip()
                )
                if content:
                    break
        exact_text = "\n".join(content)[:4000]
        if not exact_text:
            continue

        message_index = len(messages) + 1
        messages.append(
            {
                "message_key": f"{group_id}-message-{message_index}",
                "message_index": message_index,
                "event_time": (
                    f"{event_date}T{int(hour):02d}:{minute}:00"
                ),
                "source_time_precision": "minute_local",
                "source_timezone": source_timezone,
                "speaker_label": speaker,
                "target_label": target,
                "reply_descriptor": reply_descriptor,
                "reply_target_metadata": reply_target_metadata,
                "formal_reply": bool(reply_target_metadata),
                "modality": "text",
                "text": exact_text,
            }
        )
        if len(messages) >= 80:
            break
    return messages

def _canonical_interaction_decode_map(
    zf: Any,
    manifest_rows: list[dict[str, Any]],
    raw_prefix: str,
) -> dict[str, list[dict[str, Any]]]:
    """Extract screenshot-linked canonical message rows from package text.

    This is not OCR and does not infer image semantics. The bridge only accepts
    text sections that explicitly list a screenshot filename in the package's
    own Source archive/reference block.
    """
    screenshot_names = {
        PurePosixPath(str(row.get("relative_path") or "")).name
        for row in manifest_rows
        if str(row.get("artifact_class") or "").upper()
        in _SCREENSHOT_CLASSES
    }
    screenshot_names.discard("")
    if not screenshot_names:
        return {}

    candidates: dict[str, list[dict[str, Any]]] = {}
    class_priority = {
        "CURRENT_TIMELINE": 0,
        "CANONICAL_HISTORICAL_RECONSTRUCTION": 1,
    }
    for row in manifest_rows:
        rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        suffix = PurePosixPath(rel).suffix.lower()
        if not rel or suffix not in {".md", ".txt"}:
            continue
        member = raw_prefix + rel
        try:
            info = zf.getinfo(member)
        except KeyError:
            continue
        if int(info.file_size) > 8 * 1024 * 1024:
            continue
        try:
            text = zf.read(member).decode("utf-8", errors="ignore")
        except Exception:
            continue
        timezone = _canonical_timezone(text)
        headings = list(re.finditer(r"(?m)^##\s+(.+?)\s*$", text))
        if not headings:
            continue
        priority = class_priority.get(
            str(row.get("artifact_class") or "").strip().upper(),
            9,
        )
        for index, heading_match in enumerate(headings):
            start = heading_match.start()
            end = (
                headings[index + 1].start()
                if index + 1 < len(headings)
                else len(text)
            )
            section = text[start:end]
            found_names = set(
                re.findall(
                    r"(?<![A-Za-z0-9_.-])"
                    r"(\d+\.(?:jpg|jpeg|png|webp))"
                    r"(?![A-Za-z0-9_.-])",
                    section,
                    flags=re.IGNORECASE,
                )
            )
            linked = sorted(
                {
                    canonical
                    for name in found_names
                    for canonical in screenshot_names
                    if canonical.lower() == name.lower()
                }
            )
            if not linked:
                continue
            heading = heading_match.group(1).strip()
            event_date = _canonical_date(
                heading=heading,
                relative_path=rel,
                text=text,
            )
            if not event_date:
                continue
            group_seed = rel + "\n" + heading + "\n" + "|".join(linked)
            group_id = hashlib.sha256(
                group_seed.encode("utf-8")
            ).hexdigest()[:24]
            messages = _canonical_messages(
                section,
                event_date=event_date,
                source_timezone=timezone,
                group_id=group_id,
            )
            if not messages:
                continue
            canonical_channel = _canonical_channel(heading)
            canonical_payload = {
                "schema": "MSC-LT-CANONICAL-SCREENSHOT-DECODE-1.0",
                "group_id": group_id,
                "reference_path": rel,
                "reference_artifact_class": str(
                    row.get("artifact_class") or ""
                ).strip().upper(),
                "heading": heading[:1200],
                "event_date": event_date,
                "channel": canonical_channel,
                "channel_type": canonical_channel,
                "channel_source_confidence": (
                    "canonical_reference_heading"
                    if canonical_channel
                    else None
                ),
                "source_timezone": timezone,
                "linked_screenshot_names": linked[:100],
                "messages": messages,
                "content_origin": "package_canonical_reference_text",
                "ocr_performed": False,
                "image_semantics_inferred": False,
            }
            canonical_payload["section_sha256"] = hashlib.sha256(
                json.dumps(
                    canonical_payload,
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()
            for name in linked:
                candidates.setdefault(name, []).append(
                    {**canonical_payload, "_priority": priority}
                )

    result: dict[str, list[dict[str, Any]]] = {}
    for name, values in candidates.items():
        best_priority = min(int(item["_priority"]) for item in values)
        selected: list[dict[str, Any]] = []
        seen_groups: set[str] = set()
        for item in values:
            if int(item["_priority"]) != best_priority:
                continue
            group_id = str(item.get("group_id") or "")
            if not group_id or group_id in seen_groups:
                continue
            seen_groups.add(group_id)
            clean = dict(item)
            clean.pop("_priority", None)
            selected.append(clean)
            if len(selected) >= 2:
                break
        if selected:
            result[name] = selected
    return result


def parse_learning_thor_package(zf: Any) -> dict[str, Any] | None:
    """Translate a packaged Learning Thor corpus into MSC's trusted ingest manifest.

    The package's own manifest remains authoritative for provenance/classification.
    This translator does not invent screenshot semantics. It only preserves the
    package's declared evidence role and links raw screenshots to package text that
    explicitly references the same source filename.
    """
    names = [str(name) for name in zf.namelist()]
    summary_member = _find_member(names, LT_SUMMARY)
    manifest_member = _find_member(names, LT_MANIFEST)
    readme_member = _find_member(names, LT_README)
    if not summary_member or not manifest_member:
        return None

    summary = json.loads(zf.read(summary_member).decode("utf-8"))
    version = str(summary.get("package_version") or "")
    if not version.startswith(LT_PACKAGE_PREFIX):
        return None

    rows: list[dict[str, Any]] = []
    for line in zf.read(manifest_member).decode("utf-8-sig").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not isinstance(item, dict):
            raise ValueError("Learning Thor package manifest rows must be JSON objects")
        rows.append(item)

    expected_count = int(summary.get("raw_project_file_count") or 0)
    if expected_count and len(rows) != expected_count:
        raise ValueError(
            f"Learning Thor package manifest count mismatch: {len(rows)} != {expected_count}"
        )

    raw_prefix = _raw_project_prefix(manifest_member)
    # A known conversation recovery member cannot become a screenshot's
    # canonical transcript merely by being listed in the raw manifest.
    reference_rows = [
        row for row in rows
        if not _conversation_recovery_descriptor(
            PurePosixPath(str(row.get("relative_path") or "").replace("\\", "/")).name
        )
    ]
    refs = _reference_map(zf, reference_rows, raw_prefix)
    canonical_decodes = _canonical_interaction_decode_map(
        zf,
        reference_rows,
        raw_prefix,
    )
    artifacts: list[dict[str, Any]] = []

    for row in rows:
        project_rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        if not project_rel:
            raise ValueError("Learning Thor package manifest row is missing relative_path")
        member_path = raw_prefix + project_rel
        try:
            info = zf.getinfo(member_path)
        except KeyError as exc:
            raise ValueError(f"Learning Thor package is missing manifest member: {project_rel}") from exc

        expected_sha = str(row.get("sha256") or "").strip().lower()
        if len(expected_sha) != 64:
            raise ValueError(f"Learning Thor package has invalid sha256 for {project_rel}")

        artifact_class = str(row.get("artifact_class") or "").strip().upper()
        era = str(row.get("era") or "").strip()
        domain, artifact_type, destination = _project_route(artifact_class, era)
        related = _related_people(row)
        filename = PurePosixPath(project_rel).name
        canonical_refs = (
            refs.get(filename, [])
            if artifact_class in _SCREENSHOT_CLASSES
            else []
        )
        canonical_interaction_decode = (
            canonical_decodes.get(filename, [])
            if artifact_class in _SCREENSHOT_CLASSES
            else []
        )
        duplicate_size = int(row.get("duplicate_group_size") or 1)

        artifacts.append({
            "path": member_path,
            "domain": domain,
            "artifact_type": artifact_type,
            "destination": destination,
            "person_ref": _primary_person(row),
            "project_scoped": domain in {"knowledge", "timeline", "archive"},
            "trusted_package_manifest": True,
            "package_version": version,
            "project_relative_path": project_rel,
            "event_date_from_path": str(
                row.get("event_date_from_path") or ""
            ),
            "era": era,
            "artifact_class": artifact_class,
            "source_tier": str(row.get("source_tier") or ""),
            "ellie_side_evidence": _truthy(row.get("ellie_side_evidence")),
            "thor_growth_evidence": _truthy(row.get("thor_growth_evidence")),
            "raw_source": _truthy(row.get("raw_source")),
            "related_person_refs": related,
            "expected_sha256": expected_sha,
            "manifest_size_bytes": int(row.get("size_bytes") or info.file_size),
            "evidence_credit": "zero_additional_credit" if duplicate_size > 1 else "eligible_once",
            "duplicate_group_size": duplicate_size,
            "duplicate_paths": str(row.get("duplicate_paths") or ""),
            "notes": str(row.get("notes") or ""),
            "canonical_reference_paths": canonical_refs,
            "canonical_decode_available": bool(canonical_refs),
            "canonical_interaction_decode": canonical_interaction_decode,
            "canonical_interaction_decode_available": bool(
                canonical_interaction_decode
            ),
        })

        # Preserve the manifest byte verification fields, but not a conflicting
        # authority claim for a recognized conversation-recovery member.
        recovery = _conversation_recovery_descriptor(filename)
        if recovery:
            artifacts[-1].update({
                "domain": "archive",
                "artifact_type": "conversation_derived_supplement",
                "destination": "project/learning-thor/conversation-recovery",
                "person_ref": None,
                "project_scoped": True,
                "event_date_from_path": "",
                "era": "",
                "artifact_class": "CONVERSATION_DERIVED_SUPPLEMENT",
                "source_tier": "CONVERSATION_DERIVED_SUPPLEMENT",
                "source_kind": "conversation_recovery_supplement",
                "content_origin": "conversation_derived_recovery",
                "raw_source": False,
                "ellie_side_evidence": False,
                "thor_growth_evidence": False,
                "related_person_refs": [],
                "evidence_credit": "none",
                "canonical_reference_paths": [],
                "canonical_decode_available": False,
                "canonical_interaction_decode": [],
                "canonical_interaction_decode_available": False,
                "conversation_recovery": recovery,
            })

    package_root = str(PurePosixPath(manifest_member).parent)
    declared_members = {item["path"] for item in artifacts}
    for name in names:
        if name.endswith("/") or name in declared_members:
            continue
        if not name.startswith(package_root + "/"):
            continue
        base = PurePosixPath(name).name
        if base in {LT_MANIFEST}:
            continue
        conversation_recovery = _conversation_recovery_descriptor(base)
        if conversation_recovery:
            artifacts.append({
                "path": name,
                "domain": "archive",
                "artifact_type": "conversation_derived_supplement",
                "destination": "project/learning-thor/conversation-recovery",
                "project_scoped": True,
                "trusted_package_manifest": True,
                "package_version": version,
                "artifact_class": "CONVERSATION_DERIVED_SUPPLEMENT",
                "source_tier": "CONVERSATION_DERIVED_SUPPLEMENT",
                "source_kind": "conversation_recovery_supplement",
                "content_origin": "conversation_derived_recovery",
                "raw_source": False,
                "related_person_refs": [],
                "evidence_credit": "none",
                "conversation_recovery": conversation_recovery,
            })
        else:
            artifacts.append({
                "path": name,
                "domain": "archive",
                "artifact_type": "package_control_artifact",
                "destination": "project/learning-thor/package-control",
                "project_scoped": True,
                "trusted_package_manifest": True,
                "package_version": version,
                "artifact_class": "PACKAGE_CONTROL",
                "source_tier": "CONTROL_ARTIFACT",
                "related_person_refs": [],
                "evidence_credit": "none",
            })

    return {
        "schema": "MSC-INGEST-MANIFEST-1.0",
        "source_project": "Learning Thor",
        "defaults": {
            "source_project": "Learning Thor",
            "trusted_package_manifest": True,
            "package_version": version,
        },
        "artifacts": artifacts,
        "package": {
            "kind": "learning-thor-full-ingest",
            "version": version,
            "manifest_member": manifest_member,
            "summary_member": summary_member,
            "readme_member": readme_member,
            "raw_project_file_count": len(rows),
            "raw_screenshot_count": int(summary.get("raw_screenshot_count") or 0),
            "historical_raw_screenshot_pixels_present": bool(
                summary.get("historical_raw_screenshot_pixels_present")
            ),
        },
    }


def verify_manifest_artifact(hints: dict[str, Any], *, sha256: str, size_bytes: int) -> None:
    if not hints.get("trusted_package_manifest"):
        return
    expected_sha = str(hints.get("expected_sha256") or "").strip().lower()
    if expected_sha and expected_sha != str(sha256).lower():
        raise ValueError(
            f"trusted package sha256 mismatch for {hints.get('project_relative_path') or hints.get('path')}"
        )
    expected_size = hints.get("manifest_size_bytes")
    if expected_size is not None and int(expected_size) != int(size_bytes):
        raise ValueError(
            f"trusted package size mismatch for {hints.get('project_relative_path') or hints.get('path')}"
        )
