#!/usr/bin/env python3
"""MSC Secure Connector.

The Connector is MSC's narrow, authenticated edge. It owns only device trust,
sessions, notification delivery metadata and its own audit trail. It never opens
Master/Brain/Memory databases and never receives a Docker socket.

Device authentication uses ECDSA P-256 public keys. The server stores only the
public key and its SHA-256 SPKI fingerprint. A short-lived challenge is signed
by the enrolled device; successful verification creates a native bearer session
and a one-time web bootstrap code. The bootstrap endpoint exchanges that code
for an HttpOnly browser session cookie, allowing the Windows/Android shells to
open the normal /msc UI without exposing long-lived credentials to page JS.
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

SCHEMA = "MSC-SECURE-CONNECTOR-1.0"
AUTH_SCHEMA = "MSC-DEVICE-AUTH-1.0"
COOKIE_NAME = "msc_session"
MAX_JSON_BODY = 1_000_000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_epoch() -> int:
    return int(time.time())


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64d(value: str) -> bytes:
    text = str(value or "").strip()
    text += "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text.encode("ascii"))


def _fingerprint(spki_der: bytes) -> str:
    raw = hashlib.sha256(spki_der).hexdigest().upper()
    return ":".join(raw[i:i + 2] for i in range(0, len(raw), 2))


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _safe_next(value: str | None) -> str:
    candidate = str(value or "/msc").strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return "/msc"
    if "\r" in candidate or "\n" in candidate:
        return "/msc"
    return candidate[:2048]


class ConnectorStore:
    def __init__(self, db_path: str | Path, internal_token: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.internal_token = str(internal_token or "")
        if len(self.internal_token) < 32 and os.environ.get("MSC_CONNECTOR_ALLOW_INSECURE_DEV", "").lower() not in {"1", "true", "yes"}:
            raise RuntimeError("MSC_CONNECTOR_INTERNAL_TOKEN must be at least 32 characters")
        self._lock = threading.RLock()
        self.challenge_ttl = max(15, min(300, int(os.environ.get("MSC_CONNECTOR_CHALLENGE_TTL", "60"))))
        self.session_ttl = max(300, min(604800, int(os.environ.get("MSC_CONNECTOR_SESSION_TTL", "43200"))))
        self.bootstrap_ttl = max(10, min(300, int(os.environ.get("MSC_CONNECTOR_BOOTSTRAP_TTL", "45"))))
        self.enrollment_ttl = max(60, min(86400, int(os.environ.get("MSC_CONNECTOR_ENROLLMENT_TTL", "900"))))
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=10.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=FULL")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS enrollment_tokens(
                    token_hash TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    requested_role TEXT,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    used_at INTEGER
                );
                CREATE TABLE IF NOT EXISTS devices(
                    device_id TEXT PRIMARY KEY,
                    device_name TEXT NOT NULL,
                    device_class TEXT NOT NULL,
                    algorithm TEXT NOT NULL,
                    public_key_spki_b64 TEXT NOT NULL,
                    fingerprint_sha256 TEXT NOT NULL UNIQUE,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    enrollment_label TEXT,
                    created_at INTEGER NOT NULL,
                    approved_at INTEGER,
                    revoked_at INTEGER,
                    last_seen_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_devices_status ON devices(status, created_at DESC);
                CREATE TABLE IF NOT EXISTS device_person_bindings(
                    device_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    bound_at INTEGER NOT NULL,
                    FOREIGN KEY(device_id) REFERENCES devices(device_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_device_person_bindings_person
                    ON device_person_bindings(person_id, device_id);
                CREATE TABLE IF NOT EXISTS challenges(
                    challenge_id TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    message TEXT NOT NULL,
                    issued_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    used_at INTEGER,
                    FOREIGN KEY(device_id) REFERENCES devices(device_id)
                );
                CREATE INDEX IF NOT EXISTS idx_challenges_device ON challenges(device_id, issued_at DESC);
                CREATE TABLE IF NOT EXISTS sessions(
                    session_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL UNIQUE,
                    device_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    last_seen_at INTEGER NOT NULL,
                    revoked_at INTEGER,
                    FOREIGN KEY(device_id) REFERENCES devices(device_id)
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_device ON sessions(device_id, expires_at DESC);
                CREATE TABLE IF NOT EXISTS web_bootstraps(
                    code_hash TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    used_at INTEGER,
                    FOREIGN KEY(device_id) REFERENCES devices(device_id)
                );
                CREATE TABLE IF NOT EXISTS notifications(
                    notification_id TEXT PRIMARY KEY,
                    created_at INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    target_role TEXT,
                    target_device_id TEXT,
                    entity_ref TEXT,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_notifications_created ON notifications(created_at DESC);
                CREATE TABLE IF NOT EXISTS notification_acks(
                    notification_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    acknowledged_at INTEGER NOT NULL,
                    PRIMARY KEY(notification_id, device_id),
                    FOREIGN KEY(notification_id) REFERENCES notifications(notification_id),
                    FOREIGN KEY(device_id) REFERENCES devices(device_id)
                );
                CREATE TABLE IF NOT EXISTS audit_events(
                    event_id TEXT PRIMARY KEY,
                    created_at INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    device_id TEXT,
                    remote_addr TEXT,
                    result TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
                """
            )
            # Development databases created by an earlier v1.4 pre-release may
            # already have a person_id column. Copy those values into the additive
            # side table, but never ALTER a v1.3 devices table. Leaving the legacy
            # table shape unchanged preserves rollback compatibility with v1.3.
            device_columns = {row["name"] for row in con.execute("PRAGMA table_info(devices)").fetchall()}
            if "person_id" in device_columns:
                con.execute(
                    """
                    INSERT OR IGNORE INTO device_person_bindings(device_id,person_id,bound_at)
                    SELECT device_id,person_id,?
                    FROM devices
                    WHERE person_id IS NOT NULL AND TRIM(person_id) <> ''
                    """,
                    (_now_epoch(),),
                )

    def _audit(self, event_type: str, *, device_id: str | None = None, remote_addr: str | None = None,
               result: str = "ok", detail: dict[str, Any] | None = None) -> None:
        with self._connect() as con:
            con.execute(
                "INSERT INTO audit_events VALUES(?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), _now_epoch(), event_type, device_id, remote_addr, result, _json(detail or {})),
            )

    def cleanup(self) -> None:
        now = _now_epoch()
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM challenges WHERE expires_at < ? OR used_at IS NOT NULL", (now - 300,))
            con.execute("DELETE FROM web_bootstraps WHERE expires_at < ? OR used_at IS NOT NULL", (now - 300,))
            con.execute("DELETE FROM enrollment_tokens WHERE expires_at < ? OR used_at IS NOT NULL", (now - 86400,))
            con.execute("DELETE FROM sessions WHERE expires_at < ?", (now - 86400,))

    @staticmethod
    def _device(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "device_id": row["device_id"], "device_name": row["device_name"],
            "device_class": row["device_class"], "algorithm": row["algorithm"],
            "fingerprint_sha256": row["fingerprint_sha256"], "role": row["role"],
            "status": row["status"], "enrollment_label": row["enrollment_label"],
            "created_at": row["created_at"], "approved_at": row["approved_at"],
            "revoked_at": row["revoked_at"], "last_seen_at": row["last_seen_at"],
            "person_id": row["person_id"] if "person_id" in row.keys() else None,
        }

    def verify_internal_token(self, value: str | None) -> bool:
        return bool(value) and hmac.compare_digest(self.internal_token, str(value))

    def issue_enrollment(self, *, label: str, requested_role: str | None = None) -> dict[str, Any]:
        clean_label = str(label or "New MSC device").strip()[:200] or "New MSC device"
        role = str(requested_role or "").strip()[:80] or None
        if role and role not in {"owner_admin", "owner_mobile", "viewer"}:
            raise ValueError("requested_role must be owner_admin, owner_mobile, viewer, or empty")
        raw = secrets.token_urlsafe(32)
        now = _now_epoch()
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO enrollment_tokens VALUES(?,?,?,?,?,NULL)",
                (_sha256_text(raw), clean_label, role, now, now + self.enrollment_ttl),
            )
        self._audit("ENROLLMENT_TOKEN_ISSUED", detail={"label": clean_label, "requested_role": role})
        return {"ok": True, "schema": SCHEMA, "enrollment_token": raw, "label": clean_label,
                "requested_role": role, "expires_at": now + self.enrollment_ttl}

    def request_enrollment(self, *, token: str, device_name: str, device_class: str,
                           algorithm: str, public_key_spki_b64: str, remote_addr: str | None = None) -> dict[str, Any]:
        now = _now_epoch()
        token_hash = _sha256_text(str(token or ""))
        clean_name = str(device_name or "").strip()[:200]
        clean_class = str(device_class or "").strip().lower()[:80]
        if not clean_name or clean_class not in {"desktop", "mobile", "tablet", "workstation"}:
            raise ValueError("device_name and supported device_class are required")
        algorithm = str(algorithm or "").strip().lower()
        if algorithm != "ecdsa-p256-sha256":
            raise ValueError("only ecdsa-p256-sha256 is supported")
        try:
            spki = _b64d(public_key_spki_b64)
            if len(spki) > 2048:
                raise ValueError("public key is too large")
            key = serialization.load_der_public_key(spki)
        except Exception as exc:
            raise ValueError("invalid SPKI public key") from exc
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("public key must be ECDSA P-256")
        fp = _fingerprint(spki)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            enrollment = con.execute("SELECT * FROM enrollment_tokens WHERE token_hash=?", (token_hash,)).fetchone()
            if enrollment is None or enrollment["used_at"] is not None or int(enrollment["expires_at"]) < now:
                raise ValueError("enrollment token is invalid or expired")
            existing = con.execute("SELECT * FROM devices WHERE fingerprint_sha256=?", (fp,)).fetchone()
            if existing is not None:
                raise ValueError("this public key is already enrolled")
            device_id = str(uuid.uuid4())
            requested_role = enrollment["requested_role"] or ("owner_mobile" if clean_class in {"mobile", "tablet"} else "viewer")
            con.execute(
                "INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (device_id, clean_name, clean_class, algorithm, _b64e(spki), fp, requested_role,
                 "pending", enrollment["label"], now, None, None, None),
            )
            con.execute("UPDATE enrollment_tokens SET used_at=? WHERE token_hash=?", (now, token_hash))
        self._audit("DEVICE_ENROLLMENT_REQUESTED", device_id=device_id, remote_addr=remote_addr,
                    detail={"fingerprint": fp, "device_class": clean_class, "requested_role": requested_role})
        return {"ok": True, "schema": SCHEMA, "device": self.get_device(device_id),
                "approval_required": True, "private_key_received_by_server": False}

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        with self._connect() as con:
            row = con.execute(
                """
                SELECT d.*,b.person_id AS person_id
                FROM devices d
                LEFT JOIN device_person_bindings b ON b.device_id=d.device_id
                WHERE d.device_id=?
                """,
                (str(device_id),),
            ).fetchone()
        return self._device(row)

    def approve_device(self, device_id: str, role: str) -> dict[str, Any]:
        role = str(role or "").strip()
        if role not in {"owner_admin", "owner_mobile", "viewer"}:
            raise ValueError("role must be owner_admin, owner_mobile, or viewer")
        now = _now_epoch()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM devices WHERE device_id=?", (device_id,)).fetchone()
            if row is None:
                raise ValueError("device not found")
            if row["status"] == "revoked":
                raise ValueError("revoked device cannot be approved")
            con.execute("UPDATE devices SET status='active',role=?,approved_at=? WHERE device_id=?", (role, now, device_id))
        self._audit("DEVICE_APPROVED", device_id=device_id, detail={"role": role})
        return {"ok": True, "device": self.get_device(device_id)}

    def bind_device_person(self, device_id: str, person_id: str) -> dict[str, Any]:
        person_id = str(person_id or "").strip()
        if not person_id or len(person_id) > 160:
            raise ValueError("person_id is required")
        now = _now_epoch()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT device_id,status FROM devices WHERE device_id=?", (device_id,)).fetchone()
            if row is None:
                raise ValueError("device not found")
            if row["status"] == "revoked":
                raise ValueError("revoked device cannot be bound to a person")
            con.execute(
                """
                INSERT INTO device_person_bindings(device_id,person_id,bound_at)
                VALUES(?,?,?)
                ON CONFLICT(device_id) DO UPDATE SET
                    person_id=excluded.person_id,bound_at=excluded.bound_at
                """,
                (device_id, person_id, now),
            )
        self._audit("DEVICE_PERSON_BOUND", device_id=device_id, detail={"person_id": person_id})
        return {"ok": True, "device": self.get_device(device_id)}

    def clear_device_person(self, device_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT device_id FROM devices WHERE device_id=?", (device_id,)).fetchone()
            if row is None:
                raise ValueError("device not found")
            binding = con.execute(
                "SELECT person_id FROM device_person_bindings WHERE device_id=?", (device_id,)
            ).fetchone()
            previous = binding["person_id"] if binding is not None else None
            con.execute("DELETE FROM device_person_bindings WHERE device_id=?", (device_id,))
        self._audit("DEVICE_PERSON_UNBOUND", device_id=device_id, detail={"previous_person_id": previous})
        return {"ok": True, "device": self.get_device(device_id)}

    def revoke_device(self, device_id: str) -> dict[str, Any]:
        now = _now_epoch()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT device_id FROM devices WHERE device_id=?", (device_id,)).fetchone()
            if row is None:
                raise ValueError("device not found")
            con.execute("UPDATE devices SET status='revoked',revoked_at=? WHERE device_id=?", (now, device_id))
            con.execute("UPDATE sessions SET revoked_at=? WHERE device_id=? AND revoked_at IS NULL", (now, device_id))
        self._audit("DEVICE_REVOKED", device_id=device_id)
        return {"ok": True, "device": self.get_device(device_id)}

    def create_challenge(self, device_id: str, remote_addr: str | None = None) -> dict[str, Any]:
        now = _now_epoch()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM devices WHERE device_id=?", (str(device_id),)).fetchone()
            if row is None:
                raise ValueError("device not found")
            if row["status"] != "active":
                raise PermissionError("device is not active")
            challenge_id = str(uuid.uuid4())
            nonce = _b64e(secrets.token_bytes(32))
            expires = now + self.challenge_ttl
            message = f"{AUTH_SCHEMA}\n{device_id}\n{challenge_id}\n{nonce}\n{now}\n{expires}"
            con.execute("INSERT INTO challenges VALUES(?,?,?,?,?,?,NULL)",
                        (challenge_id, device_id, nonce, message, now, expires))
        self._audit("AUTH_CHALLENGE_ISSUED", device_id=device_id, remote_addr=remote_addr,
                    detail={"challenge_id": challenge_id})
        return {"ok": True, "schema": AUTH_SCHEMA, "device_id": device_id,
                "challenge_id": challenge_id, "nonce": nonce, "message": message,
                "issued_at": now, "expires_at": expires, "algorithm": "ecdsa-p256-sha256"}

    def verify_challenge(self, challenge_id: str, signature_b64: str, remote_addr: str | None = None) -> dict[str, Any]:
        now = _now_epoch()
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT c.*,d.public_key_spki_b64,d.status,d.role,d.fingerprint_sha256,d.device_name,d.device_class "
                "FROM challenges c JOIN devices d ON d.device_id=c.device_id WHERE c.challenge_id=?",
                (str(challenge_id),),
            ).fetchone()
            if row is None:
                raise ValueError("challenge not found")
            device_id = row["device_id"]
            if row["status"] != "active":
                raise PermissionError("device is not active")
            if row["used_at"] is not None:
                raise PermissionError("challenge already used")
            if int(row["expires_at"]) < now:
                raise PermissionError("challenge expired")
            try:
                spki = _b64d(row["public_key_spki_b64"])
                public_key = serialization.load_der_public_key(spki)
                signature = _b64d(signature_b64)
                assert isinstance(public_key, ec.EllipticCurvePublicKey)
                public_key.verify(signature, row["message"].encode("utf-8"), ec.ECDSA(hashes.SHA256()))
            except (InvalidSignature, ValueError, TypeError, AssertionError) as exc:
                self._audit("AUTH_VERIFY_FAILED", device_id=device_id, remote_addr=remote_addr,
                            result="denied", detail={"challenge_id": challenge_id})
                raise PermissionError("signature verification failed") from exc
            con.execute("UPDATE challenges SET used_at=? WHERE challenge_id=?", (now, challenge_id))
            native_token = secrets.token_urlsafe(40)
            session_id = str(uuid.uuid4())
            con.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?,NULL)",
                        (session_id, _sha256_text(native_token), device_id, "native", now,
                         now + self.session_ttl, now))
            bootstrap_code = secrets.token_urlsafe(32)
            con.execute("INSERT INTO web_bootstraps VALUES(?,?,?,?,NULL)",
                        (_sha256_text(bootstrap_code), device_id, now, now + self.bootstrap_ttl))
            con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (now, device_id))
        self._audit("AUTH_VERIFY_OK", device_id=device_id, remote_addr=remote_addr,
                    detail={"challenge_id": challenge_id, "session_id": session_id})
        return {
            "ok": True, "schema": AUTH_SCHEMA,
            "device": {"device_id": device_id, "device_name": row["device_name"],
                       "device_class": row["device_class"], "role": row["role"],
                       "fingerprint_sha256": row["fingerprint_sha256"]},
            "native_session_token": native_token,
            "native_session_expires_at": now + self.session_ttl,
            "web_bootstrap_code": bootstrap_code,
            "web_bootstrap_expires_at": now + self.bootstrap_ttl,
            "private_key_received_by_server": False,
        }

    def consume_bootstrap(self, code: str, remote_addr: str | None = None) -> tuple[str, dict[str, Any]]:
        now = _now_epoch()
        code_hash = _sha256_text(str(code or ""))
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT b.*,d.status,d.role,d.device_name,d.device_class,d.fingerprint_sha256 "
                "FROM web_bootstraps b JOIN devices d ON d.device_id=b.device_id WHERE b.code_hash=?",
                (code_hash,),
            ).fetchone()
            if row is None or row["used_at"] is not None or int(row["expires_at"]) < now:
                raise PermissionError("web bootstrap is invalid or expired")
            if row["status"] != "active":
                raise PermissionError("device is not active")
            con.execute("UPDATE web_bootstraps SET used_at=? WHERE code_hash=?", (now, code_hash))
            token = secrets.token_urlsafe(40)
            session_id = str(uuid.uuid4())
            con.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?,NULL)",
                        (session_id, _sha256_text(token), row["device_id"], "web", now,
                         now + self.session_ttl, now))
            con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (now, row["device_id"]))
        self._audit("WEB_SESSION_STARTED", device_id=row["device_id"], remote_addr=remote_addr,
                    detail={"session_id": session_id})
        return token, {"device_id": row["device_id"], "device_name": row["device_name"],
                       "device_class": row["device_class"], "role": row["role"],
                       "fingerprint_sha256": row["fingerprint_sha256"],
                       "session_id": session_id, "expires_at": now + self.session_ttl}

    def authenticate_session(self, token: str | None, remote_addr: str | None = None) -> dict[str, Any] | None:
        if not token:
            return None
        token_hash = _sha256_text(token)
        now = _now_epoch()
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT s.*,d.device_name,d.device_class,d.role,d.status,d.fingerprint_sha256,b.person_id "
                "FROM sessions s JOIN devices d ON d.device_id=s.device_id "
                "LEFT JOIN device_person_bindings b ON b.device_id=d.device_id "
                "WHERE s.token_hash=?",
                (token_hash,),
            ).fetchone()
            if row is None or row["revoked_at"] is not None or int(row["expires_at"]) < now or row["status"] != "active":
                return None
            con.execute("UPDATE sessions SET last_seen_at=? WHERE session_id=?", (now, row["session_id"]))
            con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (now, row["device_id"]))
        return {"session_id": row["session_id"], "channel": row["channel"],
                "expires_at": row["expires_at"], "device_id": row["device_id"],
                "device_name": row["device_name"], "device_class": row["device_class"],
                "role": row["role"], "fingerprint_sha256": row["fingerprint_sha256"],
                "person_id": row["person_id"]}

    def logout(self, session_id: str, device_id: str, remote_addr: str | None = None) -> None:
        now = _now_epoch()
        with self._lock, self._connect() as con:
            con.execute("UPDATE sessions SET revoked_at=? WHERE session_id=?", (now, session_id))
        self._audit("SESSION_LOGOUT", device_id=device_id, remote_addr=remote_addr,
                    detail={"session_id": session_id})

    def create_notification(self, payload: dict[str, Any]) -> dict[str, Any]:
        event_type = str(payload.get("event_type") or "system.notice").strip()[:160]
        severity = str(payload.get("severity") or "info").strip().lower()[:40]
        if severity not in {"info", "attention", "warning", "critical"}:
            raise ValueError("unsupported notification severity")
        title = str(payload.get("title") or "").strip()[:240]
        body = str(payload.get("body") or "").strip()[:4000]
        if not title:
            raise ValueError("notification title is required")
        target_role = str(payload.get("target_role") or "").strip()[:80] or None
        target_device = str(payload.get("target_device_id") or "").strip()[:80] or None
        entity_ref = str(payload.get("entity_ref") or "").strip()[:300] or None
        notification_id, now = str(uuid.uuid4()), _now_epoch()
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO notifications VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (notification_id, now, event_type, severity, title, body, target_role,
                         target_device, entity_ref, _json(payload.get("payload") or {})))
        self._audit("NOTIFICATION_QUEUED", detail={"notification_id": notification_id,
                                                   "target_role": target_role, "target_device_id": target_device})
        return {"ok": True, "notification_id": notification_id, "created_at": now}

    def notifications_for(self, session: dict[str, Any], limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(500, int(limit)))
        with self._connect() as con:
            rows = con.execute(
                "SELECT n.*,a.acknowledged_at FROM notifications n "
                "LEFT JOIN notification_acks a ON a.notification_id=n.notification_id AND a.device_id=? "
                "WHERE (n.target_device_id IS NULL OR n.target_device_id=?) "
                "AND (n.target_role IS NULL OR n.target_role=?) "
                "ORDER BY n.created_at DESC LIMIT ?",
                (session["device_id"], session["device_id"], session["role"], limit),
            ).fetchall()
        return [{"notification_id": r["notification_id"], "created_at": r["created_at"],
                 "event_type": r["event_type"], "severity": r["severity"], "title": r["title"],
                 "body": r["body"], "entity_ref": r["entity_ref"],
                 "payload": json.loads(r["payload_json"] or "{}"),
                 "acknowledged_at": r["acknowledged_at"]} for r in rows]

    def acknowledge_notification(self, notification_id: str, session: dict[str, Any]) -> dict[str, Any]:
        now = _now_epoch()
        visible = {x["notification_id"] for x in self.notifications_for(session, 500)}
        if notification_id not in visible:
            raise ValueError("notification not found for this device")
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO notification_acks VALUES(?,?,?) ON CONFLICT(notification_id,device_id) DO UPDATE SET acknowledged_at=excluded.acknowledged_at",
                        (notification_id, session["device_id"], now))
        self._audit("NOTIFICATION_ACK", device_id=session["device_id"], detail={"notification_id": notification_id})
        return {"ok": True, "notification_id": notification_id, "acknowledged_at": now}

    def admin_state(self, *, audit_limit: int = 100) -> dict[str, Any]:
        now = _now_epoch()
        with self._connect() as con:
            devices = [self._device(r) for r in con.execute(
                """
                SELECT d.*,b.person_id AS person_id
                FROM devices d
                LEFT JOIN device_person_bindings b ON b.device_id=d.device_id
                ORDER BY d.created_at DESC
                """
            ).fetchall()]
            sessions = [dict(r) for r in con.execute(
                "SELECT session_id,device_id,channel,created_at,expires_at,last_seen_at,revoked_at FROM sessions ORDER BY created_at DESC LIMIT 200"
            ).fetchall()]
            audit_rows = con.execute("SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?", (max(1, min(500, audit_limit)),)).fetchall()
            notification_count = int(con.execute("SELECT COUNT(*) n FROM notifications").fetchone()["n"])
            pending_tokens = int(con.execute("SELECT COUNT(*) n FROM enrollment_tokens WHERE used_at IS NULL AND expires_at>=?", (now,)).fetchone()["n"])
        audit = [{**dict(r), "detail": json.loads(r["detail_json"] or "{}")} for r in audit_rows]
        for row in audit:
            row.pop("detail_json", None)
        return {"ok": True, "schema": SCHEMA,
                "summary": {"devices": len(devices), "active_devices": sum(1 for x in devices if x and x["status"] == "active"),
                            "pending_devices": sum(1 for x in devices if x and x["status"] == "pending"),
                            "active_sessions": sum(1 for x in sessions if x["revoked_at"] is None and int(x["expires_at"]) >= now),
                            "enrollment_tokens": pending_tokens, "notifications": notification_count},
                "devices": devices, "sessions": sessions, "audit": audit,
                "security": {"private_keys_stored": False, "fingerprint": "sha256-spki",
                             "challenge_algorithm": "ecdsa-p256-sha256", "session_tokens_stored_raw": False}}


class ConnectorServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler], store: ConnectorStore):
        super().__init__(address, handler)
        self.store = store
        self.master_url = os.environ.get("MSC_CONNECTOR_MASTER_URL", "http://master-system:8000").rstrip("/")
        self.max_proxy_body = max(1_000_000, int(os.environ.get("MSC_CONNECTOR_MAX_PROXY_BODY", "67108864")))
        self.max_upload_body = max(
            self.max_proxy_body,
            int(os.environ.get("MSC_CONNECTOR_MAX_UPLOAD_BODY", str(8 * 1024 * 1024 * 1024))),
        )
        self.proxy_timeout = max(
            30.0,
            float(os.environ.get("MSC_CONNECTOR_PROXY_TIMEOUT_SECONDS", "900")),
        )
        self.force_secure_cookie = os.environ.get("MSC_CONNECTOR_FORCE_SECURE_COOKIE", "").lower() in {"1", "true", "yes"}
        self.edge_token = os.environ.get("MSC_CONNECTOR_EDGE_TOKEN", "")
        self.allow_remote_enrollment = os.environ.get("MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT", "false").lower() in {"1", "true", "yes", "on"}
        self.remote_auth_window = max(10, min(600, int(os.environ.get("MSC_CONNECTOR_REMOTE_AUTH_WINDOW", "60"))))
        self.remote_auth_limit = max(10, min(1000, int(os.environ.get("MSC_CONNECTOR_REMOTE_AUTH_LIMIT", "60"))))
        self._remote_auth_lock = threading.RLock()
        self._remote_auth_attempts: dict[str, list[int]] = {}
        mobile = os.environ.get(
            "MSC_CONNECTOR_MOBILE_POST_PREFIXES",
            "/api/master/decisions,/api/brain/feedback,/api/curiosity/resolve,/api/connector/notifications/,/api/identity/,/api/ingest/scan,/api/ingest/decryption/",
        )
        self.mobile_post_prefixes = tuple(x.strip() for x in mobile.split(",") if x.strip())

    def allow_remote_auth_attempt(self, remote_addr: str) -> tuple[bool, int]:
        now = _now_epoch()
        cutoff = now - self.remote_auth_window
        key = str(remote_addr or "unknown")
        with self._remote_auth_lock:
            attempts = [stamp for stamp in self._remote_auth_attempts.get(key, []) if stamp > cutoff]
            if len(attempts) >= self.remote_auth_limit:
                retry_after = max(1, self.remote_auth_window - (now - attempts[0]))
                self._remote_auth_attempts[key] = attempts
                return False, retry_after
            attempts.append(now)
            self._remote_auth_attempts[key] = attempts
            if len(self._remote_auth_attempts) > 2048:
                stale = [
                    addr for addr, stamps in self._remote_auth_attempts.items()
                    if not stamps or stamps[-1] <= cutoff
                ]
                for addr in stale[:1024]:
                    self._remote_auth_attempts.pop(addr, None)
        return True, 0


class H(BaseHTTPRequestHandler):
    server: ConnectorServer
    server_version = "MSCSecureConnector/1.0"

    def log_request(self, code="-", size="-") -> None:
        # Session bootstrap codes are bearer-like secrets in the query string.
        # Avoid recording them (or any other query) in request access logs.
        path = self.path.split("?", 1)[0]
        self.log_message("%r %r %s %s", self.command, path, str(code), str(size))

    def log_message(self, fmt: str, *args: Any) -> None:
        print("[connector]", fmt % args)

    @property
    def edge_claimed(self) -> bool:
        return self.headers.get("X-MSC-Remote-Edge", "").strip().lower() in {"public-https", "private-overlay"}

    @property
    def is_remote_edge(self) -> bool:
        if not self.edge_claimed or not self.server.edge_token:
            return False
        supplied = self.headers.get("X-MSC-Edge-Token", "")
        return bool(supplied) and hmac.compare_digest(self.server.edge_token, supplied)

    def edge_claim_ok(self) -> bool:
        if not self.edge_claimed or self.is_remote_edge:
            return True
        self.server.store._audit(
            "REMOTE_EDGE_AUTH_DENIED",
            remote_addr=str(self.client_address[0]),
            result="denied",
            detail={"reason": "edge marker without valid edge token"},
        )
        self.send_json(403, {"ok": False, "error": "untrusted_remote_edge"})
        return False

    @property
    def remote_addr(self) -> str:
        if self.is_remote_edge:
            forwarded = self.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip()
            if forwarded:
                return forwarded
        return str(self.client_address[0])

    def remote_auth_rate_ok(self) -> bool:
        if not self.is_remote_edge:
            return True
        allowed, retry_after = self.server.allow_remote_auth_attempt(self.remote_addr)
        if allowed:
            return True
        self.server.store._audit(
            "REMOTE_AUTH_RATE_LIMITED",
            remote_addr=self.remote_addr,
            result="denied",
            detail={"window_seconds": self.server.remote_auth_window, "limit": self.server.remote_auth_limit},
        )
        self.send_json(
            429,
            {"ok": False, "error": "remote_auth_rate_limited", "retry_after_seconds": retry_after},
            {"Retry-After": str(retry_after)},
        )
        return False

    def send_json(self, status: int, payload: Any, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, indent=2, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def read_body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length < 0 or length > limit:
            raise OverflowError("payload too large")
        return self.rfile.read(length) if length else b""

    def read_json(self) -> dict[str, Any]:
        raw = self.read_body(MAX_JSON_BODY)
        if not raw:
            return {}
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("JSON object required")
        return payload

    def bearer_or_cookie(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        cookie = self.headers.get("Cookie", "")
        for item in cookie.split(";"):
            key, _, value = item.strip().partition("=")
            if key == COOKIE_NAME and value:
                return value
        return None

    def session(self) -> dict[str, Any] | None:
        return self.server.store.authenticate_session(self.bearer_or_cookie(), self.remote_addr)

    def require_session(self) -> dict[str, Any] | None:
        session = self.session()
        if session is None:
            self.send_json(401, {"ok": False, "error": "device_authentication_required",
                                 "connector": "/api/connector/meta"})
            return None
        return session

    def require_internal(self) -> bool:
        if self.is_remote_edge:
            self.send_json(403, {"ok":False,"error":"remote_internal_denied"})
            return False
        if self.server.store.verify_internal_token(self.headers.get("X-MSC-Internal-Token")):
            return True
        self.server.store._audit("INTERNAL_AUTH_DENIED", remote_addr=self.remote_addr, result="denied")
        self.send_json(403, {"ok": False, "error": "internal_connector_auth_required"})
        return False

    def unsafe_origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        try:
            origin_host = urllib.parse.urlparse(origin).netloc.lower()
        except Exception:
            return False
        return hmac.compare_digest(origin_host, self.headers.get("Host", "").lower())

    def role_allows_proxy(self, session: dict[str, Any], method: str, path: str) -> bool:
        role = session.get("role")
        if role == "owner_admin":
            return True
        if method in {"GET", "HEAD"}:
            return True
        if role == "owner_mobile" and method == "POST":
            return any(path.startswith(prefix) for prefix in self.server.mobile_post_prefixes)
        return False

    def proxy_stream_upload(self, session: dict[str, Any], parsed: Any) -> None:
        """Stream ingest uploads through the authenticated Connector.

        Ordinary Connector mutations retain their small buffered-body limit.
        Only /api/ingest/upload gets the separate large-upload allowance, and
        those bytes are forwarded in chunks instead of being held in RAM.
        """
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            return self.send_json(400, {"ok": False, "error": "invalid_content_length"})
        if length <= 0:
            return self.send_json(400, {"ok": False, "error": "empty_upload"})
        if length > self.server.max_upload_body:
            return self.send_json(
                413,
                {
                    "ok": False,
                    "error": "payload_too_large",
                    "max_bytes": self.server.max_upload_body,
                },
            )

        upstream_url = self.server.master_url + parsed.path
        if parsed.query:
            upstream_url += "?" + parsed.query
        target = urllib.parse.urlsplit(upstream_url)
        if target.scheme not in {"http", "https"} or not target.hostname:
            return self.send_json(502, {"ok": False, "error": "msc_upstream_invalid"})

        request_target = target.path or "/"
        if target.query:
            request_target += "?" + target.query

        headers = {
            "User-Agent": self.headers.get("User-Agent", "MSC-Connector/1.0"),
            "Accept": self.headers.get("Accept", "*/*"),
            "Content-Type": self.headers.get("Content-Type", "application/octet-stream"),
            "Content-Length": str(length),
            "X-MSC-Device-ID": session["device_id"],
            "X-MSC-Device-Role": session["role"],
            "X-MSC-Device-Class": session["device_class"],
            "X-Forwarded-For": self.remote_addr,
        }
        if session.get("person_id"):
            headers["X-MSC-Person-ID"] = session["person_id"]

        connection_cls = (
            http.client.HTTPSConnection if target.scheme == "https"
            else http.client.HTTPConnection
        )
        connection = connection_cls(
            target.hostname,
            target.port,
            timeout=self.server.proxy_timeout,
        )
        try:
            connection.putrequest(self.command, request_target)
            for key, value in headers.items():
                connection.putheader(key, value)
            connection.endheaders()

            remaining = length
            while remaining:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ConnectionError(
                        f"client upload ended early with {remaining} byte(s) remaining"
                    )
                connection.send(chunk)
                remaining -= len(chunk)

            response = connection.getresponse()
            raw = response.read()
            status = int(response.status)
            response_headers = response.getheaders()
        except (OSError, TimeoutError, http.client.HTTPException, ConnectionError) as exc:
            self.server.store._audit(
                "PROXY_UPSTREAM_ERROR",
                device_id=session["device_id"],
                remote_addr=self.remote_addr,
                result="error",
                detail={
                    "method": self.command,
                    "path": parsed.path,
                    "error": str(exc),
                    "streaming_upload": True,
                },
            )
            return self.send_json(502, {"ok": False, "error": "msc_upstream_unavailable"})
        finally:
            connection.close()

        self.send_response(status)
        blocked = {
            "connection", "transfer-encoding", "keep-alive",
            "proxy-authenticate", "proxy-authorization", "upgrade",
            "content-length",
        }
        for key, value in response_headers:
            if key.lower() in blocked:
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-MSC-Authenticated-Device", session["device_id"])
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def proxy(self, session: dict[str, Any]) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if not self.role_allows_proxy(session, self.command, path):
            self.server.store._audit("PROXY_DENIED", device_id=session["device_id"], remote_addr=self.remote_addr,
                                     result="denied", detail={"method": self.command, "path": path, "role": session["role"]})
            return self.send_json(403, {"ok": False, "error": "device_role_forbids_action", "role": session["role"]})
        if self.command not in {"GET", "HEAD"} and not self.unsafe_origin_ok():
            return self.send_json(403, {"ok": False, "error": "origin_check_failed"})
        if self.command == "POST" and path == "/api/ingest/upload":
            return self.proxy_stream_upload(session, parsed)
        try:
            body = self.read_body(self.server.max_proxy_body) if self.command not in {"GET", "HEAD"} else None
        except OverflowError:
            return self.send_json(413, {"ok": False, "error": "payload_too_large"})
        upstream_url = self.server.master_url + path + (("?" + parsed.query) if parsed.query else "")
        headers = {
            "User-Agent": self.headers.get("User-Agent", "MSC-Connector/1.0"),
            "Accept": self.headers.get("Accept", "*/*"),
            "X-MSC-Device-ID": session["device_id"],
            "X-MSC-Device-Role": session["role"],
            "X-MSC-Device-Class": session["device_class"],
            "X-Forwarded-For": self.remote_addr,
        }
        if session.get("person_id"):
            headers["X-MSC-Person-ID"] = session["person_id"]
        content_type = self.headers.get("Content-Type")
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(upstream_url, data=body, headers=headers, method=self.command)
        try:
            with urllib.request.urlopen(request, timeout=self.server.proxy_timeout) as response:
                raw = response.read()
                status = int(response.status)
                response_headers = response.headers
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            status = int(exc.code)
            response_headers = exc.headers
        except Exception as exc:
            self.server.store._audit("PROXY_UPSTREAM_ERROR", device_id=session["device_id"], remote_addr=self.remote_addr,
                                     result="error", detail={"method": self.command, "path": path, "error": str(exc)})
            return self.send_json(502, {"ok": False, "error": "msc_upstream_unavailable"})
        self.send_response(status)
        blocked = {"connection", "transfer-encoding", "keep-alive", "proxy-authenticate", "proxy-authorization", "upgrade", "content-length"}
        for key, value in response_headers.items():
            if key.lower() in blocked:
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-MSC-Authenticated-Device", session["device_id"])
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def handle_internal_get(self, path: str) -> bool:
        if not path.startswith("/internal/"):
            return False
        if not self.require_internal():
            return True
        if path in {"/internal/status", "/internal/devices", "/internal/audit"}:
            state = self.server.store.admin_state()
            if path == "/internal/devices":
                return bool(self.send_json(200, {"ok": True, "summary": state["summary"], "devices": state["devices"], "sessions": state["sessions"]}) or True)
            if path == "/internal/audit":
                return bool(self.send_json(200, {"ok": True, "audit": state["audit"]}) or True)
            return bool(self.send_json(200, state) or True)
        self.send_json(404, {"ok": False, "error": "internal_route_not_found"})
        return True

    def handle_internal_post(self, path: str) -> bool:
        if not path.startswith("/internal/"):
            return False
        if not self.require_internal():
            return True
        try:
            body = self.read_json()
            if path == "/internal/enrollments":
                self.send_json(201, self.server.store.issue_enrollment(label=body.get("label"), requested_role=body.get("requested_role")))
                return True
            if path == "/internal/notifications":
                self.send_json(201, self.server.store.create_notification(body))
                return True
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[:2] == ["internal", "devices"]:
                device_id, action = parts[2], parts[3]
                if action == "approve":
                    self.send_json(200, self.server.store.approve_device(device_id, body.get("role")))
                    return True
                if action == "revoke":
                    self.send_json(200, self.server.store.revoke_device(device_id))
                    return True
                if action == "bind-person":
                    self.send_json(200, self.server.store.bind_device_person(device_id, body.get("person_id")))
                    return True
                if action == "clear-person":
                    self.send_json(200, self.server.store.clear_device_person(device_id))
                    return True
            self.send_json(404, {"ok": False, "error": "internal_route_not_found"})
        except ValueError as exc:
            self.send_json(400, {"ok": False, "error": "invalid_internal_request", "detail": str(exc)})
        return True

    def do_GET(self) -> None:
        self.server.store.cleanup()
        if not self.edge_claim_ok():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path in {"/health", "/api/health"}:
            return self.send_json(200, {"ok": True, "service": "msc-secure-connector", "schema": SCHEMA})
        if path == "/api/connector/meta":
            return self.send_json(200, {"ok": True, "schema": SCHEMA, "auth_schema": AUTH_SCHEMA,
                                        "device_authentication": "required", "algorithm": "ecdsa-p256-sha256",
                                        "fingerprint": "sha256-spki", "private_keys_received": False,
                                        "stable_entrypoint": "/msc", "server_time": _now_epoch(),
                                        "remote_edge": self.is_remote_edge,
                                        "remote_transport": self.headers.get("X-MSC-Remote-Edge") if self.is_remote_edge else None,
                                        "remote_enrollment_allowed": (not self.is_remote_edge) or self.server.allow_remote_enrollment})
        if path == "/api/connector/session/bootstrap":
            qs = urllib.parse.parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            target = _safe_next((qs.get("next") or ["/msc"])[0])
            try:
                token, session = self.server.store.consume_bootstrap(code, self.remote_addr)
            except PermissionError as exc:
                return self.send_json(401, {"ok": False, "error": "invalid_web_bootstrap", "detail": str(exc)})
            secure = self.server.force_secure_cookie or self.headers.get("X-Forwarded-Proto", "").lower() == "https"
            cookie = f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={self.server.store.session_ttl}"
            if secure:
                cookie += "; Secure"
            self.send_response(302)
            self.send_header("Location", target)
            self.send_header("Set-Cookie", cookie)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if path == "/api/connector/me":
            session = self.require_session()
            if session is not None:
                return self.send_json(200, {"ok": True, "schema": SCHEMA, "session": session})
            return
        if path == "/api/connector/notifications":
            session = self.require_session()
            if session is None:
                return
            qs = urllib.parse.parse_qs(parsed.query)
            limit = int((qs.get("limit") or ["100"])[0])
            items = self.server.store.notifications_for(session, limit)
            return self.send_json(200, {"ok": True, "items": items, "count": len(items)})
        if self.handle_internal_get(path):
            return
        session = self.require_session()
        if session is not None:
            return self.proxy(session)

    def do_HEAD(self) -> None:
        return self.do_GET()

    def do_POST(self) -> None:
        self.server.store.cleanup()
        if not self.edge_claim_ok():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/api/connector/enroll/request":
            if not self.remote_auth_rate_ok():
                return
            if self.is_remote_edge and not self.server.allow_remote_enrollment:
                self.server.store._audit(
                    "REMOTE_ENROLLMENT_DENIED", remote_addr=self.remote_addr, result="denied",
                    detail={"path": path},
                )
                return self.send_json(403, {
                    "ok": False,
                    "error": "remote_enrollment_disabled",
                    "detail": "Enroll new devices from the trusted LAN, then use the enrolled key remotely.",
                })
            try:
                body = self.read_json()
                result = self.server.store.request_enrollment(
                    token=body.get("enrollment_token"), device_name=body.get("device_name"),
                    device_class=body.get("device_class"), algorithm=body.get("algorithm"),
                    public_key_spki_b64=body.get("public_key_spki_b64"), remote_addr=self.remote_addr,
                )
                return self.send_json(202, result)
            except (ValueError, OverflowError, json.JSONDecodeError) as exc:
                return self.send_json(400, {"ok": False, "error": "invalid_enrollment_request", "detail": str(exc)})
        if path == "/api/connector/auth/challenge":
            if not self.remote_auth_rate_ok():
                return
            try:
                body = self.read_json()
                return self.send_json(200, self.server.store.create_challenge(body.get("device_id"), self.remote_addr))
            except PermissionError as exc:
                return self.send_json(403, {"ok": False, "error": "device_not_active", "detail": str(exc)})
            except (ValueError, OverflowError, json.JSONDecodeError) as exc:
                return self.send_json(400, {"ok": False, "error": "invalid_challenge_request", "detail": str(exc)})
        if path == "/api/connector/auth/verify":
            if not self.remote_auth_rate_ok():
                return
            try:
                body = self.read_json()
                return self.send_json(200, self.server.store.verify_challenge(body.get("challenge_id"), body.get("signature_b64"), self.remote_addr))
            except PermissionError as exc:
                return self.send_json(403, {"ok": False, "error": "signature_verification_failed", "detail": str(exc)})
            except (ValueError, OverflowError, json.JSONDecodeError) as exc:
                return self.send_json(400, {"ok": False, "error": "invalid_verify_request", "detail": str(exc)})
        if path == "/api/connector/session/logout":
            session = self.require_session()
            if session is None:
                return
            self.server.store.logout(session["session_id"], session["device_id"], self.remote_addr)
            self.send_json(200, {"ok": True}, {"Set-Cookie": f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
            return
        if path.startswith("/api/connector/notifications/") and path.endswith("/ack"):
            session = self.require_session()
            if session is None:
                return
            notification_id = path.split("/")[-2]
            try:
                return self.send_json(200, self.server.store.acknowledge_notification(notification_id, session))
            except ValueError as exc:
                return self.send_json(404, {"ok": False, "error": "notification_not_found", "detail": str(exc)})
        if self.handle_internal_post(path):
            return
        session = self.require_session()
        if session is not None:
            return self.proxy(session)

    def do_PUT(self) -> None:
        if not self.edge_claim_ok():
            return
        session = self.require_session()
        if session is not None:
            return self.proxy(session)

    def do_PATCH(self) -> None:
        if not self.edge_claim_ok():
            return
        session = self.require_session()
        if session is not None:
            return self.proxy(session)

    def do_DELETE(self) -> None:
        if not self.edge_claim_ok():
            return
        session = self.require_session()
        if session is not None:
            return self.proxy(session)


if __name__ == "__main__":
    host = os.environ.get("MSC_CONNECTOR_HOST", "0.0.0.0")
    port = int(os.environ.get("MSC_CONNECTOR_PORT", "8443"))
    db_path = os.environ.get("MSC_CONNECTOR_DB", "/data/connector.sqlite3")
    token = os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")
    store = ConnectorStore(db_path, token)
    print(f"MSC Secure Connector: http://{host}:{port}")
    print("Device trust: ECDSA P-256 + SHA-256 SPKI fingerprints")
    ThreadingHTTPServer.allow_reuse_address = True
    ConnectorServer((host, port), H, store).serve_forever()
