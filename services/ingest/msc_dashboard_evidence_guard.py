"""CAP-249 / RC7: declared dashboard presentation is never source evidence.

Inspect structured provenance, not ordinary message text. This cannot
authenticate an unlabeled or falsely relabeled external artifact.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

ERROR = "MSC-RC-DASHBOARD-EVIDENCE-249"
SCHEMA = "MSC-DASHBOARD-EVIDENCE-GUARD-1.0"
_FIELDS = frozenset({
    "schema", "artifact_class", "artifact_kind", "source_kind", "source_type",
    "source_ref", "source_origin", "content_origin", "event_origin",
    "declared_source_tier", "source_tier", "source_role", "replay_role",
    "output_kind", "relative_path", "reference_path", "canonical_reference_path",
    "source_path", "artifact_path", "linked_screenshot_names",
    "linked_screenshot_archive_refs",
})
_MARKERS = frozenset({"dashboard_output", "is_dashboard_output",
                      "dashboard_presentation", "dashboard_evidence_prohibited"})


def _dashboard_identity(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    tokens = set(re.findall(r"[a-z0-9]+", text.casefold()))
    return bool(tokens & {"dashboard", "dashboardoutput", "dashboardreport",
                          "dashboardrender", "dashboardpresentation"})


def dashboard_provenance(*, source_kind: Any = None, source_ref: Any = None,
                         artifact_class: Any = None, content_origin: Any = None,
                         declared_source_tier: Any = None,
                         provenance: Any = None) -> bool:
    if any(_dashboard_identity(v) for v in (source_kind, source_ref, artifact_class,
                                           content_origin, declared_source_tier)):
        return True
    stack = [provenance]
    seen: set[int] = set()
    while stack:
        item = stack.pop()
        if isinstance(item, (Mapping, list, tuple)):
            ident = id(item)
            if ident in seen:
                continue
            seen.add(ident)
        if isinstance(item, Mapping):
            for key, value in item.items():
                if key in _MARKERS and value is True:
                    return True
                if key in _FIELDS:
                    values = value if isinstance(value, (list, tuple)) else [value]
                    if any(_dashboard_identity(v) for v in values):
                        return True
                if isinstance(value, (Mapping, list, tuple)):
                    stack.append(value)
        elif isinstance(item, (list, tuple)):
            stack.extend(v for v in item if isinstance(v, (Mapping, list, tuple)))
    return False


def require_non_dashboard_evidence(**kwargs: Any) -> None:
    if dashboard_provenance(**kwargs):
        raise ValueError(ERROR + ": dashboard presentation cannot become evidence")
