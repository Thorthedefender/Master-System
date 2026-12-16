"""PR37-041: Master root identity and conservative synthetic startup fence.

The managed Master process owns its root marker under the existing lease.
Production legacy roots may be adopted; synthetic roots must be new or
already synthetic-marked. The separate Lab is not a Master entrypoint.
This is a local application guard, not OS-level sandboxing.
"""
from pathlib import Path
import json
import os
import stat
import uuid

from services.system.msc_master_ownership import OwnershipError, LOCK_NAME

MARKER = ".msc-master-environment.json"
SCHEMA = "MSC-MASTER-ROOT-1.0"
_MODES = {"production", "synthetic"}
# In synthetic mode only the base server is permitted. Refuse known
# integration credentials, endpoints and grant policies even if unused.
_FORBIDDEN_PREFIXES = ("MSC_CONNECTOR_", "MSC_INGEST_", "MSC_REMOTE_",
                       "MSC_PROJECT_NAMESPACE_", "MSC_MASTER_STATE_EXPORT_",
                       "MSC_MASTER_RECONSTRUCTION_", "MSC_MASTER_LAB_", "MSC_MASTER_REASONING_", "MSC_MASTER_CONFLICT_REVIEW_", "MASTER_INGEST_",
                       "MASTER_SANDBOX_", "MASTER_UPDATE_")
_FORBIDDEN_KEYS = {"MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", "MSC_REQUIRE_PERSON_AUTH",
                   "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GITHUB_TOKEN",
                   "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"}


def _root(value):
    path = Path(value).absolute()
    resolved = path.resolve()
    if path != resolved:
        raise OwnershipError("environment_root_alias")
    if resolved == Path(resolved.anchor):
        raise OwnershipError("environment_root_too_broad")
    if resolved.exists() and not resolved.is_dir():
        raise OwnershipError("environment_root_not_directory")
    return resolved


def _overlap(a, b):
    return a == b or a in b.parents or b in a.parents


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate_environment_marker_key")
        value[key] = item
    return value


def read_marker(root):
    path = root / MARKER
    if path.is_symlink():
        raise OwnershipError("environment_marker_alias")
    if not path.exists():
        return None
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024:
            raise ValueError()
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024:
                raise ValueError()
            raw = stream.read(1025)
        value = json.loads(raw, object_pairs_hook=_unique_object)
        if (type(value) is not dict or set(value) != {"schema","environment","root_id"}
                or value["schema"] != SCHEMA or value["environment"] not in _MODES
                or type(value["root_id"]) is not str
                or uuid.UUID(hex=value["root_id"]).hex != value["root_id"]):
            raise ValueError()
        return value
    except (OSError, ValueError, TypeError, UnicodeError):
        raise OwnershipError("invalid_environment_marker") from None


def _check_markers(root, mode):
    marker = read_marker(root)
    if marker is not None and marker["environment"] != mode:
        raise OwnershipError("environment_root_identity_mismatch")
    for ancestor in root.parents:
        if read_marker(ancestor) is not None:
            raise OwnershipError("nested_environment_root")
    return marker


def preflight(config, repository_root, *, environ=None):
    env = os.environ if environ is None else environ
    values = config.values
    mode = values["MSC_MASTER_ENVIRONMENT"]
    if mode not in _MODES:
        # Lab runtime is deliberately not implemented by these scripts.
        raise OwnershipError("unsupported_master_environment")
    root = _root(values["MASTER_DATA_DIR"])
    production = values["MSC_MASTER_PRODUCTION_ROOT"]
    lab = values["MSC_MASTER_LAB_ROOT"]
    if lab and _overlap(root, _root(lab)):
        raise OwnershipError("lab_root_overlap")
    if mode == "production":
        if production and root != _root(production):
            raise OwnershipError("production_root_mismatch")
    else:
        if config.entrypoint != "server":
            raise OwnershipError("synthetic_integrated_runtime_disabled")
        if config.sources["MASTER_DATA_DIR"] != "environment" or not production:
            raise OwnershipError("synthetic_explicit_roots_required")
        if _overlap(root, _root(production)):
            raise OwnershipError("synthetic_production_root_overlap")
        if _overlap(root, _root(Path(repository_root).resolve() / ".master-runtime")):
            raise OwnershipError("synthetic_legacy_root_overlap")
        if values["MASTER_HOST"] != "127.0.0.1":
            raise OwnershipError("synthetic_loopback_required")
        if any(value and key != "MSC_MASTER_LAB_ROOT" and (key in _FORBIDDEN_KEYS or key.startswith(_FORBIDDEN_PREFIXES))
               for key,value in env.items()):
            raise OwnershipError("synthetic_integration_configuration_present")
    marker = _check_markers(root, mode)
    if mode == "synthetic" and marker is None and root.exists():
        if any(child.name != LOCK_NAME for child in root.iterdir()):
            raise OwnershipError("synthetic_unmarked_root_not_empty")
    return root


def bind_root(root, mode):
    """Caller must hold RuntimeLease. Never relabel or delete an existing root."""
    if mode not in _MODES:
        raise OwnershipError("unsupported_master_environment")
    marker = _check_markers(root, mode)
    if marker is not None:
        return marker
    if mode == "synthetic" and any(child.name != LOCK_NAME for child in root.iterdir()):
        raise OwnershipError("synthetic_unmarked_root_not_empty")
    marker = {"schema":SCHEMA,"environment":mode,"root_id":uuid.uuid4().hex}
    raw = json.dumps(marker,sort_keys=True,separators=(",",":")).encode("ascii")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_BINARY",0)
    try:
        fd = os.open(root / MARKER, flags, 0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name != "nt":
            fd = os.open(root, os.O_RDONLY | getattr(os,"O_DIRECTORY",0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    except OSError:
        # A partial marker is deliberately not cleaned up or overwritten.
        raise OwnershipError("environment_marker_write_failed") from None
    return marker


def check_import_root(root, repository_root):
    """Keep legacy production-style fixture imports compatible, but never
    let an unmanaged import write a marked synthetic or declared Lab root."""
    if os.environ.get("MSC_MASTER_ENVIRONMENT","production") != "production":
        raise OwnershipError("nonproduction_requires_managed_entrypoint")
    resolved = root.resolve()
    marker = _check_markers(resolved,"production")
    lab = os.environ.get("MSC_MASTER_LAB_ROOT","")
    if lab and _overlap(resolved,_root(lab)):
        raise OwnershipError("lab_root_overlap")
    production = os.environ.get("MSC_MASTER_PRODUCTION_ROOT","")
    if production and resolved != _root(production):
        raise OwnershipError("production_root_mismatch")
    return marker
