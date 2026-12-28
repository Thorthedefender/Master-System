"""Offline, metadata-only inventory of a separately selected legacy store.

No initialization, record projection, aliases, names, or migration writes.
Counts are bounded observations, not proof of consent or identity linkage.
"""
from contextlib import closing
from pathlib import Path
import sqlite3

TABLES = {
    "people": ("person_id", "status"),
    "person_aliases": ("alias_id", "person_id"),
    "person_mentions": ("mention_id", "status", "resolved_person_id"),
    "assertions": ("assertion_id", "person_id"),
    "relationships": ("relationship_id", "source_person_id", "target_person_id"),
    "identity_enrollment": ("identity_id", "existing_person_id", "state"),
}

def inspect_legacy_schema(path: Path, *, row_limit: int = 1000) -> dict:
    """Inspect only a bounded set of fixed historical table shapes/counts."""
    if type(row_limit) is not int or not 1 <= row_limit <= 10000:
        raise ValueError("invalid_inventory_bound")
    result={"status":"held","read_only":True,"migration_permitted":False,
            "legacy_access_permitted":False,"identity_matching_performed":False,
            "tables":{}}
    path=Path(path)
    if not path.is_file() or path.is_symlink():
        return {**result,"reason":"store_unavailable"}
    try:
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=.5)) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            for table,required in TABLES.items():
                # Fixed identifiers only; disallow substitute views.
                row=c.execute("SELECT type FROM sqlite_master WHERE name=?",(table,)).fetchone()
                if row is None or row[0]!="table":
                    result["tables"][table]={"status":"missing_or_non_table"}
                    continue
                fields={r[1] for r in c.execute(f"PRAGMA table_info({table})")}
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
    return result
