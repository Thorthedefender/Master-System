from __future__ import annotations

import json
from http import HTTPStatus
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import msc_ingest_node as runtime
from msc_ingest_delivery import IngestDelivery, adapter_status, select_adapter
from msc_ingest_people import routing_snapshot
from msc_ingest_preview import PreviewError, render_image_preview
from msc_ingest_review import IngestReview, normalize_person_ref
from msc_ingest_upload import (
    UploadError,
    UploadTooLarge,
    begin_folder_upload,
    finalize_folder_upload,
    receive_folder_file,
    receive_upload,
)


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
    """v0.5 upload + bulk review + previews + routing inventory + receipt-driven handoff API."""

    server_version = "MSCIngest/0.5"

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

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
                    "version": "0.5.0",
                    "drop_dir": str(runtime.DROP_DIR),
                    "data_dir": str(runtime.DATA_DIR),
                    "queue": runtime.STORE.queue_counts(),
                    "adapters": adapter_status(),
                    "upload_enabled": True,
                    "decryption": {
                        "protocols": runtime.ingest_limits().get("decryption_protocols", []),
                        "secret_storage": "memory-only",
                        "loaded_secret_count": runtime.DECRYPTION_SECRETS.inventory()["count"],
                    },
                    "authoritative_writes": False,
                },
            )
            return

        if path == "/api/ingest/decryption":
            source = query.get("source", [None])[0]
            try:
                if source:
                    status = runtime.DECRYPTION_SECRETS.status(source)
                    preflight = runtime.preflight_drop(source)
                    self._send(HTTPStatus.OK, {
                        "ok": True,
                        "schema": "MSC-INGEST-DECRYPTION-1.0",
                        "secret": status,
                        "preflight": preflight["sources"][0] if preflight.get("sources") else None,
                        "policy": runtime.DECRYPTION_SECRETS.inventory()["policy"],
                    })
                else:
                    self._send(HTTPStatus.OK, {
                        "ok": True,
                        "schema": "MSC-INGEST-DECRYPTION-1.0",
                        **runtime.DECRYPTION_SECRETS.inventory(),
                    })
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found"})
            except ValueError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_decryption_source", "detail": str(exc)})
            return

        if path == "/api/ingest/people":
            try:
                limit = int(query.get("limit", ["5000"])[0])
            except ValueError:
                limit = 5000
            self._send(HTTPStatus.OK, routing_snapshot(runtime.STORE, limit=limit))
            return

        if path == "/api/ingest/review-queue":
            try:
                limit = int(query.get("limit", ["1000"])[0])
            except ValueError:
                limit = 1000
            modality = str(query.get("modality", [""])[0] or "").strip().lower()
            rows = REVIEW.review_queue(limit=limit)
            if modality:
                rows = [
                    row for row in rows
                    if str((((row.get("metadata") or {}).get("multimodal") or {}).get("modality") or "")).lower() == modality
                ]
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-REVIEW-QUEUE-1.0",
                    "count": len(rows),
                    "artifacts": rows,
                    "authoritative_writes": False,
                },
            )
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

        if (
            len(parts) == 5
            and parts[:3] == ["api", "ingest", "artifacts"]
            and parts[4] == "preview"
        ):
            artifact = REVIEW.get_artifact(parts[3])
            if not artifact:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "artifact_not_found"})
                return
            try:
                edge = int(query.get("max", ["512"])[0])
                body, content_type = render_image_preview(
                    artifact,
                    staging_root=runtime.STAGE_DIR,
                    max_edge=edge,
                )
                self._send_bytes(HTTPStatus.OK, body, content_type)
            except (TypeError, ValueError, PreviewError) as exc:
                self._send(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    {"ok": False, "error": "preview_unavailable", "detail": str(exc)},
                )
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
        folder_id = query.get("folder_id", [None])[0]
        relative_path = query.get("relative_path", [None])[0]
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid Content-Length"})
            return

        try:
            if folder_id:
                if not relative_path:
                    raise UploadError("relative_path is required for folder upload")
                result = receive_folder_file(
                    runtime,
                    self.rfile,
                    content_length=content_length,
                    folder_id=folder_id,
                    relative_path=relative_path,
                )
            else:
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

        status = HTTPStatus.OK if result.get("deduplicated") else HTTPStatus.CREATED
        self._send(status, result)

    @staticmethod
    def _person_route(artifact: dict[str, Any], person_ref: str) -> str:
        person = normalize_person_ref(person_ref)
        if not person:
            raise ValueError("person_ref is required")
        relative = str(artifact.get("relative_path") or artifact.get("id") or "artifact").replace("\\", "/").strip("/")
        if not relative:
            relative = str(artifact.get("id") or "artifact")
        domain = str(artifact.get("domain") or "").strip().lower()
        if domain == "multimodal":
            return f"people/{person}/media/{relative}"
        current = str(artifact.get("effective_route") or artifact.get("proposed_route") or "").strip("/")
        if "/unassigned" in current:
            return current.replace("/unassigned", f"/{person}", 1)
        if current.endswith("unassigned"):
            return current[: -len("unassigned")] + person
        return current or f"people/{person}/artifacts/{relative}"

    def _batch_review(self, body: dict[str, Any]) -> None:
        raw_ids = body.get("artifact_ids")
        if not isinstance(raw_ids, list):
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "artifact_ids must be a list"})
            return
        artifact_ids = list(dict.fromkeys(str(x).strip() for x in raw_ids if str(x).strip()))
        if not artifact_ids or len(artifact_ids) > 500:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "artifact_ids must contain 1 to 500 unique ids"})
            return

        action = str(body.get("action") or "").strip().lower()
        if action not in {"assign", "approve", "archive", "reject"}:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "action must be assign, approve, archive, or reject"})
            return
        person_ref = body.get("person_ref")
        if action in {"assign", "approve"} and not str(person_ref or "").strip():
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "person_ref is required"})
            return

        actor = str(body.get("actor") or "control-center")
        note = str(body.get("note") or "")
        successes: list[dict[str, Any]] = []
        failures: list[dict[str, str]] = []
        for artifact_id in artifact_ids:
            try:
                artifact = REVIEW.get_artifact(artifact_id)
                if not artifact:
                    raise KeyError("artifact_not_found")
                if action == "reject":
                    decision = REVIEW.decide(
                        artifact_id,
                        action="reject",
                        actor=actor,
                        note=note,
                    )
                elif action == "archive":
                    relative = str(artifact.get("relative_path") or artifact_id).replace("\\", "/").strip("/")
                    decision = REVIEW.decide(
                        artifact_id,
                        action="approve",
                        route=f"archive/{relative}",
                        person_ref=None,
                        actor=actor,
                        note=note or "bulk approval as shared/project artifact",
                    )
                else:
                    route = self._person_route(artifact, str(person_ref))
                    decision = REVIEW.decide(
                        artifact_id,
                        action="reroute" if action == "assign" else "approve",
                        route=route,
                        person_ref=str(person_ref),
                        actor=actor,
                        note=note or ("bulk person assignment" if action == "assign" else "bulk person assignment + approval"),
                    )
                successes.append({"artifact_id": artifact_id, "decision": decision})
            except (KeyError, ValueError) as exc:
                failures.append({"artifact_id": artifact_id, "error": str(exc)})

        status = HTTPStatus.OK if not failures else HTTPStatus.MULTI_STATUS
        self._send(
            status,
            {
                "ok": not failures,
                "schema": "MSC-INGEST-BATCH-REVIEW-1.0",
                "action": action,
                "requested": len(artifact_ids),
                "succeeded": len(successes),
                "failed": len(failures),
                "results": successes,
                "failures": failures,
                "authoritative_write_performed": False,
            },
        )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

        if path == "/api/ingest/decryption/secret":
            try:
                body = runtime._json_body(self)
                source = str(body.get("source") or "").strip()
                passphrase = body.get("passphrase")
                ttl_seconds = body.get("ttl_seconds")
                sources = runtime._scan_sources(source)
                if len(sources) != 1:
                    raise ValueError("exactly one source is required")
                source_path = sources[0]
                preflight_before = runtime.preflight_source(source_path)
                if not (preflight_before.get("decryption") or {}).get("required"):
                    raise ValueError("source is not an encrypted ZIP archive")
                secret = runtime.DECRYPTION_SECRETS.put(
                    source,
                    passphrase,
                    ttl_seconds=int(ttl_seconds) if ttl_seconds is not None else None,
                )
                preflight_after = runtime.preflight_source(source_path)
                self._send(HTTPStatus.OK, {
                    "ok": True,
                    "schema": "MSC-INGEST-DECRYPTION-SECRET-1.0",
                    "secret": secret,
                    "preflight": preflight_after,
                    "policy": runtime.DECRYPTION_SECRETS.inventory()["policy"],
                })
            except FileNotFoundError:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found"})
            except (TypeError, ValueError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "decryption_secret_rejected", "detail": str(exc)})
            return

        if path == "/api/ingest/decryption/clear":
            try:
                body = runtime._json_body(self)
                source = str(body.get("source") or "").strip()
                cleared = runtime.DECRYPTION_SECRETS.clear(source)
                self._send(HTTPStatus.OK, {
                    "ok": True,
                    "source": source,
                    "cleared": cleared,
                    "secret_persisted": False,
                })
            except ValueError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_decryption_source", "detail": str(exc)})
            return

        if path == "/api/ingest/review/batch":
            try:
                body = runtime._json_body(self)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return
            self._batch_review(body)
            return

        if path == "/api/ingest/folders/begin":
            try:
                body = runtime._json_body(self)
                result = begin_folder_upload(
                    runtime,
                    name=str(body.get("name") or "folder"),
                    expected_files=int(body.get("expected_files") or 0),
                )
                self._send(HTTPStatus.CREATED, result)
            except (TypeError, ValueError, UploadError, UploadTooLarge) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "folder_upload_begin_failed", "detail": str(exc)})
            return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "folders"] and parts[4] == "finalize":
            try:
                runtime._json_body(self)
                result = finalize_folder_upload(runtime, folder_id=parts[3])
                self._send(HTTPStatus.OK if result.get("deduplicated") else HTTPStatus.CREATED, result)
            except UploadTooLarge as exc:
                self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "folder_upload_too_large", "detail": str(exc)})
            except UploadError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "folder_upload_finalize_failed", "detail": str(exc)})
            except Exception as exc:
                self._send(HTTPStatus.UNPROCESSABLE_ENTITY, {"ok": False, "error": "folder_ingest_failed", "detail": str(exc)})
            return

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
        f"MSC Ingest Node 0.5 listening on http://{runtime.HOST}:{runtime.PORT} "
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
