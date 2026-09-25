#!/usr/bin/env python3
"""Canonical Secure Connector runtime service.

The protocol/server implementation lives in msc_secure_connector. This adapter
keeps persistence writes explicit by column name, keeps cryptographic
verification outside write transactions, and applies the deployable role to an
explicit capability set before any request is proxied into MSC.
"""
from __future__ import annotations

import os
import uuid
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from services.connector import msc_secure_connector as core


ROLE_CAPABILITIES: dict[str, tuple[str, ...]] = {
    "owner_admin": (
        "msc.read",
        "msc.write",
        "connector.admin",
        "notifications.read",
        "notifications.ack",
    ),
    "owner_mobile": (
        "msc.read",
        "msc.mobile_actions",
        "notifications.read",
        "notifications.ack",
    ),
    "viewer": (
        "msc.read",
        "notifications.read",
        "notifications.ack",
    ),
}


def capabilities_for_role(role: str | None) -> list[str]:
    """Return the complete, deterministic capability set for a device role."""
    return list(ROLE_CAPABILITIES.get(str(role or "").strip(), ()))


class ConnectorStore(core.ConnectorStore):
    def request_enrollment(self, *, token: str, device_name: str, device_class: str,
                           algorithm: str, public_key_spki_b64: str,
                           remote_addr: str | None = None) -> dict[str, Any]:
        now = core._now_epoch()
        token_hash = core._sha256_text(str(token or ""))
        clean_name = str(device_name or "").strip()[:200]
        clean_class = str(device_class or "").strip().lower()[:80]
        if not clean_name or clean_class not in {"desktop", "mobile", "tablet", "workstation"}:
            raise ValueError("device_name and supported device_class are required")
        algorithm = str(algorithm or "").strip().lower()
        if algorithm != "ecdsa-p256-sha256":
            raise ValueError("only ecdsa-p256-sha256 is supported")
        try:
            spki = core._b64d(public_key_spki_b64)
            if len(spki) > 2048:
                raise ValueError("public key is too large")
            key = serialization.load_der_public_key(spki)
        except Exception as exc:
            raise ValueError("invalid SPKI public key") from exc
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("public key must be ECDSA P-256")

        fp = core._fingerprint(spki)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            enrollment = con.execute(
                "SELECT * FROM enrollment_tokens WHERE token_hash=?", (token_hash,)
            ).fetchone()
            if enrollment is None or enrollment["used_at"] is not None or int(enrollment["expires_at"]) < now:
                raise ValueError("enrollment token is invalid or expired")
            existing = con.execute(
                "SELECT device_id FROM devices WHERE fingerprint_sha256=?", (fp,)
            ).fetchone()
            if existing is not None:
                raise ValueError("this public key is already enrolled")

            device_id = str(uuid.uuid4())
            requested_role = enrollment["requested_role"] or (
                "owner_mobile" if clean_class in {"mobile", "tablet"} else "viewer"
            )
            con.execute(
                """
                INSERT INTO devices(
                    device_id, device_name, device_class, algorithm,
                    public_key_spki_b64, fingerprint_sha256, role, status,
                    enrollment_label, created_at, approved_at, revoked_at,
                    last_seen_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    device_id, clean_name, clean_class, algorithm, core._b64e(spki), fp,
                    requested_role, "pending", enrollment["label"], now, None, None, None,
                ),
            )
            con.execute(
                "UPDATE enrollment_tokens SET used_at=? WHERE token_hash=?", (now, token_hash)
            )

        self._audit(
            "DEVICE_ENROLLMENT_REQUESTED", device_id=device_id, remote_addr=remote_addr,
            detail={"fingerprint": fp, "device_class": clean_class, "requested_role": requested_role},
        )
        # Enrollment must not depend on notification delivery. Existing owner-admin
        # devices receive an attention event; first-device bootstrap still works
        # even when there is no owner-admin to receive it yet.
        try:
            self.create_notification({
                "event_type": "security.device_enrollment_requested",
                "severity": "attention",
                "title": "New MSC device awaiting approval",
                "body": f"{clean_name} ({clean_class}) requested {requested_role} trust. Verify fingerprint {fp} before approval.",
                "target_role": "owner_admin",
                "entity_ref": f"device:{device_id}",
                "payload": {"device_id": device_id, "device_name": clean_name, "device_class": clean_class,
                            "requested_role": requested_role, "fingerprint_sha256": fp},
            })
        except Exception as exc:
            self._audit("ENROLLMENT_NOTIFICATION_FAILED", device_id=device_id, remote_addr=remote_addr,
                        result="error", detail={"error": str(exc)})
        return {
            "ok": True, "schema": core.SCHEMA, "device": self.get_device(device_id),
            "approval_required": True, "private_key_received_by_server": False,
        }

    def verify_challenge(self, challenge_id: str, signature_b64: str,
                         remote_addr: str | None = None) -> dict[str, Any]:
        """Verify cryptography before taking the write lock, then consume atomically.

        A failed signature must leave the challenge reusable until it expires. The
        original implementation audited the denied signature while an IMMEDIATE
        SQLite transaction was still open, which could self-deadlock on the audit
        connection. This implementation has a read/verify phase followed by a
        short atomic consume phase that revalidates state against races.
        """
        now = core._now_epoch()
        challenge_id = str(challenge_id or "")

        with self._connect() as con:
            row = con.execute(
                "SELECT c.*,d.public_key_spki_b64,d.status,d.role,d.fingerprint_sha256,d.device_name,d.device_class,b.person_id "
                "FROM challenges c JOIN devices d ON d.device_id=c.device_id "
                "LEFT JOIN device_person_bindings b ON b.device_id=d.device_id "
                "WHERE c.challenge_id=?",
                (challenge_id,),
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
            spki = core._b64d(row["public_key_spki_b64"])
            public_key = serialization.load_der_public_key(spki)
            signature = core._b64d(signature_b64)
            if not isinstance(public_key, ec.EllipticCurvePublicKey):
                raise TypeError("unexpected public key type")
            public_key.verify(
                signature,
                row["message"].encode("utf-8"),
                ec.ECDSA(hashes.SHA256()),
            )
        except (core.InvalidSignature, ValueError, TypeError) as exc:
            self._audit(
                "AUTH_VERIFY_FAILED", device_id=device_id, remote_addr=remote_addr,
                result="denied", detail={"challenge_id": challenge_id},
            )
            raise PermissionError("signature verification failed") from exc

        now = core._now_epoch()
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT c.*,d.status,d.role,d.fingerprint_sha256,d.device_name,d.device_class,b.person_id "
                "FROM challenges c JOIN devices d ON d.device_id=c.device_id "
                "LEFT JOIN device_person_bindings b ON b.device_id=d.device_id "
                "WHERE c.challenge_id=?",
                (challenge_id,),
            ).fetchone()
            if current is None:
                raise ValueError("challenge not found")
            if current["status"] != "active":
                raise PermissionError("device is not active")
            if current["used_at"] is not None:
                raise PermissionError("challenge already used")
            if int(current["expires_at"]) < now:
                raise PermissionError("challenge expired")

            con.execute("UPDATE challenges SET used_at=? WHERE challenge_id=?", (now, challenge_id))
            native_token = core.secrets.token_urlsafe(40)
            session_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO sessions VALUES(?,?,?,?,?,?,?,NULL)",
                (
                    session_id, core._sha256_text(native_token), device_id, "native", now,
                    now + self.session_ttl, now,
                ),
            )
            bootstrap_code = core.secrets.token_urlsafe(32)
            con.execute(
                "INSERT INTO web_bootstraps VALUES(?,?,?,?,NULL)",
                (core._sha256_text(bootstrap_code), device_id, now, now + self.bootstrap_ttl),
            )
            con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (now, device_id))

        self._audit(
            "AUTH_VERIFY_OK", device_id=device_id, remote_addr=remote_addr,
            detail={"challenge_id": challenge_id, "session_id": session_id},
        )
        return {
            "ok": True,
            "schema": core.AUTH_SCHEMA,
            "device": {
                "device_id": device_id,
                "device_name": current["device_name"],
                "device_class": current["device_class"],
                "role": current["role"],
                "capabilities": capabilities_for_role(current["role"]),
                "fingerprint_sha256": current["fingerprint_sha256"],
                "person_id": current["person_id"],
            },
            "native_session_token": native_token,
            "native_session_expires_at": now + self.session_ttl,
            "web_bootstrap_code": bootstrap_code,
            "web_bootstrap_expires_at": now + self.bootstrap_ttl,
            "private_key_received_by_server": False,
        }

    def authenticate_session(self, token: str | None,
                             remote_addr: str | None = None) -> dict[str, Any] | None:
        session = super().authenticate_session(token, remote_addr)
        if session is not None:
            session["capabilities"] = capabilities_for_role(session.get("role"))
        return session

    def admin_state(self, *, audit_limit: int = 100) -> dict[str, Any]:
        state = super().admin_state(audit_limit=audit_limit)
        for device in state.get("devices") or []:
            if device:
                device["capabilities"] = capabilities_for_role(device.get("role"))
        state["capability_policy"] = {role: list(values) for role, values in ROLE_CAPABILITIES.items()}
        state.setdefault("security", {})["authorization"] = "role-capability-map"
        return state


class H(core.H):
    """Connector handler with fail-closed capability enforcement."""

    @staticmethod
    def _caps(session: dict[str, Any]) -> set[str]:
        return set(session.get("capabilities") or capabilities_for_role(session.get("role")))

    def role_allows_proxy(self, session: dict[str, Any], method: str, path: str) -> bool:
        caps = self._caps(session)
        method = str(method or "GET").upper()
        path = str(path or "/")

        # Connector administration is owner-admin only even though Master repeats
        # the same check. The edge denies it before a request reaches the core.
        if path == "/master/connector" or path.startswith("/api/connector-admin/"):
            return "connector.admin" in caps

        if method in {"GET", "HEAD"}:
            return "msc.read" in caps

        if "msc.write" in caps:
            return True

        if method == "POST" and "msc.mobile_actions" in caps:
            return any(path.startswith(prefix) for prefix in self.server.mobile_post_prefixes)

        return False


def main() -> None:
    host = os.environ.get("MSC_CONNECTOR_HOST", "0.0.0.0")
    port = int(os.environ.get("MSC_CONNECTOR_PORT", "8443"))
    db_path = os.environ.get("MSC_CONNECTOR_DB", "/data/connector.sqlite3")
    token = os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")
    store = ConnectorStore(db_path, token)
    print(f"MSC Secure Connector: http://{host}:{port}")
    print("Device trust: ECDSA P-256 + SHA-256 SPKI fingerprints")
    print("Authorization: explicit role capability map")
    core.ThreadingHTTPServer.allow_reuse_address = True
    core.ConnectorServer((host, port), H, store).serve_forever()


if __name__ == "__main__":
    main()
