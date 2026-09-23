"""Explicit HTTP provider adapters for MSC writing and video generation.

No provider is invoked during planning. Network execution happens only through
an explicit owner action. Provider credentials remain environment-only and are
never returned by provider state APIs.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


SCHEMA = "MSC-GENERATION-PROVIDERS-1.0"
REQUEST_SCHEMA = "MSC-GENERATION-PROVIDER-REQUEST-1.0"
RESPONSE_SCHEMA = "MSC-GENERATION-PROVIDER-RESPONSE-1.0"


class GenerationProviderError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class ProviderConfig:
    provider_id: str
    generator_kind: str
    endpoint: str
    token: str | None = None
    adult_mode_allowed: bool = False
    timeout_seconds: float = 120.0

    def validate(self) -> "ProviderConfig":
        provider_id = str(self.provider_id or "").strip()
        kind = str(self.generator_kind or "").strip().lower()
        endpoint = str(self.endpoint or "").strip()
        if not provider_id:
            raise ValueError("provider_id is required")
        if kind not in {"writing", "video"}:
            raise ValueError("provider generator_kind must be writing or video")
        parsed = urllib.parse.urlparse(endpoint)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("provider endpoint must be an http(s) URL")
        if parsed.username or parsed.password:
            raise ValueError("provider endpoint must not embed credentials")
        if self.timeout_seconds <= 0 or self.timeout_seconds > 3600:
            raise ValueError("provider timeout must be between 0 and 3600 seconds")
        return self

    def public_state(self) -> dict[str, Any]:
        parsed = urllib.parse.urlparse(self.endpoint)
        return {
            "provider_id": self.provider_id,
            "generator_kind": self.generator_kind,
            "configured": True,
            "endpoint": urllib.parse.urlunparse((
                parsed.scheme, parsed.netloc, parsed.path, "", "", ""
            )),
            "adult_mode_allowed": bool(self.adult_mode_allowed),
            "timeout_seconds": float(self.timeout_seconds),
            "credential_configured": bool(self.token),
            "credential_exposed": False,
        }


class GenerationProviderRegistry:
    def __init__(self, providers: list[ProviderConfig] | None = None):
        self.providers: dict[str, ProviderConfig] = {}
        for provider in providers or []:
            validated = provider.validate()
            if validated.provider_id in self.providers:
                raise ValueError(f"duplicate generation provider: {validated.provider_id}")
            self.providers[validated.provider_id] = validated

    @staticmethod
    def _bool_env(name: str, default: bool = False) -> bool:
        value = os.environ.get(name)
        if value is None:
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @classmethod
    def from_env(cls) -> "GenerationProviderRegistry":
        providers = []
        for kind, prefix, default_id in (
            ("writing", "MSC_WRITING_PROVIDER", "writing-http"),
            ("video", "MSC_VIDEO_PROVIDER", "video-http"),
        ):
            endpoint = os.environ.get(prefix + "_URL", "").strip()
            if not endpoint:
                continue
            timeout_raw = os.environ.get(prefix + "_TIMEOUT", "120" if kind == "writing" else "600")
            providers.append(ProviderConfig(
                provider_id=os.environ.get(prefix + "_ID", default_id).strip() or default_id,
                generator_kind=kind,
                endpoint=endpoint,
                token=os.environ.get(prefix + "_TOKEN") or None,
                adult_mode_allowed=cls._bool_env(prefix + "_ALLOW_ADULT", False),
                timeout_seconds=float(timeout_raw),
            ))
        return cls(providers)

    def get(self, provider_id: str, generator_kind: str | None = None) -> ProviderConfig:
        key = str(provider_id or "").strip()
        if not key or key not in self.providers:
            raise ValueError("generation provider is not configured")
        provider = self.providers[key]
        if generator_kind and provider.generator_kind != str(generator_kind).strip().lower():
            raise ValueError("generation provider kind does not match the job")
        return provider

    def state(self) -> dict[str, Any]:
        providers = [self.providers[key].public_state() for key in sorted(self.providers)]
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "providers": len(providers),
                "writing": sum(1 for x in providers if x["generator_kind"] == "writing"),
                "video": sum(1 for x in providers if x["generator_kind"] == "video"),
                "adult_enabled": sum(1 for x in providers if x["adult_mode_allowed"]),
            },
            "providers": providers,
            "policy": {
                "automatic_execution": False,
                "explicit_owner_execute_required": True,
                "credentials_returned": False,
                "redirects_followed": False,
                "adult_mode_requires_provider_opt_in": True,
                "medical_context_forwarded": False,
            },
        }

    def execute(self, job: dict[str, Any]) -> dict[str, Any]:
        provider = self.get(job.get("provider"), job.get("generator_kind"))
        if bool(job.get("adult_mode")) and not provider.adult_mode_allowed:
            raise ValueError("selected provider is not explicitly enabled for adult-mode jobs")
        context = job.get("context") if isinstance(job.get("context"), dict) else {}
        if context.get("medical_included"):
            raise ValueError("medical context cannot be forwarded to generation providers")

        payload = {
            "schema": REQUEST_SCHEMA,
            "job_id": job.get("job_id"),
            "generator_kind": job.get("generator_kind"),
            "prompt": job.get("prompt"),
            "adult_mode": bool(job.get("adult_mode")),
            "subjects": job.get("subjects") or [],
            "person_ids": job.get("person_ids") or [],
            "style": job.get("style") or {},
            "context": context,
            "policy": {
                "medical_included": False,
                "source_context_reviewed": True,
            },
        }
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "MSC-Generation-Provider/1.0",
        }
        if provider.token:
            headers["Authorization"] = "Bearer " + provider.token

        request = urllib.request.Request(
            provider.endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=provider.timeout_seconds) as response:
                raw = response.read()
                status = int(response.status)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise GenerationProviderError(f"provider HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            raise GenerationProviderError(f"provider unavailable: {exc}") from exc

        if status < 200 or status >= 300:
            raise GenerationProviderError(f"provider returned HTTP {status}")
        try:
            result = json.loads(raw.decode("utf-8") or "{}")
        except Exception as exc:
            raise GenerationProviderError("provider returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise GenerationProviderError("provider response must be a JSON object")
        if result.get("ok") is not True:
            raise GenerationProviderError(str(result.get("error") or "provider returned ok=false"))
        response_status = str(result.get("status") or "").strip().lower()
        if response_status != "completed":
            raise GenerationProviderError("provider v1 contract requires status=completed")
        output_refs = result.get("output_refs")
        if not isinstance(output_refs, list) or not output_refs or any(not str(x).strip() for x in output_refs):
            raise GenerationProviderError("completed provider response requires non-empty output_refs")

        return {
            "ok": True,
            "schema": RESPONSE_SCHEMA,
            "provider_id": provider.provider_id,
            "status": "completed",
            "provider_job_ref": str(result.get("provider_job_ref") or "").strip() or None,
            "output_refs": [str(x).strip() for x in output_refs],
            "metadata": result.get("metadata") if isinstance(result.get("metadata"), dict) else {},
        }
