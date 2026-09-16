#!/usr/bin/env python3
"""Final MSC integrated cognitive runtime.

This thin layer extends the existing integrated server instead of duplicating
its ingest, memory, world-model, update, and Control Center boundaries. It adds
active cognitive context, curiosity questions, explicit evidence conflicts,
and transparent Decision Evidence Matrices around the bounded Brain runtime.
"""
from __future__ import annotations

import os
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import server_integrated as integrated
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_decision_matrix import DecisionEvidenceStore


ATTENTION_PAGE = integrated.master.WEB / "routes" / "master" / "attention" / "index.html"
DECISION_PAGE = integrated.master.WEB / "routes" / "master" / "decision" / "index.html"
ATTENTION_STORE = AttentionFabricStore(
    integrated.master.STATE_DIR / "attention-fabric.sqlite3",
    integrated.FABRIC_STORE,
)
CURIOSITY_STORE = CuriosityFabricStore(
    integrated.master.STATE_DIR / "curiosity-fabric.sqlite3",
    integrated.FABRIC_STORE,
)
CONFLICT_STORE = ConflictResolutionStore(
    integrated.master.STATE_DIR / "conflict-resolution.sqlite3",
    integrated.FABRIC_STORE,
)
DECISION_STORE = DecisionEvidenceStore(
    integrated.master.STATE_DIR / "decision-evidence.sqlite3",
    integrated.FABRIC_STORE,
)
COGNITIVE_RUNTIME = CognitiveRuntimeCoordinator(
    integrated.CYCLE_ENGINE,
    ATTENTION_STORE,
    CURIOSITY_STORE,
    CONFLICT_STORE,
    DECISION_STORE,
)


class H(integrated.H):
    server_version = "MasterSystem/cognitive-integrated"

    def _send_augmented_page(self, path: Path, scripts: list[str]) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.send_error(404)
            return
        tags = "\n".join(f'<script src="{src}"></script>' for src in scripts)
        if "</body>" in text:
            text = text.replace("</body>", tags + "\n</body>", 1)
        else:
            text += tags
        raw = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _brain_post(self, route: str) -> None:
        if route not in {"/api/brain/cycle", "/api/brain/feedback"}:
            return super()._brain_post(route)
        try:
            body = self._body_json()
            if route == "/api/brain/cycle":
                result = COGNITIVE_RUNTIME.run(
                    goal=body.get("goal"),
                    observations=body.get("observations") or {},
                    constraints=body.get("constraints") or [],
                )
            else:
                result = COGNITIVE_RUNTIME.feedback(
                    cycle_id=body.get("cycle_id"),
                    outcome=body.get("outcome"),
                    score=float(body.get("score", 0)),
                    notes=body.get("notes") or "",
                )
            return self.json(200, result)
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_brain_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "brain_runtime_error", "detail": str(exc)})

    def _curiosity_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/curiosity/refresh":
                result = CURIOSITY_STORE.refresh(ATTENTION_STORE.state())
            elif route == "/api/curiosity/resolve":
                result = CURIOSITY_STORE.resolve(body.get("item_id"), body.get("notes") or "")
            else:
                return self.json(404, {"ok": False, "error": "curiosity_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_curiosity_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "curiosity_runtime_error", "detail": str(exc)})

    def _conflict_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/conflicts/resolve":
                result = CONFLICT_STORE.resolve(
                    body.get("conflict_id"),
                    selected_value=body.get("selected_value"),
                    notes=body.get("notes") or "",
                )
            else:
                return self.json(404, {"ok": False, "error": "conflict_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_conflict_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "conflict_runtime_error", "detail": str(exc)})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")
        if route == "/master/attention":
            return self._send_augmented_page(
                ATTENTION_PAGE,
                ["/assets/attention-curiosity.js", "/assets/attention-conflicts.js"],
            )
        if route == "/master/decision":
            return self._send_file(DECISION_PAGE, "text/html; charset=utf-8")
        if route == "/master/dashboard":
            return self._send_augmented_page(
                integrated.DASHBOARD_PAGE,
                ["/assets/dashboard-attention.js", "/assets/dashboard-decision.js"],
            )
        if route == "/master/brain":
            return self._send_augmented_page(
                integrated.BRAIN_PAGE,
                ["/assets/brain-attention.js", "/assets/brain-decision.js"],
            )
        if parsed.path == "/api/attention/state":
            return self.json(200, ATTENTION_STORE.state())
        if parsed.path == "/api/curiosity/state":
            return self.json(200, CURIOSITY_STORE.state())
        if parsed.path == "/api/conflicts/state":
            return self.json(200, CONFLICT_STORE.state())
        if parsed.path == "/api/decision/state":
            return self.json(200, DECISION_STORE.state())
        if parsed.path == "/api/brain/state":
            return self.json(200, COGNITIVE_RUNTIME.state())
        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")
        if parsed.path.startswith("/api/curiosity/"):
            return self._curiosity_post(route)
        if parsed.path.startswith("/api/conflicts/"):
            return self._conflict_post(route)
        return super().do_POST()


if __name__ == "__main__":
    host = os.environ.get("MASTER_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTER_PORT", "8000"))
    print(f"Master System: http://{host}:{port}/master")
    print(f"Dashboard UI: http://{host}:{port}/master/dashboard")
    print(f"Brain Center: http://{host}:{port}/master/brain")
    print(f"Attention Center: http://{host}:{port}/master/attention")
    print(f"Decision Center: http://{host}:{port}/master/decision")
    print(f"Memory Fabric: http://{host}:{port}/master/memory")
    print(f"World Model: http://{host}:{port}/master/world")
    print(f"Cognitive Fabrics: http://{host}:{port}/master/fabrics")
    print(f"Update Center: http://{host}:{port}/master/updates")
    ThreadingHTTPServer((host, port), H).serve_forever()
