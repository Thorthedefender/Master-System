"""Offline, metadata-only inventory of a separately selected legacy store.

No initialization, record projection, aliases, names, or migration writes.
Counts are bounded observations, not proof of consent or identity linkage.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import hashlib
import json
import re

TABLES = {
    "people": ("person_id", "status"),
    "person_aliases": ("alias_id", "person_id"),
    "person_mentions": ("mention_id", "status", "resolved_person_id"),
    "assertions": ("assertion_id", "person_id"),
    "relationships": ("relationship_id", "source_person_id", "target_person_id"),
    "identity_enrollment": ("identity_id", "existing_person_id", "state"),
}

def inspect_legacy_schema(path: Path, *, row_limit: int = 1000,
                          expected_metadata_review_sha256: str | None = None) -> dict:
    """Inspect only a bounded set of fixed historical table shapes/counts."""
    if type(row_limit) is not int or not 1 <= row_limit <= 10000:
        raise ValueError("invalid_inventory_bound")
    if expected_metadata_review_sha256 is not None and (
            type(expected_metadata_review_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}",expected_metadata_review_sha256)):
        raise ValueError("invalid_inventory_review_digest")
    result={"status":"held","read_only":True,"migration_permitted":False,
            "legacy_access_permitted":False,"identity_matching_performed":False,
            "record_contents_verified":False,"tables":{}}
    path=Path(path)
    if not path.is_file() or path.is_symlink():
        return {**result,"reason":"store_unavailable"}
    shapes=[]
    try:
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=.5)) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("PRAGMA trusted_schema=OFF")
            c.execute("BEGIN")
            for table,required in TABLES.items():
                # The catalog type alone does not distinguish ordinary
                # tables from virtual or shadow tables. Require ordinary main
                # tables before looking at any columns or counting rows.
                row=c.execute(f"PRAGMA main.table_list({table})").fetchone()
                if row is None or row[0]!="main" or row[1]!=table or row[2]!="table":
                    result["tables"][table]={"status":"missing_or_non_table"}
                    continue
                if row[3]>128:
                    result["tables"][table]={"status":"shape_not_recognized"}
                    continue
                columns=c.execute(f"PRAGMA main.table_xinfo({table})").fetchall()
                if len(columns)!=row[3]:
                    result["tables"][table]={"status":"shape_not_recognized"}
                    continue
                # Pin bounded shape metadata, not default expressions, SQL
                # text or record contents. Generated/hidden columns cannot
                # satisfy a required ordinary column.
                shape=[(r[0],r[1],r[2],r[3],r[5],r[6]) for r in columns]
                if any(len(str(v))>256 for col in shape for v in col):
                    result["tables"][table]={"status":"shape_not_recognized"}
                    continue
                shapes.append([table,row[4],row[5],shape])
                fields={r[1] for r in columns if r[6]==0}
                if not set(required)<=fields:
                    result["tables"][table]={"status":"shape_not_recognized"}
                    continue
                count=c.execute(f"SELECT count(*) FROM (SELECT 1 FROM {table} LIMIT ?)",
                                (row_limit+1,)).fetchone()[0]
                result["tables"][table]={"status":"observed","count":min(count,row_limit),
                    "count_complete":count<=row_limit}
    except (sqlite3.Error,OSError):
        # Do not surface SQL errors, paths or legacy content.
        return {**result,"tables":{},"reason":"inventory_unavailable"}
    result["status"]="review_required"
    result["shape_complete"]=all(x["status"]=="observed" for x in result["tables"].values())
    result["counts_complete"]=result["shape_complete"] and all(
        x.get("count_complete",False) for x in result["tables"].values())
    # A bounded observation fingerprint, not a database content identity,
    # consent attestation, or migration authorization.
    proof=hashlib.sha256(json.dumps(
        ["legacy-people-metadata-v2",row_limit,shapes,result["tables"]],
        sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    if expected_metadata_review_sha256 is not None and expected_metadata_review_sha256!=proof:
        return {"status":"held","reason":"inventory_metadata_changed","read_only":True,
                "migration_permitted":False,"legacy_access_permitted":False,
                "identity_matching_performed":False,"record_contents_verified":False,"tables":{}}
    result["metadata_review_sha256"]=proof
    result["prior_metadata_review_matches"]=expected_metadata_review_sha256 is not None
    return result
