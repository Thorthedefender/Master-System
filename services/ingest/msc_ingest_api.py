from __future__ import annotations

import json
from http import HTTPStatus
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import msc_ingest_node as runtime
from msc_ingest_delivery import IngestDelivery, adapter_status, select_adapter
from msc_ingest_people import routing_snapshot
from msc_ingest_review import IngestReview
from msc_ingest_upload import UploadError, UploadTooLarge, receive_upload


REVIEW = IngestReview(runtime.STORE)
DELIVERY = IngestDelivery(runtime.STORE)


def _promotion_envelope(artifact_id: str) -> Optional[dict[str, Any]]:
    for envelope in REVIEW.ready_for_promotion(limit=500):
        if envelope.get("artifact_id") == artifact_id:
            return envelope
    return None


def _ready_rows(limit: int = 100) -> list[dict[str, Any]]:
    statuses = {x["adapter_id"]: x for x in adapter_status()}
    rows: list[dict[str, Any]] = []
    for envelope in REVIEW.ready_for_promotion(limit=limit):
        row = dict(envelope)
        try:
            spec = select_adapter(envelope)
            configured = bool(statuses.get(spec.adapter_id, {}).get("configured"))
            row["adapter"] = {
                "adapter_id": spec.adapter_id,
                "title": spec.title,
                "configured": configured,
            }
        except ValueError as exc:
            row["adapter"] = {
                "adapter_id": None,
                "title": "No safe adapter",
                "configured": False,
                "error": str(exc),
            }
        rows.append(row)
    return rows


class Handler(runtime.Handler):
    """v0.4 upload + review + routing inventory + receipt-driven handoff API."""

    server_version = "MSCIngest/0.4"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

        if path in {"/health", "/api/health"}:
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "msc-ingest-node",
                    "version": "0.4.0",
                    "drop_dir": str(runtime.DROP_DIR),
                    "data_dir": str(runtime.DATA_DIR),
                    "queue": runtime.STORE.queue_counts(),
                    "adapters": adapter_status(),
                    "upload_enabled": True,
                    "authoritative_writes": False,
                },
            )
            return

        if path == "/api/ingest/people":
            try:
                limit = int(query.get("limit", ["5000"])[0])
            except ValueError:
                limit = 5000
            self._send(HTTPStatus.OK, routing_snapshot(runtime.STORE, limit=limit))
            return

        if path == "/api/ingest/adapters":
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "HTTP_HANDOFF_ONLY",
                    "authoritative_writes": False,
                    "adapters": adapter_status(),
                },
            )
            return

        if path == "/api/ingest/ready":
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "mode": "HANDOFF_ONLY",
                    "authoritative_writes": False,
                    "envelopes": _ready_rows(limit=limit),
                },
            )
            return

        if path == "/api/ingest/deliveries":
            artifact_id = query.get("artifact_id", [None])[0]
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "deliveries": DELIVERY.list_attempts(artifact_id=artifact_id, limit=limit),
                },
            )
            return

        if len(parts) == 4 and parts[:3] == ["api", "ingest", "promotions"]:
            envelope = _promotion_envelope(parts[3])
            if not envelope:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "approved_promotion_not_found"},
                )
                return
            self._send(HTTPStatus.OK, {"ok": True, "promotion": envelope})
            return

        if len(parts) == 4 and parts[:3] == ["api", "ingest", "artifacts"]:
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "artifact_not_found"},
                )
                return
            self._send(HTTPStatus.OK, {"ok": True, "artifact": artifact})
            return

        if (
            len(parts) == 5
            and parts[:3] == ["api", "ingest", "artifacts"]
            and parts[4] == "decisions"
        ):
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "artifact_not_found"},
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "artifact_id": parts[3],
                    "decisions": REVIEW.list_decisions(parts[3]),
                },
            )
            return

        super().do_GET()

    def _review_decision(self, artifact_id: str, action: str, body: dict[str, Any]) -> None:
        try:
            decision = REVIEW.decide(
                artifact_id,
                action=action,
                route=body.get("route"),
                person_ref=body.get("person_ref"),
                actor=str(body.get("actor", "control-center")),
                note=str(body.get("note", "")),
            )
        except KeyError:
            self._send(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "artifact_not_found"},
            )
            return
        except ValueError as exc:
            self._send(
                HTTPStatus.CONFLICT,
                {"ok": False, "error": "review_decision_rejected", "detail": str(exc)},
            )
            return

        self._send(
            HTTPStatus.OK,
            {
                "ok": True,
                "decision": decision,
                "artifact": REVIEW.get_artifact(artifact_id),
                "promotion": _promotion_envelope(artifact_id),
            },
        )

    def _promotion_action(self, artifact_id: str, action: str) -> None:
        envelope = _promotion_envelope(artifact_id)
        if not envelope:
            self._send(
                HTTPStatus.CONFLICT,
                {"ok": False, "error": "artifact_is_not_approved_for_promotion"},
            )
            return

        result = DELIVERY.validate(envelope) if action == "validate" else DELIVERY.dispatch(envelope)
        status = HTTPStatus.OK if result.get("ok") else HTTPStatus.CONFLICT
        self._send(status, result)

    def _upload(self, query: dict[str, list[str]]) -> None:
        filename = query.get("filename", [""])[0]
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid Content-Length"})
            return

        try:
            result = receive_upload(
                runtime,
                self.rfile,
                content_length=content_length,
                filename=filename,
            )
        except UploadTooLarge as exc:
            self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "upload_too_large", "detail": str(exc)})
            return
        except UploadError as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_upload", "detail": str(exc)})
            return
        except Exception as exc:
            self._send(HTTPStatus.UNPROCESSABLE_ENTITY, {"ok": False, "error": "ingest_upload_failed", "detail": str(exc)})
            return

        self._send(HTTPStatus.OK if result.get("deduplicated") else HTTPStatus.CREATED, result)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

        if path == "/api/ingest/upload":
            self._upload(query)
            return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "promotions"]:
            action = parts[4].lower()
            if action in {"validate", "dispatch"}:
                try:
                    runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._promotion_action(parts[3], action)
                return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "artifacts"]:
            action = parts[4].lower()
            if action in {"approve", "reject", "reroute", "decision"}:
                try:
                    body = runtime._json_body(self)
                except (ValueError, json.JSONDecodeError) as exc:
                    self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return

                if action == "decision":
                    requested = str(body.get("action", "")).strip().lower()
                    if requested not in {"approve", "reject", "reroute"}:
                        self._send(
                            HTTPStatus.BAD_REQUEST,
                            {"ok": False, "error": "action must be approve, reject, or reroute"},
                        )
                        return
                    action = requested

                self._review_decision(parts[3], action, body)
                return

        super().do_POST()


def main() -> None:
    runtime.signal.signal(runtime.signal.SIGTERM, runtime._stop)
    runtime.signal.signal(runtime.signal.SIGINT, runtime._stop)

    scanner = runtime.ScannerThread()
    scanner.start()

    server = runtime.ThreadingHTTPServer((runtime.HOST, runtime.PORT), Handler)
    server.daemon_threads = True
    server.timeout = 1
    print(
        f"MSC Ingest Node 0.4 listening on http://{runtime.HOST}:{runtime.PORT} "
        f"drop={runtime.DROP_DIR} data={runtime.DATA_DIR} upload=enabled review=enabled delivery=enabled",
        flush=True,
    )
    try:
        while not runtime.STOP.is_set():
            server.handle_request()
    finally:
        server.server_close()
        runtime.STOP.set()
        scanner.join(timeout=2)


if __name__ == "__main__":
    main()
