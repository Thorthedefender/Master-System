"""Conservative local disk admission estimate for registered additive migrations.

This is a bounded engineering reserve, not a physical allocation guarantee.
No space is reserved or written by the observation. Other applications,
quotas, backing stores and later growth can still change capacity.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import stat

SCHEMA="MSC-MIGRATION-DISK-ADMISSION-1.0"
RESERVE_BYTES=32*1024*1024
MIN_WRITE_ESTIMATE=4*1024*1024
FIXED_OVERHEAD=1024*1024


def _file_bytes(path):
    try:
        info=path.lstat()
    except FileNotFoundError:
        return 0
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
        raise ValueError("invalid_migration_storage_object")
    return info.st_size


def observe(path):
    """Read actual available space and main/sidecar sizes for fixed DB path."""
    base={"schema":SCHEMA,"status":"held","required_reserve_bytes":RESERVE_BYTES,
          "estimated_pending_write_bytes":None,"observed_available_bytes":None,
          "existing_store_bytes":None,"observed_sidecar_bytes":None,
          "required_available_bytes":None,"space_reserved":False,
          "physical_capacity_guaranteed":False,"live_host_verified":False}
    try:
        path=Path(path)
        if path.name!="master.db":
            raise ValueError("invalid_migration_store")
        main=_file_bytes(path)
        sidecar=sum(_file_bytes(Path(str(path)+suffix)) for suffix in ("-wal","-journal","-shm"))
        free=shutil.disk_usage(path.parent).free
        if type(free) is not int or free<0:
            raise ValueError("invalid_available_capacity")
        # Static additive schema work: allow a duplicate of the existing
        # retained store/sidecar footprint plus another such footprint for
        # journal/temp growth and fixed overhead, separate from reserve.
        estimate=max(MIN_WRITE_ESTIMATE,2*(main+sidecar)+FIXED_OVERHEAD)
        required=RESERVE_BYTES+estimate
        return {**base,"status":"admitted" if free>=required else "held",
                "reason":None if free>=required else "disk_reserve_insufficient",
                "estimated_pending_write_bytes":estimate,"observed_available_bytes":free,
                "existing_store_bytes":main,"observed_sidecar_bytes":sidecar,
                "required_available_bytes":required}
    except (OSError,ValueError,TypeError):
        return {**base,"reason":"disk_capacity_observation_unavailable"}
