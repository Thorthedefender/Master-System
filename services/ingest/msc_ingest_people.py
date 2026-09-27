from __future__ import annotations

from typing import Any


def routing_snapshot(store: Any, *, limit: int = 5000) -> dict[str, Any]:
    """Return routing metadata grouped by effective person reference.

    This is an inventory view only. It never opens a person database and never
    reads staged artifact contents.
    """
    limit = max(1, min(int(limit), 10000))
    with store.connect() as c:
        total_artifacts = int(
            c.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0]
        )
        rows = c.execute(
            """
            SELECT
                a.*,
                j.source_name,
                j.source_project,
                d.action AS decision_action,
                d.route AS decision_route,
                d.person_ref AS decision_person_ref,
                d.created_at AS decision_at
            FROM artifacts a
            JOIN jobs j ON j.id = a.job_id
            LEFT JOIN artifact_decisions d
              ON d.seq = (
                SELECT MAX(d2.seq)
                FROM artifact_decisions d2
                WHERE d2.artifact_id = a.id
              )
            ORDER BY a.updated_at DESC, a.id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    groups: dict[str, dict[str, Any]] = {}
    total_review = 0
    unassigned = 0

    for row in rows:
        raw = dict(row)
        has_decision = raw.get("decision_action") is not None
        effective_person = raw.get("decision_person_ref") if has_decision else raw.get("person_ref")
        effective_route = raw.get("decision_route") or raw.get("proposed_route")
        key = str(effective_person).strip() if effective_person else "unassigned"
        if key == "unassigned":
            unassigned += 1

        needs_review = raw.get("status") == "STAGED" and raw.get("disposition") in {
            "REVIEW_REQUIRED",
            "QUARANTINE",
        }
        if needs_review:
            total_review += 1

        group = groups.setdefault(
            key,
            {
                "person_ref": None if key == "unassigned" else key,
                "label": "Unassigned" if key == "unassigned" else key,
                "artifact_count": 0,
                "job_ids": set(),
                "domains": {},
                "statuses": {},
                "review_required": 0,
                "approved": 0,
                "rejected": 0,
                "routes": [],
                "latest_at": None,
            },
        )
        group["artifact_count"] += 1
        group["job_ids"].add(raw["job_id"])
        domain = raw.get("domain") or "unclassified"
        group["domains"][domain] = group["domains"].get(domain, 0) + 1
        status = raw.get("status") or "UNKNOWN"
        group["statuses"][status] = group["statuses"].get(status, 0) + 1
        if needs_review:
            group["review_required"] += 1
        if status == "APPROVED":
            group["approved"] += 1
        if status == "REJECTED":
            group["rejected"] += 1

        updated = raw.get("updated_at") or raw.get("decision_at") or raw.get("created_at")
        if updated and (not group["latest_at"] or str(updated) > str(group["latest_at"])):
            group["latest_at"] = updated

        if len(group["routes"]) < 100:
            group["routes"].append(
                {
                    "artifact_id": raw["id"],
                    "job_id": raw["job_id"],
                    "source_name": raw.get("source_name"),
                    "source_project": raw.get("source_project"),
                    "relative_path": raw.get("relative_path"),
                    "domain": domain,
                    "artifact_type": raw.get("artifact_type"),
                    "status": status,
                    "disposition": raw.get("disposition"),
                    "effective_route": effective_route,
                    "classification_person_ref": raw.get("person_ref"),
                    "effective_person_ref": effective_person,
                    "confidence": raw.get("confidence"),
                    "needs_review": needs_review,
                    "updated_at": updated,
                }
            )

    people = []
    for group in groups.values():
        group["job_count"] = len(group.pop("job_ids"))
        people.append(group)
    people.sort(key=lambda x: (x["person_ref"] is None, -x["review_required"], str(x["label"]).lower()))

    return {
        "ok": True,
        "mode": "ROUTING_METADATA_ONLY",
        "authoritative_writes": False,
        "summary": {
            "people_known": sum(1 for x in people if x["person_ref"] is not None),
            "artifacts_total": total_artifacts,
            "artifacts_returned": len(rows),
            "inventory_truncated": total_artifacts > len(rows),
            "unassigned_artifacts": unassigned,
            "review_required": total_review,
        },
        "artifact_ids": [
            str(row["id"])
            for row in rows
            if str(row["id"] or "").strip()
        ],
        "people": people,
    }
