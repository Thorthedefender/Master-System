"""Bounded, ordered parallelism for independent read-only migration inspection."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def available_cpu_count() -> int:
    try:
        limit = max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        limit = max(1, os.cpu_count() or 1)
    try:
        quota, period = Path('/sys/fs/cgroup/cpu.max').read_text().split()
        if quota != 'max' and int(quota) > 0 and int(period) > 0:
            limit = min(limit, max(1, int(quota) // int(period)))
    except (OSError, ValueError):
        pass
    return limit


def available_memory_bytes() -> int | None:
    limits = []
    try:
        pages = os.sysconf('SC_AVPHYS_PAGES')
        page_size = os.sysconf('SC_PAGE_SIZE')
        if pages > 0 and page_size > 0:
            limits.append(pages * page_size)
    except (AttributeError, OSError, ValueError):
        pass
    try:
        maximum = Path('/sys/fs/cgroup/memory.max').read_text().strip()
        if maximum != 'max':
            used = int(Path('/sys/fs/cgroup/memory.current').read_text())
            limits.append(max(0, int(maximum) - used))
    except (OSError, ValueError):
        pass
    return min(limits) if limits else None


def read_worker_count(setting: str, *, items: int, bytes_per_worker: int,
                      cpu_limit: int, memory_available: int | None) -> int:
    """Limit optional read concurrency; no claim of exclusive resource reservation."""
    if setting == 'auto':
        requested = max(1, cpu_limit)
    else:
        if not setting.isascii() or not setting.isdigit() or int(setting) < 1:
            raise ValueError('migration discovery workers must be auto or a positive integer')
        requested = int(setting)
    if items < 0 or bytes_per_worker < 1:
        raise ValueError('invalid read worker sizing inputs')
    memory_cap = 1 if memory_available is None else max(1, memory_available // bytes_per_worker)
    return max(1, min(requested, max(1, items), max(1, cpu_limit), memory_cap))


def ordered_read_map(function, items, *, workers: int):
    """Preserve enumeration order, propagate failures, and never retry or mutate."""
    if workers < 1:
        raise ValueError('workers must be positive')
    if workers == 1:
        return [function(item) for item in items]
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='migration-read') as pool:
        return list(pool.map(function, items))
