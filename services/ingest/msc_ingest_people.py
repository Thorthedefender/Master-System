from __future__ import annotations

from typing import Any

from msc_ingest_review import (
    artifact_type_for_domain,
    effective_domain_for_route,
    route_is_explicitly_unassigned,
    route_is_person_scoped,
)


def routing_snapshot(
    store: Any,
    *,
    limit: int = 100,
    offset: int = 0,
    person_ref: str | None = None,
) -> dict[str, Any]:
    """Return a pageable routing overlay without opening Human Identity state."""
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    requested_person = (
        str(person_ref or "").strip()
        if person_ref is not None
        else None
    )

    subject_fallback_sql = """
        (
            SELECT CASE
                WHEN COUNT(*)=1 THEN MAX(NULLIF(TRIM(ap.person_ref),''))
                ELSE NULL
            END
            FROM artifact_people ap
            WHERE ap.artifact_id=a.id
              AND ap.relationship_role='subject'
              AND NULLIF(TRIM(ap.person_ref),'') IS NOT NULL
        )
    """
    effective_person_sql = f"""
        CASE
            WHEN d.action IS NOT NULL
             AND msc_route_person_scoped(d.route)=0
            THEN NULL
            WHEN d.action IS NOT NULL
             AND (
                msc_route_unassigned(d.route)=1
                OR NULLIF(TRIM(d.person_ref),'') IS NOT NULL
             )
            THEN NULLIF(TRIM(d.person_ref),'')
            WHEN NULLIF(TRIM(a.person_ref),'') IS NOT NULL
            THEN NULLIF(TRIM(a.person_ref),'')
            ELSE {subject_fallback_sql}
        END
    """
    base_sql = f"""
        FROM artifacts a
        JOIN jobs j ON j.id = a.job_id
        LEFT JOIN artifact_decisions d
          ON d.seq = (
            SELECT MAX(d2.seq)
            FROM artifact_decisions d2
            WHERE d2.artifact_id = a.id
          )
    """
    if requested_person is None:
        filter_sql = ""
        filter_args: tuple[Any, ...] = ()
    elif requested_person:
        filter_sql = f" WHERE {effective_person_sql}=?"
        filter_args = (requested_person,)
    else:
        filter_sql = f" WHERE {effective_person_sql} IS NULL"
        filter_args = ()

    with store.connect() as c:
        c.create_function(
            "msc_route_person_scoped",
            1,
            lambda value: 1 if route_is_person_scoped(value) else 0,
        )
        c.create_function(
            "msc_route_unassigned",
            1,
            lambda value: 1
            if route_is_explicitly_unassigned(value)
            else 0,
        )
        summary_row = c.execute(
            f"""
            SELECT
                COUNT(*) AS artifacts_total,
                COUNT(DISTINCT CASE
                    WHEN {effective_person_sql} IS NOT NULL
                    THEN {effective_person_sql}
                END) AS people_known,
                SUM(CASE
                    WHEN {effective_person_sql} IS NULL THEN 1 ELSE 0
                END) AS unassigned_artifacts,
                SUM(CASE
                    WHEN a.status='STAGED'
                     AND a.disposition IN ('REVIEW_REQUIRED','QUARANTINE')
                    THEN 1 ELSE 0
                END) AS review_required
            {base_sql}
            """
        ).fetchone()
        filtered_total = int(
            c.execute(
                "SELECT COUNT(*) " + base_sql + filter_sql,
                filter_args,
            ).fetchone()[0]
        )
        rows = c.execute(
            f"""
            SELECT
                a.*,
                j.source_name,
                j.source_project,
                d.action AS decision_action,
                d.route AS decision_route,
                d.person_ref AS decision_person_ref,
                d.created_at AS decision_at,
                {effective_person_sql} AS effective_person_ref
            {base_sql}
            {filter_sql}
            ORDER BY a.updated_at DESC,a.id
            LIMIT ? OFFSET ?
            """,
            (*filter_args, limit, offset),
        ).fetchall()

    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        raw = dict(row)
        effective_person = raw.get("effective_person_ref")
        effective_route = raw.get("decision_route") or raw.get("proposed_route")
        classification_domain = raw.get("domain") or "unclassified"
        classification_artifact_type = (
            raw.get("artifact_type") or "unknown_artifact"
        )
        effective_domain = effective_domain_for_route(
            effective_route,
            classification_domain,
        )
        effective_artifact_type = artifact_type_for_domain(
            effective_domain,
            classification_artifact_type,
        )
        key = str(effective_person).strip() if effective_person else "unassigned"
        needs_review = raw.get("status") == "STAGED" and raw.get("disposition") in {
            "REVIEW_REQUIRED",
            "QUARANTINE",
        }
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
        domain = effective_domain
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
        if updated and (
            not group["latest_at"]
            or str(updated) > str(group["latest_at"])
        ):
            group["latest_at"] = updated
        group["routes"].append(
            {
                "artifact_id": raw["id"],
                "job_id": raw["job_id"],
                "source_name": raw.get("source_name"),
                "source_project": raw.get("source_project"),
                "relative_path": raw.get("relative_path"),
                "domain": effective_domain,
                "artifact_type": effective_artifact_type,
                "effective_domain": effective_domain,
                "effective_artifact_type": effective_artifact_type,
                "classification_domain": classification_domain,
                "classification_artifact_type": classification_artifact_type,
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
    people.sort(
        key=lambda x: (
            x["person_ref"] is None,
            -x["review_required"],
            str(x["label"]).lower(),
        )
    )
    next_offset = offset + len(rows)
    return {
        "ok": True,
        "schema": "MSC-INGEST-PEOPLE-ROUTING-2.0",
        "mode": "ROUTING_METADATA_ONLY",
        "authoritative_writes": False,
        "summary": {
            "people_known": int(summary_row["people_known"] or 0),
            "artifacts_total": int(summary_row["artifacts_total"] or 0),
            "unassigned_artifacts": int(
                summary_row["unassigned_artifacts"] or 0
            ),
            "review_required": int(summary_row["review_required"] or 0),
        },
        "filter": {
            "person_ref": requested_person,
        },
        "total": filtered_total,
        "offset": offset,
        "limit": limit,
        "artifacts_returned": len(rows),
        "next_offset": (
            next_offset if next_offset < filtered_total else None
        ),
        "complete": next_offset >= filtered_total,
        "artifact_ids": [
            str(row["id"])
            for row in rows
            if str(row["id"] or "").strip()
        ],
        "people": people,
    }
