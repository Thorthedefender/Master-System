"""PR37-047: bounded offline comparison of isolated master.db boot snapshots.

No restoration of live stores, no HTTP exposure and no raw row/digest output.
Only explicit bootstrap-dynamic fields are omitted. A held comparison is
never equality. Use on quiesced, owner-authorized isolated copies only.
"""
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType
import sqlite3

from services.system.msc_master_ownership import owned_path, OwnershipError
from services.system.msc_master_startup_migrations import _STEPS, _table_name

SCHEMA="MSC-MASTER-CONVERGENCE-1.0"
MAX_ROWS_PER_TABLE=2000
MAX_BYTES=4*1024*1024
MAX_VM_CALLBACKS=10000
EXCLUSIONS=MappingProxyType({
    "master_lifecycle":("generation",),
    "master_lifecycle_journal":("all_rows",),
    "master_startup_migration":("applied_ms",),
    "sqlite_sequence":("all_rows",),
})


def _exclusions_report():
    return {table:list(columns) for table,columns in EXCLUSIONS.items()}

_TABLES=frozenset({"master_startup_migration"} | {
    _table_name(statement) for step in _STEPS for statement in step.statements})


class ConvergenceHeld(ValueError):
    pass


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")


def _value(value):
    # Type tags prevent bool/int or int/float equality from hiding drift.
    if value is None:
        return ["null"]
    if type(value) is bytes:
        return ["blob",value.hex()]
    if type(value) is int:
        return ["integer",value]
    if type(value) is float and math.isfinite(value):
        return ["real",value.hex()]
    if type(value) is str:
        return ["text",value]
    raise ConvergenceHeld("unsupported_persisted_value")


def _snapshot(root):
    path=owned_path(Path(root),"server","master.db")
    budget=MAX_BYTES
    callbacks=0
    def progress():
        nonlocal callbacks
        callbacks+=1
        return int(callbacks>MAX_VM_CALLBACKS)
    def charge(value):
        nonlocal budget
        raw=_json(value)
        budget-=len(raw)
        if budget<0:
            raise ConvergenceHeld("snapshot_byte_budget")
        return raw
    result={}
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.5)) as con:
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,MAX_BYTES)
        con.set_progress_handler(progress,1000)
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        schema=con.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name LIMIT 512").fetchall()
        if len(schema)>=512:
            raise ConvergenceHeld("snapshot_schema_budget")
        tables={name for kind,name,_,_ in schema if kind=="table"}
        base_tables={_table_name(statement) for step in _STEPS if step.migration_id=="master.base.v1" for statement in step.statements}
        if not (base_tables|{"master_startup_migration","master_lifecycle","master_lifecycle_journal"})<=tables:
            raise ConvergenceHeld("bootstrap_schema_missing")
        if tables-(_TABLES|{"sqlite_sequence"}):
            raise ConvergenceHeld("unmapped_table")
        if any(kind in {"trigger","view"} for kind,_,_,_ in schema):
            raise ConvergenceHeld("unmapped_schema_object")
        result["schema"]=hashlib.sha256(charge(schema)).digest()
        for table in sorted(tables):
            if EXCLUSIONS.get(table)==("all_rows",):
                continue
            columns=[row[1] for row in con.execute('PRAGMA table_info("'+table+'")')]
            excluded=EXCLUSIONS.get(table,[])
            if not set(excluded)<=set(columns):
                raise ConvergenceHeld("snapshot_exclusion_drift")
            selected=[name for name in columns if name not in excluded]
            if not selected:
                raise ConvergenceHeld("empty_snapshot_projection")
            projection=",".join('"'+name.replace('"','""')+'"' for name in selected)
            rows=[]
            cursor=con.execute('SELECT '+projection+' FROM "'+table+'" LIMIT ?', (MAX_ROWS_PER_TABLE+1,))
            for index,row in enumerate(cursor):
                if index>=MAX_ROWS_PER_TABLE:
                    raise ConvergenceHeld("snapshot_row_budget")
                rows.append(charge([_value(value) for value in row]))
            digest=hashlib.sha256()
            digest.update(charge(selected))
            for row in sorted(rows):
                digest.update(len(row).to_bytes(8,"big"))
                digest.update(row)
            result[table]=digest.digest()
    return result


def compare_isolated_boots(left,right):
    """Compare two distinct quiesced copies. Never creates or modifies either."""
    left,right=Path(left).absolute(),Path(right).absolute()
    if left!=left.resolve() or right!=right.resolve():
        raise ValueError("aliased_isolated_root")
    if left==right or left in right.parents or right in left.parents:
        raise ValueError("isolated_roots_required")
    try:
        a,b=_snapshot(left),_snapshot(right)
    except ConvergenceHeld as exc:
        return {"schema":SCHEMA,"status":"held","equivalent":False,"reason":str(exc),
                "differences":[],"excluded":_exclusions_report(),"complete_system_verified":False}
    except (OSError,sqlite3.Error,OwnershipError,ValueError,RuntimeError,UnicodeError):
        return {"schema":SCHEMA,"status":"held","equivalent":False,"reason":"snapshot_unavailable",
                "differences":[],"excluded":_exclusions_report(),"complete_system_verified":False}
    differences=sorted(key for key in a.keys()|b.keys() if a.get(key)!=b.get(key))
    return {"schema":SCHEMA,"status":"different" if differences else "equivalent_projection",
            "equivalent":not differences,"differences":differences,
            "compared_objects":len(a.keys()|b.keys()),"excluded":_exclusions_report(),
            "scope":"master.db_only","complete_system_verified":False,
            "live_host_verified":False,"restoration_performed":False,"grants_authority":False}
