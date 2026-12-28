from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse


HOST = os.getenv("MSC_SANDBOX_HOST", "0.0.0.0")
PORT = int(os.getenv("MSC_SANDBOX_PORT", "8090"))
DATA_DIR = Path(os.getenv("MSC_SANDBOX_DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "receipts.sqlite3"
MAX_BODY = int(os.getenv("MSC_SANDBOX_MAX_BODY_BYTES", str(12 * 1024 * 1024)))

ADAPTERS = {
    "person-store",
    "growth-engine",
    "knowledge-fabric",
    "calibration-candidate-registry",
    "financial-candidate-registry",
    "medical-candidate-registry",
    "calendar-candidate-registry",
    "relational-candidate-registry",
    "project-artifact-archive",
}

CANDIDATE_ADAPTER_DOMAINS = {
    "calibration-candidate-registry": "calibration",
    "financial-candidate-registry": "financial",
    "medical-candidate-registry": "medical",
    "calendar-candidate-registry": "calendar",
    "relational-candidate-registry": "relational",
}

DATA_DIR.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=FULL")
    return c


def initialize() -> None:
    with connect() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS receipts (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_id TEXT NOT NULL UNIQUE,
                idempotency_key TEXT NOT NULL UNIQUE,
                adapter_id TEXT NOT NULL,
                job_id TEXT,
                artifact_id TEXT,
                decision_id TEXT,
                domain TEXT,
                person_ref TEXT,
                route TEXT,
                source_name TEXT,
                source_project TEXT,
                content_sha256 TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                received_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_receipts_adapter ON receipts(adapter_id, seq DESC);
            CREATE INDEX IF NOT EXISTS idx_receipts_person ON receipts(person_ref, seq DESC);
            """
        )
        columns={row["name"] for row in c.execute("PRAGMA table_info(receipts)")}
        if "payload_sha256" not in columns:
            c.execute("ALTER TABLE receipts ADD COLUMN payload_sha256 TEXT")


initialize()


def _row(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


def validate_delivery(payload: dict[str, Any], expected_adapter: str) -> dict[str, Any]:
    if expected_adapter not in ADAPTERS:
        raise ValueError("unknown sandbox adapter")
    if payload.get("schema") != "MSC-INGEST-DELIVERY-1.0":
        raise ValueError("unsupported delivery schema")
    if payload.get("adapter_id") != expected_adapter:
        raise ValueError("adapter_id does not match destination endpoint")

    idem = str(payload.get("idempotency_key") or "").strip()
    if not idem:
        raise ValueError("idempotency_key is required")

    promotion = payload.get("promotion")
    content = payload.get("content")
    if not isinstance(promotion, dict) or not isinstance(content, dict):
        raise ValueError("promotion and content objects are required")
    if promotion.get("schema") != "MSC-INGEST-PROMOTION-ENVELOPE-1.0":
        raise ValueError("unsupported promotion envelope")
    if promotion.get("mode") != "HANDOFF_ONLY":
        raise ValueError("promotion must be HANDOFF_ONLY")
    if promotion.get("authoritative_write_performed") is not False:
        raise ValueError("authoritative_write_performed must be false")
    if content.get("encoding") != "base64":
        raise ValueError("sandbox expects base64 inline content")

    encoded = content.get("data")
    if not isinstance(encoded, str):
        raise ValueError("content.data must be base64 text")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except Exception as exc:
        raise ValueError(f"invalid base64 content: {exc}") from exc

    size = int(content.get("size_bytes", -1))
    if size != len(raw):
        raise ValueError("content size does not match decoded bytes")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != content.get("sha256"):
        raise ValueError("content SHA-256 mismatch")

    artifact = promotion.get("artifact") or {}
    approval = promotion.get("approval") or {}
    if artifact.get("sha256") != digest:
        raise ValueError("promotion artifact SHA-256 does not match content")

    route = str(approval.get("effective_route") or "").lstrip("/")
    domain = str(artifact.get("domain") or "").lower()
    person_ref = approval.get("effective_person_ref")
    if expected_adapter in {"person-store", "growth-engine"} and not person_ref:
        raise ValueError(f"{expected_adapter} requires effective_person_ref")
    if expected_adapter == "knowledge-fabric" and not person_ref:
        metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
        related = metadata.get("related_person_refs")
        package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
        if not (isinstance(related, list) and related) and not package.get("project_scoped"):
            raise ValueError(
                "knowledge-fabric requires a primary person or project-scoped related-person provenance"
            )
    candidate_domain = CANDIDATE_ADAPTER_DOMAINS.get(expected_adapter)
    if candidate_domain:
        candidate_root = candidate_domain + "/candidates"
        if (
            domain != candidate_domain
            or not (
                route == candidate_root
                or route.startswith(candidate_root + "/")
            )
        ):
            raise ValueError(
                f"{candidate_domain} sandbox accepts candidate routes only"
            )

    return {
        "idempotency_key": idem,
        "adapter_id": expected_adapter,
        "job_id": promotion.get("job_id"),
        "artifact_id": promotion.get("artifact_id"),
        "decision_id": approval.get("decision_id"),
        "domain": domain,
        "person_ref": person_ref,
        "route": route,
        "source_name": (promotion.get("source") or {}).get("name"),
        "source_project": (promotion.get("source") or {}).get("project"),
        "content_sha256": digest,
        "size_bytes": len(raw),
    }


def receipt_identity(item,digest):
    return {"schema":"MSC-INGEST-DELIVERY-RECEIPT-1.0","ok":True,"mode":"HANDOFF_ONLY",
            "authoritative_write_performed":False,"idempotency_key":item["idempotency_key"],
            "payload_sha256":digest,"adapter_id":item["adapter_id"],"job_id":item["job_id"],
            "artifact_id":item["artifact_id"],"decision_id":item["decision_id"],
            "content_sha256":item["content_sha256"],"destination_mode":"SANDBOX_NON_AUTHORITATIVE"}


def accept_delivery(payload: dict[str, Any], expected_adapter: str) -> dict[str, Any]:
    item = validate_delivery(payload, expected_adapter)
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        existing = c.execute(
            "SELECT * FROM receipts WHERE idempotency_key=?",
            (item["idempotency_key"],),
        ).fetchone()
        if existing:
            row = _row(existing) or {}
            if not row.get("payload_sha256") or row["payload_sha256"]!=digest:
                raise ValueError("idempotency_payload_checksum_conflict_or_legacy_unknown")
            return {
                "ok": True,
                "receipt_id": row["receipt_id"],
                "deduplicated": True,
                **receipt_identity(item,digest),
            }

        receipt_id = "rcpt_" + uuid.uuid4().hex
        received_at = now()
        c.execute(
            """
            INSERT INTO receipts(
                receipt_id,idempotency_key,adapter_id,job_id,artifact_id,decision_id,
                domain,person_ref,route,source_name,source_project,content_sha256,
                size_bytes,received_at,payload_sha256
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                receipt_id,
                item["idempotency_key"],
                item["adapter_id"],
                item["job_id"],
                item["artifact_id"],
                item["decision_id"],
                item["domain"],
                item["person_ref"],
                item["route"],
                item["source_name"],
                item["source_project"],
                item["content_sha256"],
                item["size_bytes"],
                received_at,
                digest,
            ),
        )
    return {
        "ok": True,
        "receipt_id": receipt_id,
        "deduplicated": False,
        "received_at": received_at,
        **receipt_identity(item,digest),
    }


def lookup_operation(key, digest):
    if not isinstance(key,str) or not 1<=len(key)<=512 or not isinstance(digest,str) or len(digest)!=64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("invalid_receipt_identity")
    with connect() as c:
        row=c.execute("SELECT * FROM receipts WHERE idempotency_key=?",(key,)).fetchone()
    result={"idempotency_key":key,"payload_sha256":digest,"mode":"SANDBOX_NON_AUTHORITATIVE"}
    if not row:
        return {**result,"status":"absent","atomic_same_key_retry_safe":True}
    if row["payload_sha256"]!=digest:
        return {**result,"status":"conflict_or_legacy_unknown"}
    return {**result,**receipt_identity(dict(row),digest),"status":"delivered","receipt_id":row["receipt_id"]}


def list_receipts(*, limit: int = 100, adapter_id: Optional[str] = None) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 1000))
    with connect() as c:
        if adapter_id:
            rows = c.execute(
                "SELECT * FROM receipts WHERE adapter_id=? ORDER BY seq DESC LIMIT ?",
                (adapter_id, limit),
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM receipts ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]


def get_receipt(receipt_id: str) -> Optional[dict[str, Any]]:
    receipt_id = str(receipt_id or "").strip()
    if not receipt_id:
        return None
    with connect() as c:
        row = c.execute(
            "SELECT * FROM receipts WHERE receipt_id=?",
            (receipt_id,),
        ).fetchone()
    return _row(row)


def summary() -> dict[str, Any]:
    with connect() as c:
        total = c.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        adapters = c.execute(
            "SELECT adapter_id, COUNT(*) AS n FROM receipts GROUP BY adapter_id ORDER BY adapter_id"
        ).fetchall()
        people = c.execute(
            "SELECT COUNT(DISTINCT person_ref) AS n FROM receipts WHERE person_ref IS NOT NULL AND person_ref<>''"
        ).fetchone()["n"]
    return {
        "ok": True,
        "mode": "SANDBOX_NON_AUTHORITATIVE",
        "authoritative_writes": False,
        "receipts_total": int(total),
        "people_seen": int(people),
        "by_adapter": {row["adapter_id"]: int(row["n"]) for row in adapters},
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "MSCReceiptSandbox/0.2"

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[receipt-sandbox] {self.address_string()} {fmt % args}", flush=True)

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        # Sign delivery and lookup receipts using a separately configured key.
        if payload.get("idempotency_key") and payload.get("payload_sha256"):
            key=os.getenv("MSC_SANDBOX_RECEIPT_KEY","")
            if len(key)>=32:
                payload=dict(payload)
                payload["receipt_signature"]=hmac.new(key.encode(),json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),hashlib.sha256).hexdigest()
        raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authenticated(self):
        token=os.getenv('MSC_SANDBOX_HANDOFF_TOKEN','')
        supplied=self.headers.get('Authorization','')
        return len(token)>=32 and hmac.compare_digest(supplied.encode(),('Bearer '+token).encode())

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        if path in {"/health", "/api/health"}:
            self.send_json(HTTPStatus.OK, {"ok": True, "service": "msc-receipt-sandbox", **summary()})
            return
        if path == "/api/sandbox/summary":
            self.send_json(HTTPStatus.OK, summary())
            return
        if path.startswith("/api/sandbox/capability/"):
            adapter=path.rsplit("/",1)[-1]
            if not self._authenticated():
                self.send_json(HTTPStatus.UNAUTHORIZED,{"ok":False,"error":"not_authorized"})
                return
            if adapter not in ADAPTERS:
                self.send_json(HTTPStatus.NOT_FOUND,{"ok":False,"error":"unknown_adapter"})
                return
            self.send_json(HTTPStatus.OK,{"schema":"MSC-INGEST-HANDOFF-CONTRACT-1.0","adapter_id":adapter,
                "authenticated":True,"mode":"HANDOFF_ONLY","receipt_schema":"MSC-INGEST-DELIVERY-RECEIPT-1.0",
                "atomic_idempotency":True,"authoritative_write_permitted":False})
            return
        if path == "/api/sandbox/receipt-query":
            if not self._authenticated():
                self.send_json(HTTPStatus.UNAUTHORIZED,{"ok":False,"error":"not_authorized"})
                return
            try:
                if set(query)!={"idempotency_key","payload_sha256"} or any(len(x)!=1 for x in query.values()):
                    raise ValueError("invalid_receipt_query")
                self.send_json(HTTPStatus.OK,lookup_operation(query["idempotency_key"][0],query["payload_sha256"][0]))
            except ValueError:
                self.send_json(HTTPStatus.BAD_REQUEST,{"ok":False,"error":"invalid_receipt_query"})
            return
        if path == "/api/sandbox/receipts":
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            adapter = query.get("adapter_id", [None])[0]
            self.send_json(HTTPStatus.OK, {"ok": True, "receipts": list_receipts(limit=limit, adapter_id=adapter)})
            return
        if path.startswith("/api/sandbox/receipts/"):
            receipt_id = path.split("/")[-1]
            receipt = get_receipt(receipt_id)
            if not receipt:
                self.send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "receipt_not_found"})
                return
            self.send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "SANDBOX_NON_AUTHORITATIVE",
                    "authoritative_writes": False,
                    "receipt": receipt,
                },
            )
            return
        self.send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found", "path": path})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 2 or parts[0] != "ingest" or parts[1] not in ADAPTERS:
            self.send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "unknown_sandbox_destination"})
            return
        if not self._authenticated():
            self.close_connection=True
            self.send_json(HTTPStatus.UNAUTHORIZED,{"ok":False,"error":"not_authorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid Content-Length"})
            return
        if length <= 0 or length > MAX_BODY:
            self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "invalid_body_size"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("delivery body must be an object")
            result = accept_delivery(payload, parts[1])
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "delivery_rejected", "detail": str(exc)})
            return
        self.send_json(HTTPStatus.OK, result)


if __name__ == "__main__":
    print(f"MSC Receipt Sandbox: http://{HOST}:{PORT} mode=non-authoritative")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
