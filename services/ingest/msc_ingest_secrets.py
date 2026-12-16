"""Ephemeral decryption-secret vault for MSC ingest.

Secrets exist only in process memory, are never written to SQLite/audit state,
and expire automatically. The vault deliberately keys secrets by top-level drop
filename so an owner must explicitly authorize decryption of each source.
"""
from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any


class IngestSecretVault:
    def __init__(self, *, default_ttl: int = 900, max_ttl: int = 3600, max_secret_bytes: int = 4096):
        self.default_ttl = max(30, int(default_ttl))
        self.max_ttl = max(self.default_ttl, int(max_ttl))
        self.max_secret_bytes = max(64, int(max_secret_bytes))
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _source_name(source: str) -> str:
        value = str(source or "").strip()
        if not value or Path(value).name != value:
            raise ValueError("source must be a top-level drop filename")
        return value

    @staticmethod
    def _zero(secret: bytearray) -> None:
        for index in range(len(secret)):
            secret[index] = 0

    def _cleanup_locked(self) -> None:
        now = time.time()
        expired = [key for key, item in self._items.items() if float(item["expires_at"]) <= now]
        for key in expired:
            item = self._items.pop(key)
            self._zero(item["secret"])

    def put(self, source: str, passphrase: str | bytes, *, ttl_seconds: int | None = None, source_signature=None) -> dict[str, Any]:
        name = self._source_name(source)
        if isinstance(passphrase, str):
            raw = passphrase.encode("utf-8")
        elif isinstance(passphrase, (bytes, bytearray)):
            raw = bytes(passphrase)
        else:
            raise ValueError("passphrase must be text or bytes")
        if not raw:
            raise ValueError("passphrase is required")
        if len(raw) > self.max_secret_bytes:
            raise ValueError("passphrase exceeds maximum length")
        ttl = self.default_ttl if ttl_seconds is None else int(ttl_seconds)
        ttl = max(30, min(self.max_ttl, ttl))
        now = time.time()
        item = {
            "secret": bytearray(raw),
            "created_at": now,
            "expires_at": now + ttl,
            "secret_id": "decrypt-" + secrets.token_hex(12),
            "source_signature": source_signature,
        }
        with self._lock:
            self._cleanup_locked()
            previous = self._items.pop(name, None)
            if previous is not None:
                self._zero(previous["secret"])
            self._items[name] = item
        return self.status(name)

    def peek(self, source: str, *, source_signature=None) -> bytes | None:
        name = self._source_name(source)
        with self._lock:
            self._cleanup_locked()
            item = self._items.get(name)
            if item is not None and item.get("source_signature") is not None and item["source_signature"] != source_signature:
                self._zero(item["secret"])
                self._items.pop(name,None)
                return None
            return bytes(item["secret"]) if item is not None else None

    def valid(self, source, secret_id, *, source_signature=None):
        with self._lock:
            self._cleanup_locked()
            item=self._items.get(self._source_name(source))
            return bool(item and item["secret_id"]==secret_id and (item.get("source_signature") is None or item["source_signature"]==source_signature))

    def expire(self):
        with self._lock:
            before=len(self._items)
            self._cleanup_locked()
            return before-len(self._items)

    def clear(self, source: str) -> bool:
        name = self._source_name(source)
        with self._lock:
            self._cleanup_locked()
            item = self._items.pop(name, None)
            if item is None:
                return False
            self._zero(item["secret"])
            return True

    def status(self, source: str) -> dict[str, Any]:
        name = self._source_name(source)
        with self._lock:
            self._cleanup_locked()
            item = self._items.get(name)
            if item is None:
                return {
                    "source": name,
                    "loaded": False,
                    "secret_id": None,
                    "expires_in_seconds": 0,
                }
            return {
                "source": name,
                "loaded": True,
                "secret_id": item["secret_id"],
                "expires_in_seconds": max(0, int(float(item["expires_at"]) - time.time())),
            }

    def inventory(self) -> dict[str, Any]:
        with self._lock:
            self._cleanup_locked()
            return {
                "loaded_sources": sorted(self._items),
                "count": len(self._items),
                "policy": {
                    "memory_only": True,
                    "sqlite_persistence": False,
                    "audit_secret_persistence": False,
                    "automatic_reuse_across_sources": False,
                    "expires": True,
                },
            }
