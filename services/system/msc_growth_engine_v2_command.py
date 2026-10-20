"""CAP-001 exact Growth Engine V2 command, using native MSC runtime.

This interface intentionally does not recognize any morning/EOD alias.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from services.system.msc_growth_engine_native_run import (
    CANONICAL_COMMAND, EXPLICIT_MODE, execute_native_growth_run,
)

SCHEMA = "MSC-GROWTH-ENGINE-V2-COMMAND-1.0"
COMMAND = CANONICAL_COMMAND
MODE = EXPLICIT_MODE


def execute_growth_engine_v2_command(
    *, command: str, relation_id: str, runtime: Any,
    operator_acknowledged: bool = False, now: datetime | None = None,
) -> dict[str, Any]:
    """Preserve CAP-001's exact phrase and delegate to the same native path."""
    if not isinstance(command, str) or command.strip() != COMMAND:
        raise ValueError("unsupported Growth Engine V2 command")
    return execute_native_growth_run(
        source_capability="CAP-001",
        invocation_phrase=COMMAND,
        relation_id=relation_id,
        runtime=runtime,
        operator_acknowledged=operator_acknowledged,
        now=now,
    )
