#!/usr/bin/env python3
"""Canonical Secure Connector runtime store.

The protocol/server implementation lives in msc_secure_connector. This adapter
keeps the persistence write explicit by column name so schema additions cannot
silently shift enrollment data.
"""
from __future__ import annotations

import os
import uuid
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from services.connector import msc_secure_connector as core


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
        return {
            "ok": True, "schema": core.SCHEMA, "device": self.get_device(device_id),
            "approval_required": True, "private_key_received_by_server": False,
        }


def main() -> None:
    host = os.environ.get("MSC_CONNECTOR_HOST", "0.0.0.0")
    port = int(os.environ.get("MSC_CONNECTOR_PORT", "8443"))
    db_path = os.environ.get("MSC_CONNECTOR_DB", "/data/connector.sqlite3")
    token = os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")
    store = ConnectorStore(db_path, token)
    print(f"MSC Secure Connector: http://{host}:{port}")
    print("Device trust: ECDSA P-256 + SHA-256 SPKI fingerprints")
    core.ThreadingHTTPServer.allow_reuse_address = True
    core.ConnectorServer((host, port), core.H, store).serve_forever()


if __name__ == "__main__":
    main()
