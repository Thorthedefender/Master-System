#!/usr/bin/env python3
"""Final MSC integrated cognitive runtime.

Extends the existing integrated server with active context, curiosity,
conflict tracking, Decision Evidence Matrices, Homeostasis/Resource regulation,
and Procedural Skill Selection around the bounded Brain runtime.
"""
from __future__ import annotations

import os
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from services.system.msc_master_ownership import claim_entrypoint, owned_path
from services.system.msc_master_config import startup_value
from services.system.msc_master_write_arbitration import WriteConflict
from services.system.msc_master_compatibility import CompatibilityError, ROUTES, negotiate
from services.fabric.msc_reasoning_request import preflight_http
from services.fabric.msc_context_manifest import bind_preflight, ContextHold
from services.fabric.msc_reasoning_outcome import failure as reasoning_failure, success as reasoning_success
from services.system.msc_master_entrypoint import CONTRACT_PATH, runtime_contract, serve_master
from services.system.msc_cross_store_snapshot import capture
from services.system.msc_master_runtime_context import reject_body_context

if __name__ == "__main__":
    claim_entrypoint("server_attention_integrated", Path(__file__).resolve().parent)

import server_integrated as integrated
from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_decision_matrix import DecisionEvidenceStore
from services.fabric.msc_homeostasis_fabric import HomeostasisResourceStore
from services.fabric.msc_skill_fabric import SkillSelectionStore

ATTENTION_PAGE = integrated.master.WEB / "routes" / "master" / "attention" / "index.html"
DECISION_PAGE = integrated.master.WEB / "routes" / "master" / "decision" / "index.html"
HOMEOSTASIS_PAGE = integrated.master.WEB / "routes" / "master" / "homeostasis" / "index.html"
SKILLS_PAGE = integrated.master.WEB / "routes" / "master" / "skills" / "index.html"
ATTENTION_STORE = AttentionFabricStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "attention-fabric.sqlite3"), integrated.FABRIC_STORE)
CURIOSITY_STORE = CuriosityFabricStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "curiosity-fabric.sqlite3"), integrated.FABRIC_STORE)
CONFLICT_STORE = ConflictResolutionStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "conflict-resolution.sqlite3"), integrated.FABRIC_STORE)
DECISION_STORE = DecisionEvidenceStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "decision-evidence.sqlite3"), integrated.FABRIC_STORE, cycle_engine=integrated.CYCLE_ENGINE)
HOMEOSTASIS_STORE = HomeostasisResourceStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "homeostasis-resource.sqlite3"), integrated.FABRIC_STORE)
SKILL_STORE = SkillSelectionStore(owned_path(integrated.master.STATE_DIR, "server_attention_integrated", "skill-selection.sqlite3"), integrated.MEMORY_STORE, integrated.FABRIC_STORE)
COGNITIVE_RUNTIME = CognitiveRuntimeCoordinator(
    integrated.CYCLE_ENGINE, ATTENTION_STORE, CURIOSITY_STORE,
    CONFLICT_STORE, DECISION_STORE, HOMEOSTASIS_STORE, SKILL_STORE,
)


class H(integrated.H):
    runtime_entrypoint = "server_attention_integrated"
    server_version = "MasterSystem/cognitive-integrated"

    def _send_augmented_page(self, path: Path, scripts: list[str]) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.send_error(404)
            return
        tags = "\n".join(f'<script src="{src}"></script>' for src in scripts)
        text = text.replace("</body>", tags + "\n</body>", 1) if "</body>" in text else text + tags
        raw = text.encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(raw)))
        self.end_headers(); self.wfile.write(raw)

    def _brain_post(self, route: str) -> None:
        if route not in {"/api/brain/cycle", "/api/brain/feedback"}:
            return super()._brain_post(route)
        phase="request"
        try:
            body = self._body_json()
            reject_body_context(body)
            negotiation = negotiate(route, self.runtime_entrypoint, body) if route in ROUTES else None
            if route == "/api/brain/cycle":
                inputs,preflight = preflight_http(body,self.headers)
                phase="runtime"
                with bind_preflight(preflight,entrypoint=self.runtime_entrypoint):
                    result = COGNITIVE_RUNTIME.run(**inputs)
                result = {**result,"reasoning_preflight":preflight,"reasoning_outcome":reasoning_success(result)}
            else:
                result = COGNITIVE_RUNTIME.feedback(cycle_id=body.get("cycle_id"), outcome=body.get("outcome"), score=float(body.get("score", 0)), notes=body.get("notes") or "")
            if negotiation is not None:
                result = {**result, "compatibility": negotiation}
            return self.json(200, result)
        except ContextHold as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except PermissionError as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(403, {"ok":False,"error":"reasoning_scope_denied","dispatch_performed":False})
        except CompatibilityError as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except WriteConflict as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except (TypeError, ValueError) as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(400, {"ok": False, "error": "invalid_brain_request", "detail": str(exc)})
        except Exception as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(500, {"ok": False, "error": "brain_runtime_error", "detail": str(exc)})

    def _curiosity_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/curiosity/refresh": result = CURIOSITY_STORE.refresh(ATTENTION_STORE.state())
            elif route == "/api/curiosity/resolve": result = CURIOSITY_STORE.resolve(body.get("item_id"), body.get("notes") or "")
            else: return self.json(404, {"ok": False, "error": "curiosity_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc: return self.json(400, {"ok": False, "error": "invalid_curiosity_request", "detail": str(exc)})
        except Exception as exc: return self.json(500, {"ok": False, "error": "curiosity_runtime_error", "detail": str(exc)})

    def _conflict_post(self, route: str) -> None:
        try:
            from services.fabric.msc_conflict_review import authorize
            from services.fabric.msc_reasoning_request import read_cycle_body
            authorize(self.headers)
            try:
                body=read_cycle_body(self.headers,self.rfile)
            except (ValueError,OSError):
                self.close_connection=True
                raise ValueError("invalid_conflict_review_body") from None
            if route != "/api/conflicts/resolve": return self.json(404, {"ok": False, "error": "conflict_route_not_found"})
            return self.json(200, CONFLICT_STORE.resolve(body.get("conflict_id"),review=body,headers=self.headers))
        except PermissionError:
            self.close_connection=True
            return self.json(403, {"ok":False,"error":"conflict_review_denied"})
        except (TypeError, ValueError) as exc: return self.json(400, {"ok": False, "error": "invalid_conflict_request", "detail": str(exc)})
        except Exception as exc: return self.json(500, {"ok": False, "error": "conflict_runtime_error", "detail": str(exc)})

    def _homeostasis_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route != "/api/homeostasis/resource": return self.json(404, {"ok": False, "error": "homeostasis_route_not_found"})
            return self.json(200, HOMEOSTASIS_STORE.observe_resource(resource_id=body.get("resource_id"), resource_kind=body.get("resource_kind"), state=body.get("state") or {}, source=body.get("source"), confidence=float(body.get("confidence", 0.8))))
        except (TypeError, ValueError) as exc: return self.json(400, {"ok": False, "error": "invalid_homeostasis_request", "detail": str(exc)})
        except Exception as exc: return self.json(500, {"ok": False, "error": "homeostasis_runtime_error", "detail": str(exc)})

    def _skills_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/skills/register":
                result = SKILL_STORE.register(name=body.get("name"), description=body.get("description"), steps=body.get("steps") or [], tags=body.get("tags") or [], preconditions=body.get("preconditions") or {}, effects=body.get("effects") or {}, risk=body.get("risk") or "unknown", capability_ref=body.get("capability_ref"), confidence=float(body.get("confidence", 0.7)))
            elif route == "/api/skills/match":
                result = SKILL_STORE.match(query=body.get("query") or "", facts=body.get("facts") or {}, limit=int(body.get("limit", 8)))
            elif route == "/api/skills/outcome":
                result = SKILL_STORE.record_outcome(skill_id=body.get("skill_id"), score=float(body.get("score", 0)), notes=body.get("notes") or "")
            else: return self.json(404, {"ok": False, "error": "skills_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc: return self.json(400, {"ok": False, "error": "invalid_skills_request", "detail": str(exc)})
        except Exception as exc: return self.json(500, {"ok": False, "error": "skills_runtime_error", "detail": str(exc)})

    def do_GET(self) -> None:
        if self._boot_read_held():
            return
        parsed = urlparse(self.path); route = parsed.path.rstrip("/")
        if route == "/master/attention": return self._send_augmented_page(ATTENTION_PAGE, ["/assets/attention-curiosity.js", "/assets/attention-conflicts.js"])
        if route == "/master/decision": return self._send_file(DECISION_PAGE, "text/html; charset=utf-8")
        if route == "/master/homeostasis": return self._send_file(HOMEOSTASIS_PAGE, "text/html; charset=utf-8")
        if route == "/master/skills": return self._send_file(SKILLS_PAGE, "text/html; charset=utf-8")
        if route == "/master/dashboard": return self._send_augmented_page(integrated.DASHBOARD_PAGE, ["/assets/dashboard-attention.js", "/assets/dashboard-decision.js", "/assets/dashboard-homeostasis.js", "/assets/dashboard-skills.js"])
        if route == "/master/brain": return self._send_augmented_page(integrated.BRAIN_PAGE, ["/assets/brain-attention.js", "/assets/brain-decision.js", "/assets/brain-homeostasis.js", "/assets/brain-skills.js"])
        if parsed.path == "/api/attention/state": return self.json(200, ATTENTION_STORE.state())
        if parsed.path == "/api/curiosity/state": return self.json(200, CURIOSITY_STORE.state())
        if parsed.path == "/api/conflicts/state": return self.json(200, CONFLICT_STORE.state())
        if parsed.path == "/api/decision/state": return self.json(200, DECISION_STORE.state())
        if parsed.path == "/api/homeostasis/state": return self.json(200, HOMEOSTASIS_STORE.state())
        if parsed.path == "/api/skills/state": return self.json(200, SKILL_STORE.state())
        if parsed.path == "/api/brain/state":
            result = capture(integrated.master.STATE_DIR, COGNITIVE_RUNTIME.state, executive=True)
            return self.json(200 if result.get("ok") else 503, result)
        return super().do_GET()

    def do_POST(self) -> None:
        if self._boot_write_held():
            return
        parsed = urlparse(self.path); route = parsed.path.rstrip("/")
        if parsed.path.startswith("/api/curiosity/"): return self._curiosity_post(route)
        if parsed.path.startswith("/api/conflicts/"): return self._conflict_post(route)
        if parsed.path.startswith("/api/homeostasis/"): return self._homeostasis_post(route)
        if parsed.path.startswith("/api/skills/"): return self._skills_post(route)
        return super().do_POST()


if __name__ == "__main__":
    host = startup_value("MASTER_HOST", lambda: os.environ.get("MASTER_HOST", "0.0.0.0")); port = startup_value("MASTER_PORT", lambda: int(os.environ.get("MASTER_PORT", "8000")))
    print(f"Master System: http://{host}:{port}/master"); print(f"Brain Center: http://{host}:{port}/master/brain")
    print(f"Attention Center: http://{host}:{port}/master/attention"); print(f"Decision Center: http://{host}:{port}/master/decision")
    print(f"Homeostasis: http://{host}:{port}/master/homeostasis"); print(f"Skills: http://{host}:{port}/master/skills")
    serve_master(host, port, H, server_factory=ThreadingHTTPServer, state_dir=integrated.master.STATE_DIR)
