from __future__ import annotations

import base64
import http.client
import json
import sqlite3
import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from services.connector.msc_secure_connector_service import ConnectorStore, H, capabilities_for_role
from services.connector.msc_secure_connector import ConnectorServer


def b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class SecureConnectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ConnectorStore(Path(self.tmp.name) / "connector.sqlite3", "x" * 64)
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        self.public_der = self.private_key.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def enroll(self, device_class="desktop", requested_role="owner_admin"):
        issued = self.store.issue_enrollment(label="test device", requested_role=requested_role)
        request = self.store.request_enrollment(
            token=issued["enrollment_token"],
            device_name="Test Device",
            device_class=device_class,
            algorithm="ecdsa-p256-sha256",
            public_key_spki_b64=b64e(self.public_der),
            remote_addr="127.0.0.1",
        )
        device_id = request["device"]["device_id"]
        self.assertEqual(request["device"]["status"], "pending")
        self.assertFalse(request["private_key_received_by_server"])
        self.store.approve_device(device_id, requested_role)
        return device_id

    def authenticate(self, device_id):
        challenge = self.store.create_challenge(device_id, "127.0.0.1")
        signature = self.private_key.sign(
            challenge["message"].encode("utf-8"),
            ec.ECDSA(hashes.SHA256()),
        )
        verified = self.store.verify_challenge(
            challenge["challenge_id"], b64e(signature), "127.0.0.1"
        )
        return challenge, verified

    def test_person_binding_schema_preserves_v13_devices_table_rollback_shape(self):
        db_path = Path(self.tmp.name) / "connector.sqlite3"
        with sqlite3.connect(db_path) as con:
            columns = [row[1] for row in con.execute("PRAGMA table_info(devices)").fetchall()]
            self.assertEqual(columns, [
                "device_id", "device_name", "device_class", "algorithm",
                "public_key_spki_b64", "fingerprint_sha256", "role", "status",
                "enrollment_label", "created_at", "approved_at", "revoked_at",
                "last_seen_at",
            ])
            self.assertNotIn("person_id", columns)
            tables = {row[0] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            self.assertIn("device_person_bindings", tables)

            # v1.3 used a positional 13-value INSERT. It must remain valid after
            # v1.4 startup so a code rollback does not leave enrollment broken.
            con.execute(
                "INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "rollback-shape-test", "Rollback Shape", "desktop",
                    "ecdsa-p256-sha256", "test-spki", "ROLLBACK-SHAPE-FP",
                    "viewer", "pending", "rollback compatibility", 1,
                    None, None, None,
                ),
            )
            con.execute("DELETE FROM devices WHERE device_id='rollback-shape-test'")

    def test_enrollment_challenge_and_session(self):
        device_id = self.enroll()
        challenge, verified = self.authenticate(device_id)
        self.assertEqual(verified["device"]["device_id"], device_id)
        self.assertEqual(verified["device"]["role"], "owner_admin")
        self.assertIn("connector.admin", verified["device"]["capabilities"])
        self.assertTrue(verified["native_session_token"])
        session = self.store.authenticate_session(verified["native_session_token"], "127.0.0.1")
        self.assertIsNotNone(session)
        self.assertEqual(session["device_id"], device_id)
        self.assertEqual(session["channel"], "native")
        self.assertIn("msc.write", session["capabilities"])
        with self.assertRaises(PermissionError):
            self.store.verify_challenge(challenge["challenge_id"], "bad", "127.0.0.1")

    def test_bad_signature_is_rejected_without_consuming_challenge(self):
        device_id = self.enroll()
        challenge = self.store.create_challenge(device_id)
        other_key = ec.generate_private_key(ec.SECP256R1())
        bad_sig = other_key.sign(challenge["message"].encode(), ec.ECDSA(hashes.SHA256()))
        with self.assertRaises(PermissionError):
            self.store.verify_challenge(challenge["challenge_id"], b64e(bad_sig))
        good_sig = self.private_key.sign(challenge["message"].encode(), ec.ECDSA(hashes.SHA256()))
        verified = self.store.verify_challenge(challenge["challenge_id"], b64e(good_sig))
        self.assertTrue(verified["ok"])

    def test_one_time_enrollment_token_and_unique_key(self):
        issued = self.store.issue_enrollment(label="phone", requested_role="owner_mobile")
        first = self.store.request_enrollment(
            token=issued["enrollment_token"], device_name="Phone", device_class="mobile",
            algorithm="ecdsa-p256-sha256", public_key_spki_b64=b64e(self.public_der)
        )
        self.assertEqual(first["device"]["role"], "owner_mobile")
        with self.assertRaises(ValueError):
            self.store.request_enrollment(
                token=issued["enrollment_token"], device_name="Clone", device_class="mobile",
                algorithm="ecdsa-p256-sha256", public_key_spki_b64=b64e(self.public_der)
            )

    def test_enrollment_request_creates_owner_security_notification(self):
        device_id = self.enroll()
        _, verified = self.authenticate(device_id)
        session = self.store.authenticate_session(verified["native_session_token"])
        security = [x for x in self.store.notifications_for(session) if x["event_type"] == "security.device_enrollment_requested"]
        self.assertEqual(len(security), 1)
        self.assertEqual(security[0]["severity"], "attention")
        self.assertIn("Verify fingerprint", security[0]["body"])

    def test_role_capabilities_are_explicit_and_fail_closed(self):
        admin = capabilities_for_role("owner_admin")
        mobile = capabilities_for_role("owner_mobile")
        viewer = capabilities_for_role("viewer")
        unknown = capabilities_for_role("made-up-role")

        self.assertIn("connector.admin", admin)
        self.assertIn("msc.write", admin)
        self.assertIn("msc.mobile_actions", mobile)
        self.assertNotIn("msc.write", mobile)
        self.assertNotIn("connector.admin", mobile)
        self.assertEqual(viewer, ["msc.read", "notifications.read", "notifications.ack"])
        self.assertEqual(unknown, [])

    def test_owner_mobile_can_control_ingest_scan_and_decryption_but_not_broad_ingest_writes(self):
        server = ConnectorServer(("127.0.0.1", 0), H, self.store)
        handler = object.__new__(H)
        handler.server = server
        session = {
            "role": "owner_mobile",
            "capabilities": capabilities_for_role("owner_mobile"),
        }
        try:
            self.assertTrue(handler.role_allows_proxy(session, "POST", "/api/identity/assertions"))
            self.assertTrue(handler.role_allows_proxy(session, "POST", "/api/ingest/scan"))
            self.assertTrue(handler.role_allows_proxy(session, "POST", "/api/ingest/decryption/secret"))
            self.assertTrue(handler.role_allows_proxy(session, "POST", "/api/ingest/decryption/clear"))
            self.assertFalse(handler.role_allows_proxy(session, "POST", "/api/ingest/upload"))
            self.assertFalse(handler.role_allows_proxy(session, "POST", "/api/ingest/artifacts/example/approve"))
            self.assertFalse(handler.role_allows_proxy(session, "POST", "/api/ingest/promotions/example/dispatch"))
            self.assertFalse(handler.role_allows_proxy(session, "POST", "/api/connector-admin/devices/example/revoke"))
        finally:
            server.server_close()

    def test_private_overlay_denies_enrollment_but_allows_enrolled_key_auth(self):
        self._exercise_remote_enrollment_and_auth("private-overlay")

    def test_public_https_edge_denies_enrollment_but_allows_enrolled_key_auth(self):
        self._exercise_remote_enrollment_and_auth("public-https")

    def _exercise_remote_enrollment_and_auth(self, marker):
        server = ConnectorServer(("127.0.0.1", 0), H, self.store)
        server.edge_token = "e" * 64
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address

        def request(path, body):
            conn = http.client.HTTPConnection(host, port, timeout=5)
            raw = json.dumps(body).encode("utf-8")
            conn.request("POST", path, body=raw, headers={
                "Content-Type": "application/json",
                "X-MSC-Remote-Edge": marker,
                "X-MSC-Edge-Token": "e" * 64,
                "X-Forwarded-Proto": "https",
            })
            response = conn.getresponse()
            payload = json.loads(response.read().decode("utf-8") or "{}")
            status = response.status
            conn.close()
            return status, payload

        try:
            issued = self.store.issue_enrollment(label="remote denied", requested_role="owner_admin")
            status, denied = request("/api/connector/enroll/request", {
                "enrollment_token": issued["enrollment_token"],
                "device_name": "Remote New Device",
                "device_class": "desktop",
                "algorithm": "ecdsa-p256-sha256",
                "public_key_spki_b64": b64e(self.public_der),
            })
            self.assertEqual(status, 403)
            self.assertEqual(denied["error"], "remote_enrollment_disabled")

            # Enroll/approve the same key through the trusted local path.
            local = self.store.request_enrollment(
                token=issued["enrollment_token"],
                device_name="Already Enrolled",
                device_class="desktop",
                algorithm="ecdsa-p256-sha256",
                public_key_spki_b64=b64e(self.public_der),
            )
            device_id = local["device"]["device_id"]
            self.store.approve_device(device_id, "owner_admin")
            self.store.bind_device_person(device_id, "person-owner")

            status, challenge = request("/api/connector/auth/challenge", {"device_id": device_id})
            self.assertEqual(status, 200)
            signature = self.private_key.sign(
                challenge["message"].encode("utf-8"), ec.ECDSA(hashes.SHA256())
            )
            status, verified = request("/api/connector/auth/verify", {
                "challenge_id": challenge["challenge_id"],
                "signature_b64": b64e(signature),
            })
            self.assertEqual(status, 200)
            self.assertTrue(verified["ok"])
            self.assertEqual(verified["device"]["person_id"], "person-owner")
            self.assertTrue(verified["native_session_token"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_private_overlay_marker_and_internal_admin_are_fail_closed(self):
        server = ConnectorServer(("127.0.0.1",0),H,self.store)
        server.edge_token="e"*64
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for path,token,expected in (("/api/connector/meta","wrong","untrusted_remote_edge"),
                                        ("/internal/status","e"*64,"remote_internal_denied")):
                conn=http.client.HTTPConnection(*server.server_address,timeout=5)
                try:
                    conn.request("GET",path,headers={"X-MSC-Remote-Edge":"private-overlay","X-MSC-Edge-Token":token})
                    response=conn.getresponse()
                    self.assertEqual(response.status,403)
                    self.assertEqual(json.loads(response.read())["error"],expected)
                finally:
                    conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_public_edge_cookie_and_proxy_identity_are_fail_closed(self):
        captured = {}

        class MasterProbe(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                captured.clear()
                captured.update({k: v for k, v in self.headers.items()})
                raw = json.dumps({"ok": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        master = ThreadingHTTPServer(("127.0.0.1", 0), MasterProbe)
        master_thread = threading.Thread(target=master.serve_forever, daemon=True)
        master_thread.start()

        server = ConnectorServer(("127.0.0.1", 0), H, self.store)
        server.master_url = f"http://127.0.0.1:{master.server_address[1]}"
        server.edge_token = "edge-secret-" + ("x" * 52)
        connector_thread = threading.Thread(target=server.serve_forever, daemon=True)
        connector_thread.start()
        host, port = server.server_address

        def request(method, path, body=None, headers=None):
            conn = http.client.HTTPConnection(host, port, timeout=5)
            raw = None if body is None else json.dumps(body).encode("utf-8")
            h = dict(headers or {})
            if raw is not None:
                h.setdefault("Content-Type", "application/json")
            conn.request(method, path, body=raw, headers=h)
            response = conn.getresponse()
            response_body = response.read()
            out_headers = dict(response.getheaders())
            try:
                payload = json.loads(response_body.decode("utf-8") or "{}")
            except Exception:
                payload = {}
            status = response.status
            conn.close()
            return status, payload, out_headers

        edge_headers = {
            "X-MSC-Remote-Edge": "public-https",
            "X-MSC-Edge-Token": server.edge_token,
            "X-Forwarded-Proto": "https",
            "X-Forwarded-For": "198.51.100.25",
        }

        try:
            issued = self.store.issue_enrollment(label="edge-test", requested_role="owner_admin")
            enrolled = self.store.request_enrollment(
                token=issued["enrollment_token"],
                device_name="Bound Owner",
                device_class="desktop",
                algorithm="ecdsa-p256-sha256",
                public_key_spki_b64=b64e(self.public_der),
            )
            device_id = enrolled["device"]["device_id"]
            self.store.approve_device(device_id, "owner_admin")
            self.store.bind_device_person(device_id, "person-owner")

            # A forged public-edge marker is rejected before Connector logic uses
            # forwarded address/protocol metadata.
            bad_headers = {
                **edge_headers,
                "X-MSC-Edge-Token": "wrong-edge-token",
            }
            status, denied, _ = request(
                "POST", "/api/connector/auth/challenge",
                {"device_id": device_id},
                headers=bad_headers,
            )
            self.assertEqual(status, 403)
            self.assertEqual(denied["error"], "untrusted_remote_edge")

            status, challenge, _ = request(
                "POST", "/api/connector/auth/challenge",
                {"device_id": device_id},
                headers=edge_headers,
            )
            self.assertEqual(status, 200)
            signature = self.private_key.sign(
                challenge["message"].encode("utf-8"), ec.ECDSA(hashes.SHA256())
            )
            status, verified, _ = request(
                "POST", "/api/connector/auth/verify",
                {
                    "challenge_id": challenge["challenge_id"],
                    "signature_b64": b64e(signature),
                },
                headers=edge_headers,
            )
            self.assertEqual(status, 200)

            # Browser bootstrap over the trusted HTTPS edge must create a Secure,
            # HttpOnly, SameSite=Strict cookie.
            status, _, bootstrap_headers = request(
                "GET",
                f"/api/connector/session/bootstrap?code={verified['web_bootstrap_code']}&next=/msc",
                headers=edge_headers,
            )
            self.assertEqual(status, 302)
            cookie = bootstrap_headers.get("Set-Cookie", "")
            self.assertIn("Secure", cookie)
            self.assertIn("HttpOnly", cookie)
            self.assertIn("SameSite=Strict", cookie)

            # Client-supplied trust headers never pass through. Connector derives
            # them from the authenticated device/session and current person binding.
            status, payload, _ = request(
                "GET",
                "/api/probe",
                headers={
                    **edge_headers,
                    "Authorization": "Bearer " + verified["native_session_token"],
                    "X-MSC-Device-ID": "spoof-device",
                    "X-MSC-Device-Role": "viewer",
                    "X-MSC-Person-ID": "person-spoof",
                },
            )
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(captured.get("X-Msc-Device-Id"), device_id)
            self.assertEqual(captured.get("X-Msc-Device-Role"), "owner_admin")
            self.assertEqual(captured.get("X-Msc-Person-Id"), "person-owner")
            self.assertEqual(captured.get("X-Forwarded-For"), "198.51.100.25")
            self.assertNotEqual(captured.get("X-Msc-Person-Id"), "person-spoof")
        finally:
            server.shutdown()
            server.server_close()
            connector_thread.join(timeout=3)
            master.shutdown()
            master.server_close()
            master_thread.join(timeout=3)

    def test_large_ingest_upload_streams_past_small_general_proxy_limit(self):
        captured = {}

        class MasterUploadProbe(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                remaining = length
                received = 0
                while remaining:
                    chunk = self.rfile.read(min(128 * 1024, remaining))
                    if not chunk:
                        break
                    received += len(chunk)
                    remaining -= len(chunk)
                captured["path"] = self.path
                captured["received"] = received
                captured["device_id"] = self.headers.get("X-MSC-Device-ID")
                raw = json.dumps({"ok": True, "received": received}).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        master = ThreadingHTTPServer(("127.0.0.1", 0), MasterUploadProbe)
        master_thread = threading.Thread(target=master.serve_forever, daemon=True)
        master_thread.start()

        server = ConnectorServer(("127.0.0.1", 0), H, self.store)
        server.master_url = f"http://127.0.0.1:{master.server_address[1]}"
        server.max_proxy_body = 1024
        server.max_upload_body = 2 * 1024 * 1024
        server.proxy_timeout = 10
        connector_thread = threading.Thread(target=server.serve_forever, daemon=True)
        connector_thread.start()

        try:
            device_id = self.enroll()
            _, verified = self.authenticate(device_id)
            body = b"x" * (1536 * 1024)
            conn = http.client.HTTPConnection(*server.server_address, timeout=10)
            conn.request(
                "POST",
                "/api/ingest/upload?filename=large.zip&relative_path=large.zip",
                body=body,
                headers={
                    "Authorization": "Bearer " + verified["native_session_token"],
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(body)),
                },
            )
            response = conn.getresponse()
            payload = json.loads(response.read().decode("utf-8") or "{}")
            conn.close()

            self.assertEqual(response.status, 201)
            self.assertEqual(payload["received"], len(body))
            self.assertEqual(captured["received"], len(body))
            self.assertEqual(captured["device_id"], device_id)
            self.assertIn("/api/ingest/upload", captured["path"])
        finally:
            server.shutdown()
            server.server_close()
            connector_thread.join(timeout=3)
            master.shutdown()
            master.server_close()
            master_thread.join(timeout=3)

    def test_public_edge_authentication_is_rate_limited_per_forwarded_client(self):
        server = ConnectorServer(("127.0.0.1", 0), H, self.store)
        server.edge_token = "rate-edge-" + ("r" * 55)
        server.remote_auth_limit = 2
        server.remote_auth_window = 60
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address

        def request():
            conn = http.client.HTTPConnection(host, port, timeout=5)
            raw = json.dumps({"device_id": device_id}).encode("utf-8")
            conn.request("POST", "/api/connector/auth/challenge", body=raw, headers={
                "Content-Type": "application/json",
                "X-MSC-Remote-Edge": "public-https",
                "X-MSC-Edge-Token": server.edge_token,
                "X-Forwarded-Proto": "https",
                "X-Forwarded-For": "203.0.113.77",
            })
            response = conn.getresponse()
            payload = json.loads(response.read().decode("utf-8") or "{}")
            status = response.status
            headers = dict(response.getheaders())
            conn.close()
            return status, payload, headers

        try:
            device_id = self.enroll()
            self.assertEqual(request()[0], 200)
            self.assertEqual(request()[0], 200)
            status, payload, headers = request()
            self.assertEqual(status, 429)
            self.assertEqual(payload["error"], "remote_auth_rate_limited")
            self.assertGreaterEqual(int(headers["Retry-After"]), 1)
            audit = self.store.admin_state()["audit"]
            self.assertTrue(any(x["event_type"] == "REMOTE_AUTH_RATE_LIMITED" for x in audit))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_device_person_binding_flows_into_authenticated_sessions(self):
        device_id = self.enroll()
        bound = self.store.bind_device_person(device_id, "person-owner")
        self.assertEqual(bound["device"]["person_id"], "person-owner")

        _, verified = self.authenticate(device_id)
        self.assertEqual(verified["device"]["person_id"], "person-owner")
        session = self.store.authenticate_session(verified["native_session_token"])
        self.assertEqual(session["person_id"], "person-owner")

        state = self.store.admin_state()
        self.assertEqual(state["devices"][0]["person_id"], "person-owner")

        cleared = self.store.clear_device_person(device_id)
        self.assertIsNone(cleared["device"]["person_id"])
        refreshed = self.store.authenticate_session(verified["native_session_token"])
        self.assertIsNone(refreshed["person_id"])

    def test_revocation_invalidates_sessions(self):
        device_id = self.enroll()
        _, verified = self.authenticate(device_id)
        self.assertIsNotNone(self.store.authenticate_session(verified["native_session_token"]))
        self.store.revoke_device(device_id)
        self.assertIsNone(self.store.authenticate_session(verified["native_session_token"]))
        with self.assertRaises(PermissionError):
            self.store.create_challenge(device_id)

    def test_notifications_are_filtered_and_acknowledged(self):
        device_id = self.enroll()
        _, verified = self.authenticate(device_id)
        session = self.store.authenticate_session(verified["native_session_token"])
        self.store.create_notification({"title": "Admin alert", "severity": "warning", "target_role": "owner_admin"})
        self.store.create_notification({"title": "Mobile only", "severity": "info", "target_role": "owner_mobile"})
        items = self.store.notifications_for(session)
        titles = [x["title"] for x in items]
        self.assertIn("Admin alert", titles)
        self.assertIn("New MSC device awaiting approval", titles)
        self.assertNotIn("Mobile only", titles)
        admin_alert = next(x for x in items if x["title"] == "Admin alert")
        ack = self.store.acknowledge_notification(admin_alert["notification_id"], session)
        self.assertTrue(ack["ok"])
        refreshed = self.store.notifications_for(session)
        refreshed_alert = next(x for x in refreshed if x["notification_id"] == admin_alert["notification_id"])
        self.assertIsNotNone(refreshed_alert["acknowledged_at"])

    def test_admin_state_never_exposes_public_key_or_session_token_hash(self):
        device_id = self.enroll()
        self.authenticate(device_id)
        state = self.store.admin_state()
        self.assertEqual(state["summary"]["devices"], 1)
        self.assertIn("connector.admin", state["devices"][0]["capabilities"])
        self.assertEqual(state["security"]["authorization"], "role-capability-map")
        serialized = repr(state)
        self.assertNotIn("public_key_spki_b64", serialized)
        self.assertNotIn("token_hash", serialized)
        self.assertFalse(state["security"]["private_keys_stored"])


if __name__ == "__main__":
    unittest.main()
