"""Crash-visible staging operations. No cleanup outside owned temporary paths."""
import os
import uuid
from pathlib import Path

SCHEMA = "MSC-INGEST-STAGING-OPERATION-1.0"


def install_staging_journal(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS ingest_staging_operation(
        operation_id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        work_path TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
        target_path TEXT, sha256 TEXT, size_bytes INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | getattr(os,"O_DIRECTORY",0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def new_work(store, job_id, job_root):
    operation = "stg_" + uuid.uuid4().hex
    root = Path(job_root)/".work"
    root.mkdir(parents=True,exist_ok=True)
    work = root/(operation+".partial")
    with store.connect() as conn:
        conn.execute("INSERT INTO ingest_staging_operation(operation_id,job_id,work_path,state) VALUES(?,?,?,'writing')",
                     (operation,job_id,str(work)))
    return work


def mark_work_verified(store, work, digest, size):
    with store.connect() as conn:
        changed=conn.execute("""UPDATE ingest_staging_operation SET state='verified',sha256=?,size_bytes=?,updated_at=CURRENT_TIMESTAMP
            WHERE work_path=? AND state='writing'""",(digest,size,str(work))).rowcount
        if changed!=1:
            raise ValueError("staging_operation_not_writing")


def publish_work(store, work, target, *, digest, size, root, verify):
    """Record intent before rename. An orphan published target is never auto-deleted."""
    verify(work,digest,expected_size=size,root=root)
    target=Path(target)
    target.resolve().relative_to(Path(root).resolve())
    if target.is_symlink():
        raise ValueError("unsafe staging target")
    with store.connect() as conn:
        changed=conn.execute("""UPDATE ingest_staging_operation SET state='publishing',target_path=?,updated_at=CURRENT_TIMESTAMP
            WHERE work_path=? AND state='verified' AND sha256=? AND size_bytes=?""",
            (str(target),str(work),digest,size)).rowcount
        if changed!=1:
            raise ValueError("staging_operation_not_verified")
    os.replace(work,target)
    fsync_dir(target.parent)
    fsync_dir(Path(work).parent)
    verify(target,digest,expected_size=size,root=root)
    with store.connect() as conn:
        conn.execute("UPDATE ingest_staging_operation SET state='published',updated_at=CURRENT_TIMESTAMP WHERE work_path=? AND state='publishing'",(str(work),))


def discard_work(store, work):
    Path(work).unlink(missing_ok=True)
    with store.connect() as conn:
        conn.execute("UPDATE ingest_staging_operation SET state='discarded',updated_at=CURRENT_TIMESTAMP WHERE work_path=? AND state IN ('writing','verified')",(str(work),))


def cleanup_owned_work(store, job_id, job_root, *, limit=100):
    """Call under exclusive intake lock. Never unlink targets, originals or unknown files."""
    limit=max(1,min(int(limit),100))
    root=(Path(job_root)/".work").resolve()
    result={"removed":0,"absent":0,"unsafe":0,"published_preserved":0}
    with store.connect() as conn:
        rows=conn.execute("""SELECT operation_id,work_path,state,target_path FROM ingest_staging_operation
            WHERE job_id=? AND state IN ('writing','verified','publishing','published')
            ORDER BY operation_id LIMIT ?""",(job_id,limit)).fetchall()
        for operation, raw, state, target in rows:
            path=Path(raw)
            if state=="published" or (state=="publishing" and target and Path(target).exists()):
                result["published_preserved"]+=1
                continue
            if path.is_symlink() or path.resolve().parent!=root or path.name!=operation+".partial":
                result["unsafe"]+=1
                continue
            if path.exists():
                if not path.is_file():
                    result["unsafe"]+=1
                    continue
                path.unlink()
                result["removed"]+=1
            else:
                result["absent"]+=1
            conn.execute("UPDATE ingest_staging_operation SET state='discarded',updated_at=CURRENT_TIMESTAMP WHERE operation_id=?",(operation,))
    return result
