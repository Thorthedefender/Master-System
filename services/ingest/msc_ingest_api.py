from __future__ import annotations

import json
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, urlparse

import msc_ingest_node as runtime
from msc_ingest_review import IngestReview


REVIEW = IngestReview(runtime.STORE)


class Handler(runtime.Handler):
    """v0.2 review API layered over the v0.1 ingest runtime."""

    server_version = "MSCIngest/0.2"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        parts = [p for p in path.split("/") if p]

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
                    "envelopes": REVIEW.ready_for_promotion(limit=limit),
                },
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
            },
        )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        parts = [p for p in path.split("/") if p]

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
        f"MSC Ingest Node 0.2 listening on http://{runtime.HOST}:{runtime.PORT} "
        f"drop={runtime.DROP_DIR} data={runtime.DATA_DIR} review=enabled",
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
