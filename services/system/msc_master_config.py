"""PR37-021: validate critical Master startup configuration before state access.

Only the declared Master bootstrap/proxy/connector subset is covered. Other
service/domain environment variables retain their native parsers.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import re
import uuid
from pathlib import Path
from types import MappingProxyType
from urllib.parse import urlsplit
from services.system.msc_master_feature_matrix import MATRIX, MODES, enabled_features

SCHEMA = "MSC-MASTER-CONFIG-1.0"
PROFILES = ("server", "server_integrated", "server_attention_integrated", "server_runtime")
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_RESERVED = ("MASTER_CONFIG_", "MASTER_INGEST_", "MASTER_UPDATE_")
_DIGITS = re.compile(r"[0-9]{1,18}\Z")


class ConfigError(ValueError):
    def __init__(self, code, key=None):
        self.code, self.key = code, key
        # Do not include raw values or unknown environment names.
        super().__init__(code + (":" + key if key else ""))


@dataclass(frozen=True, repr=False)
class MasterConfig:
    entrypoint: str
    values: object
    sources: object


def _integer(raw, low, high):
    if not _DIGITS.fullmatch(raw):
        raise ValueError()
    result = int(raw)
    if not low <= result <= high:
        raise ValueError()
    return result


def _timeout(raw):
    value = float(raw)
    if not math.isfinite(value) or not 0.1 <= value <= 86400:
        raise ValueError()
    return value


def _boolean(raw):
    value = raw.strip().lower()
    if value not in _TRUE | _FALSE:
        raise ValueError()
    return value in _TRUE


def _text(raw):
    if not raw or len(raw) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError()
    return raw


def _url(raw):
    if raw == "":
        return ""
    _text(raw)
    if any(ch.isspace() for ch in raw) or "\\" in raw:
        raise ValueError()
    value = urlsplit(raw)
    if (value.scheme not in {"http", "https"} or not value.hostname
            or value.username is not None or value.password is not None
            or value.query or value.fragment or value.path not in {"", "/"}
            or (value.port is not None and not 1 <= value.port <= 65535)):
        raise ValueError()
    return raw.rstrip("/")


def _host(raw):
    _text(raw)
    if any(ch.isspace() for ch in raw) or any(ch in raw for ch in "/?#@"):
        raise ValueError()
    return raw


def _secret(raw):
    if raw == "":
        return ""
    return _text(raw)


def _remote_mode(raw):
    value = raw.strip().lower() or 'disabled'
    if value not in MODES:
        raise ValueError()
    return value


def _spec(root):
    return {
        "MASTER_CONFIG_SCHEMA_VERSION": (0, "1", lambda v: _integer(v, 1, 1)),
        "MASTER_HOST": (0, "0.0.0.0", _host),
        "MASTER_PORT": (0, "8000", lambda v: _integer(v, 0, 65535)),
        "MASTER_DATA_DIR": (0, str(root / ".master-runtime"), _text),
        "MSC_MASTER_ENVIRONMENT": (0, "production", _text),
        "MSC_MASTER_PRODUCTION_ROOT": (0, "", lambda v: _text(v) if v else ""),
        "MSC_MASTER_LAB_ROOT": (0, "", lambda v: _text(v) if v else ""),
        "MASTER_INGEST_URL": (1, "http://msc-ingest-node:8085", _url),
        "MASTER_SANDBOX_URL": (1, "http://msc-receipt-sandbox:8090", _url),
        "MASTER_UPDATE_MANIFEST": (1, str(root / "config" / "msc-update-manifest.json"), _text),
        "MASTER_UPDATE_STATE_DIR": (1, "/update-state", _text),
        "MASTER_UPDATE_CACHE_DIR": (1, "/update-cache", _text),
        "MASTER_INGEST_PROXY_MAX_BODY": (1, "67108864", lambda v: _integer(v, 1, 536870912)),
        "MASTER_INGEST_UPLOAD_MAX_BODY": (1, "8589934592", lambda v: _integer(v, 1, 1099511627776)),
        "MASTER_INGEST_PROXY_TIMEOUT_SECONDS": (1, "900", _timeout),
        "MSC_CONNECTOR_INTERNAL_URL": (3, "", lambda v: _url(v.strip())),
        "MSC_CONNECTOR_INTERNAL_TOKEN": (3, "", _secret),
        "MSC_INGEST_MASTER_CALLBACK_TOKEN": (3, "", _secret),
        "MSC_REQUIRE_CONNECTOR_ADMIN_ROLE": (3, "false", _boolean),
        "MSC_REQUIRE_PERSON_AUTH": (3, "false", _boolean),
        "MSC_REMOTE_PUBLIC": (3, "false", _boolean),
        "MSC_REMOTE_ACCESS_MODE": (3, "disabled", _remote_mode),
    }


def parse_master_config(entrypoint, root, environ=None):
    if entrypoint not in PROFILES:
        raise ConfigError("unknown_config_profile")
    env = os.environ if environ is None else environ
    specs = _spec(Path(root))
    if any(key.startswith(_RESERVED) and key not in specs for key in env):
        raise ConfigError("unknown_critical_config_key")
    layer = PROFILES.index(entrypoint)
    values, sources = {}, {}
    for key, (minimum, default, parser) in specs.items():
        if minimum > layer:
            continue
        raw = env[key] if key in env else default
        try:
            if type(raw) is not str or len(raw)>4096:
                raise ValueError()
            values[key] = parser(raw)
        except (ValueError, TypeError, OverflowError):
            raise ConfigError("invalid_config_value", key) from None
        sources[key] = "environment" if key in env else "default"
    if layer >= 1 and values["MASTER_INGEST_PROXY_MAX_BODY"] > values["MASTER_INGEST_UPLOAD_MAX_BODY"]:
        raise ConfigError("conflicting_proxy_upload_limits")
    # Configured connector without a token was already unusable for admin
    # calls. Do not certify such a contradictory canonical configuration.
    if layer >= 3 and values["MSC_CONNECTOR_INTERNAL_URL"] and not values["MSC_CONNECTOR_INTERNAL_TOKEN"].strip():
        raise ConfigError("connector_token_required")
    if MATRIX.conflicts(enabled_features(values)):
        raise ConfigError("incompatible_feature_dependencies")
    return MasterConfig(entrypoint, MappingProxyType(values), MappingProxyType(sources))


_STARTUP = None
_STARTUP_REVISION = None


def bind_startup_config(config):
    global _STARTUP, _STARTUP_REVISION
    if _STARTUP is not None:
        raise ConfigError("startup_config_already_bound")
    _STARTUP = config
    _STARTUP_REVISION = uuid.uuid4().hex


def startup_value(key, fallback):
    if _STARTUP is not None and key in _STARTUP.values:
        return _STARTUP.values[key]
    return fallback()


def startup_snapshot():
    """Internal only; never serialize the raw config or use its repr."""
    return _STARTUP, _STARTUP_REVISION
