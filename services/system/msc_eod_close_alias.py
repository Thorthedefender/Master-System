"""CAP-003 guarded formal-EOD alias. No guessed EOD payload or native freeze."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping
from zoneinfo import ZoneInfo

SCHEMA = "MSC-EOD-CLOSE-ALIAS-1.0"
LOCAL_ZONE = ZoneInfo("America/Chicago")
FULL_CLOSE_PHRASES = frozenset({
    "close the day", "eod", "eod close", "formal eod close",
    "end of day close", "bedtime close", "close day",
})
AMBIGUOUS_PHRASES = frozenset({"bedtime", "good night", "night", "done for today"})
STAGED_FIELDS = frozenset({
    "snapshot_id", "source_horizon", "summary", "weekly_goal_state",
    "feature_outputs", "dc_obs10", "live_calibration_overlay",
    "floor_ratchet_decisions", "frontier_updates",
    "calibration_candidates", "unresolved_items",
    "open_cross_day_branches", "expected_runtime_run_id",
    "expected_writeback_receipt_id",
})
LIST_FIELDS = (
    "floor_ratchet_decisions", "frontier_updates", "calibration_candidates",
    "unresolved_items", "open_cross_day_branches",
)
DICT_FIELDS = ("weekly_goal_state", "feature_outputs", "live_calibration_overlay")


class EODCloseNeedsContext(ValueError):
    """No full explicit, staged formal close was demonstrated."""


def normalize_eod_phrase(command: str) -> str:
    if not isinstance(command, str) or not command or len(command) > 128:
        raise ValueError("bounded EOD command required")
    return " ".join(command.casefold().strip().split()).rstrip(".!").strip()


def execute_eod_close_alias(
    *, command: str, relation_id: str, staged_close: Mapping[str, Any] | None,
    eod: Any, confirm_close: bool = False, confirm_formal_freeze: bool = False,
    actor: str = "operator-unverified", now: datetime | None = None,
) -> dict[str, Any]:
    phrase = normalize_eod_phrase(command)
    if phrase in AMBIGUOUS_PHRASES:
        raise EODCloseNeedsContext("ambiguous bedtime phrase requires explicit formal-close intent")
    if phrase not in FULL_CLOSE_PHRASES:
        raise ValueError("unsupported EOD close command")
    if type(confirm_close) is not bool or not confirm_close:
        raise PermissionError("explicit EOD execution acknowledgement required")
    if type(confirm_formal_freeze) is not bool or not confirm_formal_freeze:
        raise PermissionError("explicit immutable formal-freeze acknowledgement required")
    if (not isinstance(relation_id, str) or not relation_id
            or len(relation_id) > 128 or relation_id != relation_id.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in relation_id)):
        raise ValueError("valid bound relation_id required")
    clock = now if now is not None else datetime.now(LOCAL_ZONE)
    if not isinstance(clock, datetime) or clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("timezone-aware current instant required")
    date = clock.astimezone(LOCAL_ZONE).date().isoformat()
    if staged_close is None:
        raise EODCloseNeedsContext("a complete reviewed formal-close staging payload is required")
    if not isinstance(staged_close, dict) or set(staged_close) != STAGED_FIELDS:
        raise ValueError("staged_close requires exactly the native preclose fields and run pins")
    staged = dict(staged_close)
    for key in ("snapshot_id", "expected_runtime_run_id", "expected_writeback_receipt_id"):
        value = staged[key]
        if (not isinstance(value, str) or not value.strip()
                or value != value.strip() or len(value) > 256):
            raise ValueError(key + " must be an explicit bounded nonempty identifier")
    horizon_text = staged["source_horizon"]
    if not isinstance(horizon_text, str) or len(horizon_text) > 64:
        raise ValueError("source_horizon requires a bounded timezone-aware timestamp")
    try:
        horizon = datetime.fromisoformat(horizon_text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid source_horizon timestamp") from exc
    if horizon.tzinfo is None or horizon.utcoffset() is None:
        raise ValueError("source_horizon requires timezone information")
    if horizon > clock or horizon.astimezone(LOCAL_ZONE).date().isoformat() != date:
        raise ValueError("source_horizon must be within the current Chicago day")
    if (not isinstance(staged["summary"], str)
            or not staged["summary"].strip() or len(staged["summary"]) > 4000):
        raise ValueError("nonempty bounded reviewed summary required")
    for key in DICT_FIELDS:
        if not isinstance(staged[key], dict) or not staged[key]:
            raise ValueError(key + " must be an explicit nonempty object")
    if staged["dc_obs10"] is None or not isinstance(staged["dc_obs10"], dict):
        raise ValueError("dc_obs10 requires explicit structured state, including UNKNOWN if applicable")
    for key in LIST_FIELDS:
        if not isinstance(staged[key], list):
            raise ValueError(key + " requires an explicit list (empty is permitted)")
    if any(not isinstance(x, dict) for x in staged["open_cross_day_branches"]):
        raise ValueError("open_cross_day_branches entries must be objects")
    if any(not isinstance(x, str) for x in staged["unresolved_items"]):
        raise ValueError("unresolved_items entries must be strings")
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128:
        raise ValueError("bounded operator label required")

    # Read existing MSC EOD and runtime head; never synthesize one from prose.
    head, run = eod._runtime_head(relation_id)
    if (run.get("status") != "PASS"
            or run.get("local_date") != date
            or str(run.get("run_id") or "") != staged["expected_runtime_run_id"]
            or str(run.get("writeback_receipt_id") or "") != staged["expected_writeback_receipt_id"]
            or str(head.get("latest_run_id") or "") != staged["expected_runtime_run_id"]
            or str(head.get("latest_writeback_receipt_id") or "") != staged["expected_writeback_receipt_id"]
            or not run.get("boot_receipt_id")):
        raise EODCloseNeedsContext("staged close does not match verified current native runtime head")
    verification = eod.runtime.verify_consistency(
        relation_id, run_id=staged["expected_runtime_run_id"],
    )
    if not isinstance(verification, dict) or verification.get("ok") is not True:
        raise EODCloseNeedsContext("native runtime consistency has not passed")

    kwargs = {key: staged[key] for key in STAGED_FIELDS if not key.startswith("expected_")}
    item = eod.close_day(
        relation_id=relation_id, close_date=date, actor=actor, **kwargs
    )
    if not isinstance(item, dict):
        raise RuntimeError("native EOD coordinator returned no close record")
    freeze = item.get("formal_eod_freeze_verification")
    checkpoint = item.get("next_day_boot_checkpoint_verification")
    writeback = item.get("writeback_verification")
    carry = item.get("cross_day_branch_persistence")
    next_checkpoint = item.get("next_day_boot_checkpoint")
    pass_status = (
        item.get("status") == "PASS"
        and item.get("relation_id") == relation_id
        and item.get("close_date") == date
        and item.get("runtime_run_id") == staged["expected_runtime_run_id"]
        and bool(item.get("close_id"))
        and bool(item.get("final_close_receipt"))
        and isinstance(freeze, dict) and freeze.get("ok") is True
        and isinstance(checkpoint, dict) and checkpoint.get("ok") is True
        and isinstance(writeback, dict) and writeback.get("ok") is True
        and isinstance(carry, dict) and carry.get("verified") is True
        and isinstance(next_checkpoint, dict) and next_checkpoint.get("status") == "READY"
    )
    return {
        "schema": SCHEMA, "source_capability": "CAP-003",
        "audit_unit": "LT-AUDIT-MIG-003", "command": phrase,
        "ok": bool(pass_status),
        "status": "PASS" if pass_status else "NATIVE_CLOSE_UNVERIFIED",
        "relation_id": relation_id, "close_date": date,
        "close_id": item.get("close_id"), "eod_record_id": item.get("eod_record_id"),
        "runtime_run_id": item.get("runtime_run_id"),
        "final_close_receipt": item.get("final_close_receipt"),
        "formal_freeze_verified": isinstance(freeze, dict) and freeze.get("ok") is True,
        "next_day_checkpoint_verified": isinstance(checkpoint, dict) and checkpoint.get("ok") is True,
        "deduplicated": item.get("deduplicated") is True,
        "source_project_semantic_parity_verified": False,
        "independently_authenticated_operator": False,
        "owner_acceptance_verified": False,
    }
