from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Callable


SCHEMA = "MSC-NOTIFICATION-FABRIC-1.0"
SEVERITIES = {"info", "attention", "warning", "critical"}
Sender = Callable[[dict[str, Any]], tuple[int, dict[str, Any]]]


class NotificationRouter:
    """Normalize and deduplicate durable MSC events before Connector delivery.

    The Connector remains the delivery/trust boundary. This router owns only a
    small dedupe state so repeated polls or retried service responses do not
    generate duplicate user notifications.
    """

    def __init__(self, state_path: str | Path, sender: Sender):
        self.state_path = Path(state_path)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.sender = sender
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw.setdefault("schema", SCHEMA)
                raw.setdefault("dedupe", {})
                return raw
        except (OSError, json.JSONDecodeError, UnicodeError):
            pass
        return {"schema": SCHEMA, "dedupe": {}}

    def _save(self, state: dict[str, Any]) -> None:
        tmp = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.state_path)

    def remember(self, key: str, value: str) -> None:
        key = str(key or "").strip()
        if not key:
            return
        with self._lock:
            state = self._load()
            state["dedupe"][key] = str(value or "")
            self._save(state)

    def emit(
        self,
        *,
        event_type: str,
        severity: str,
        title: str,
        body: str = "",
        target_role: str | None = None,
        target_device_id: str | None = None,
        entity_ref: str | None = None,
        payload: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
        dedupe_value: str | None = None,
    ) -> dict[str, Any]:
        severity = str(severity or "info").strip().lower()
        if severity not in SEVERITIES:
            raise ValueError("unsupported notification severity")
        event_type = str(event_type or "system.notice").strip()[:160] or "system.notice"
        title = str(title or "").strip()[:240]
        if not title:
            raise ValueError("notification title is required")
        body = str(body or "").strip()[:4000]
        key = str(dedupe_key or "").strip() or None
        value = str(dedupe_value or "") if key else None

        with self._lock:
            state = self._load()
            if key and state["dedupe"].get(key) == value:
                return {"ok": True, "suppressed": True, "reason": "duplicate", "dedupe_key": key}

            message = {
                "event_type": event_type,
                "severity": severity,
                "title": title,
                "body": body,
                "target_role": str(target_role).strip() if target_role else None,
                "target_device_id": str(target_device_id).strip() if target_device_id else None,
                "entity_ref": str(entity_ref).strip() if entity_ref else None,
                "payload": payload if isinstance(payload, dict) else {},
            }
            status, result = self.sender(message)
            delivered = 200 <= int(status) < 300 and bool(result.get("ok", True))
            if delivered and key:
                state["dedupe"][key] = value
                self._save(state)
            return {
                "ok": delivered,
                "suppressed": False,
                "status": int(status),
                "connector": result,
                "event": message,
            }

    def state(self) -> dict[str, Any]:
        with self._lock:
            return self._load()
