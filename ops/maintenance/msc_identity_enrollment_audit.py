"""Owner-authorized, read-only aggregate integrity audit of enrollment tables."""
import argparse
import json
import sqlite3
from pathlib import Path


def audit(c):
    names={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "identity_enrollment" not in names:
        return {"available":False,"reason":"enrollment_schema_missing"}
    checks={
        "orphan_sources":"""SELECT COUNT(*) FROM identity_enrollment_source s LEFT JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE e.identity_id IS NULL""",
        "source_scope_mismatch":"""SELECT COUNT(*) FROM identity_enrollment_source s JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE e.project<>s.project OR e.principal<>s.principal""",
        "orphan_associations":"""SELECT COUNT(*) FROM identity_enrollment_subject s LEFT JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE e.identity_id IS NULL""",
        "active_ineligible_associations":"""SELECT COUNT(*) FROM identity_enrollment_subject s JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE s.state='active' AND (e.state<>'confirmed' OR e.kind<>'person' OR e.project<>s.project OR e.principal<>s.principal OR s.source_consent_digest IS NULL)""",
        "duplicate_active_subject_groups":"""SELECT COUNT(*) FROM (SELECT project,source_id,reference_digest FROM identity_enrollment_subject WHERE role='subject' AND state='active' GROUP BY project,source_id,reference_digest HAVING COUNT(*)>1)""",
        "duplicate_event_groups":"""SELECT COUNT(*) FROM (SELECT identity_id,revision,event_code FROM identity_enrollment_event GROUP BY identity_id,revision,event_code HAVING COUNT(*)>1)""",
        "unbound_legacy_enrollments":"""SELECT COUNT(*) FROM identity_enrollment WHERE subject_key IS NULL""",
        "active_without_source":"""SELECT COUNT(*) FROM identity_enrollment e WHERE e.state IN ('candidate','confirmed') AND NOT EXISTS(SELECT 1 FROM identity_enrollment_source s WHERE s.identity_id=e.identity_id)""",
        "deleted_with_label":"""SELECT COUNT(*) FROM identity_enrollment WHERE state='deleted' AND (display_label IS NOT NULL OR normalized_label IS NOT NULL OR existing_person_id IS NOT NULL)"""
    }
    findings={k:c.execute(sql).fetchone()[0] for k,sql in checks.items()}
    return {"schema":"MSC-IDENTITY-ENROLLMENT-INTEGRITY-1.0","available":True,"findings":findings,
        "integrity_ok":c.execute("PRAGMA quick_check").fetchone()[0]=="ok",
        "foreign_key_violations":sum(1 for _ in c.execute("PRAGMA foreign_key_check")),
        "legacy_people_count":c.execute("SELECT COUNT(*) FROM people").fetchone()[0],
        "legacy_consent_certified":False,"writes_performed":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database",type=Path)
    args=p.parse_args()
    with sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro",uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        print(json.dumps(audit(conn),indent=2,sort_keys=True))
