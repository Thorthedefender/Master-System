"""CAP-002 morning-start FULL-RUN alias, never an implicit greeting handler.

Learning Thor CMD-002 full daily engine invocation is distinguished from CMD-003
day-observation-window opening. Short greetings/requests stay unresolved,
rather than silently executing analytics or mutating the wrong state.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from services.system.msc_growth_engine_native_run import (
    MORNING_CONTEXT_REQUIRED_PHRASES, MORNING_FULL_RUN_PHRASES,
    execute_native_growth_run, normalize_morning_command,
)

SCHEMA = "MSC-MORNING-START-ALIAS-1.0"


class MorningStartNeedsContext(ValueError):
    """Ambiguous greeting or CMD-003 day-window request: no engine run."""


def execute_morning_start_alias(
    *, command: str, relation_id: str, runtime: Any,
    operator_acknowledged: bool = False, now: datetime | None = None,
) -> dict[str, Any]:
    phrase = normalize_morning_command(command)
    if phrase in MORNING_CONTEXT_REQUIRED_PHRASES:
        raise MorningStartNeedsContext(
            "morning phrase does not independently authorize a full engine run"
        )
    if phrase not in MORNING_FULL_RUN_PHRASES:
        raise ValueError("unsupported morning-start full-run alias")
    return execute_native_growth_run(
        source_capability="CAP-002",
        invocation_phrase=phrase,
        relation_id=relation_id,
        runtime=runtime,
        operator_acknowledged=operator_acknowledged,
        now=now,
    )
