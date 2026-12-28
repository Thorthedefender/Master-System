"""Master process ownership and canonical SQLite path inventory (PR37-001).

Only the four supported script entrypoints claim the process lease. Imported
modules and isolated unit fixtures do not acquire a deployment lease. This
is a cooperative local-filesystem fence, not a distributed lock or a grant.
The separate ingest, receipt sandbox and connector own their own storage.
"""
from __future__ import annotations

import os
import re
import stat
from collections.abc import Mapping
from types import MappingProxyType
from pathlib import Path
from typing import BinaryIO

SCHEMA = "MSC-MASTER-OWNERSHIP-1.0"
# Each file has one owning layer. Multiple engines may intentionally use the
# same owner (e.g. decision evidence + uncertainty extension).
STORES = MappingProxyType({
    "server": ("master.db",),
    "server_integrated": (
        "cognitive-fabric.sqlite3", "logic-fabric.sqlite3",
        "memory-fabric.sqlite3", "world-model.sqlite3", "cognitive-cycles.sqlite3",
    ),
    "server_attention_integrated": (
        "attention-fabric.sqlite3", "curiosity-fabric.sqlite3",
        "conflict-resolution.sqlite3", "decision-evidence.sqlite3",
        "homeostasis-resource.sqlite3", "skill-selection.sqlite3",
    ),
    "server_runtime": (
        "human-identity.sqlite3", "learning-fabric.sqlite3", "medical-node.sqlite3",
        "generation-jobs.sqlite3", "migration-plans.sqlite3", "ingest-projections.sqlite3",
        "system-registry.sqlite3", "repair-pending-live-validation.sqlite3",
        "repair-migration-freeze-defects.sqlite3", "financial-node.sqlite3",
        "calendar-node.sqlite3", "relational-calibration.sqlite3", "projects.sqlite3",
    ),
})
ENTRYPOINTS = tuple(STORES)
LOCK_NAME = ".msc-master-runtime.lock"


class OwnershipError(RuntimeError):
    """Startup must not proceed when ownership is ambiguous."""


_OWNER_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_STORE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,119}\.(?:db|sqlite3)\Z")
_RESERVED_STEMS = frozenset({"con","prn","aux","nul"}
                            | {f"com{i}" for i in range(1,10)}
                            | {f"lpt{i}" for i in range(1,10)})


def validate_inventory(stores=None):
    inventory = STORES if stores is None else stores
    if not isinstance(inventory, Mapping) or not 1 <= len(inventory) <= 64:
        raise OwnershipError("invalid_store_inventory")
    if stores is None and tuple(inventory) != ENTRYPOINTS:
        raise OwnershipError("invalid_native_owner_layers")
    owners = {}
    for owner, files in inventory.items():
        if (type(owner) is not str or not _OWNER_NAME.fullmatch(owner)
                or type(files) not in (list, tuple) or not 1 <= len(files) <= 64):
            raise OwnershipError("invalid_store_owner_group")
        for filename in files:
            # One portable plain SQLite basename, no special devices or
            # ambiguous spelling. The fixed native manifest is immutable.
            if (type(filename) is not str or not _STORE_NAME.fullmatch(filename)
                    or filename.split(".",1)[0].casefold() in _RESERVED_STEMS):
                raise OwnershipError("invalid_store_name")
            key = filename.casefold()
            if key in owners:
                raise OwnershipError("duplicate_store_owner")
            owners[key] = owner
    return owners


def state_root(repository_root: Path) -> Path:
    from services.system.msc_master_config import startup_value, startup_snapshot
    from services.system.msc_master_environment import check_import_root
    root = Path(startup_value("MASTER_DATA_DIR", lambda: os.environ.get("MASTER_DATA_DIR", str(repository_root / ".master-runtime"))))
    if startup_snapshot()[0] is None:
        check_import_root(root, repository_root)
    return root.resolve()


def owned_path(root: Path, owner: str, filename: str) -> Path:
    owners = validate_inventory()
    if filename not in STORES.get(owner, ()) or owners.get(filename.casefold()) != owner:
        raise OwnershipError("unknown_or_conflicting_store_owner")
    root = root.resolve()
    path = root / filename
    # Existing symlink or hardlink aliases can silently bind two stores to one
    # file (or escape the state volume). Fail before opening a database.
    if path.is_symlink() or path.resolve() != path:
        raise OwnershipError("aliased_store_path")
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise OwnershipError("aliased_or_nonregular_store")
    return path


def inventory_for(entrypoint: str, root: Path) -> dict:
    if entrypoint not in ENTRYPOINTS:
        raise OwnershipError("unknown_entrypoint")
    # Validate all declared owners, including inactive layers, before the
    # first path observation. This is not a runtime lease or grant.
    validate_inventory()
    active = ENTRYPOINTS[:ENTRYPOINTS.index(entrypoint) + 1]
    rows = []
    for owner in active:
        for filename in STORES[owner]:
            owned_path(root, owner, filename)
            rows.append({"owner": owner, "store": filename})
    return {
        "schema": SCHEMA, "entrypoint": entrypoint, "stores": rows,
        "external_storage_owners": ["msc-ingest-node", "msc-receipt-sandbox", "msc-secure-connector"],
        "shared_extensions": [{"store": "decision-evidence.sqlite3", "extension": "UncertaintyPreservationStore"}]
        if entrypoint == "server_runtime" else [],
        "inventory_is_live_health": False, "grants_authority": False,
    }


class RuntimeLease:
    """Hold a nonblocking OS lock until process shutdown. Never unlink it."""
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.handle: BinaryIO | None = None

    def acquire(self):
        if self.handle is not None:
            raise OwnershipError("lease_already_acquired")
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / LOCK_NAME
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        if path.is_symlink():
            raise OwnershipError("aliased_runtime_lock")
        fd = os.open(path, flags, 0o600)
        handle = os.fdopen(fd, "r+b", buffering=0)
        try:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OwnershipError("invalid_runtime_lock")
            if os.name == "nt":
                import msvcrt
                # Windows byte-range locks may extend beyond EOF.
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            raise OwnershipError("master_state_already_owned_or_lock_unavailable") from exc
        except BaseException:
            handle.close()
            raise
        self.handle = handle
        return self

    def close(self):
        handle, self.handle = self.handle, None
        if handle is not None:
            handle.close()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *_):
        self.close()


_PROCESS_LEASE: RuntimeLease | None = None


def claim_entrypoint(entrypoint: str, repository_root: Path) -> None:
    """Call before importing a lower layer that initializes writable stores."""
    global _PROCESS_LEASE
    if _PROCESS_LEASE is not None:
        raise OwnershipError("duplicate_master_entrypoint")
    from services.system.msc_master_config import parse_master_config, bind_startup_config
    from services.system.msc_master_environment import preflight, bind_root
    config = parse_master_config(entrypoint, repository_root)
    root = preflight(config, repository_root)
    lease = RuntimeLease(root).acquire()
    try:
        inventory_for(entrypoint, root)
        bind_root(root, config.values["MSC_MASTER_ENVIRONMENT"])
        bind_startup_config(config)
    except BaseException:
        lease.close()
        raise
    _PROCESS_LEASE = lease
