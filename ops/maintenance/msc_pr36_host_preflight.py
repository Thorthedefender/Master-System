"""Read-only host preflight and isolated backup restore drill for PR36.

No container start/stop, image pull, deployment, live DB upgrade or rollback.
Run only on an owner-authorized host; paths refer to local authorized copies.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess

from ops.maintenance.msc_pr36_legacy_efficiency_audit import audit

SCHEMA="MSC-PR36-HOST-PREFLIGHT-1.0"
IMAGE=re.compile(r"sha256:[a-f0-9]{64}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")
MAX_FILES=20


def sha256_file(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def check_sqlite(path):
    p=Path(path).resolve()
    if not p.is_file():
        return {"ok":False,"reason":"database_missing"}
    try:
        with closing(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=5)) as c:
            c.execute("PRAGMA query_only=ON")
            quick=[r[0] for r in c.execute("PRAGMA quick_check")]
            foreign=c.execute("PRAGMA foreign_key_check").fetchone()
            return {"ok":quick==["ok"] and foreign is None,"quick_check_ok":quick==["ok"],
                "foreign_key_check_ok":foreign is None,"bytes":p.stat().st_size}
    except (OSError,sqlite3.Error):
        return {"ok":False,"reason":"database_unavailable"}


def verify_backup(path,expected):
    p=Path(path).resolve()
    if not isinstance(expected,str) or not SHA.fullmatch(expected) or not p.is_file():
        return {"ok":False,"reason":"backup_missing_or_digest_invalid"}
    # The backup must be a standalone, quiescent SQLite copy.
    if any(Path(str(p)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
        return {"ok":False,"reason":"backup_sidecar_present"}
    try:
        before=sha256_file(p)
        integrity=check_sqlite(p)
        after=sha256_file(p)
        return {"ok":before==expected==after and integrity["ok"],"digest_verified":before==expected==after,
            "integrity":integrity}
    except OSError:
        return {"ok":False,"reason":"backup_unavailable"}


def inspect_image(image):
    # Inspect local immutable IDs only. Do not pull or execute any image.
    if not isinstance(image,str) or not IMAGE.fullmatch(image):
        return {"ok":False,"reason":"immutable_image_id_required"}
    try:
        r=subprocess.run(["docker","image","inspect","--format","{{.Id}}",image],capture_output=True,
            text=True,timeout=10,check=False)
        return {"ok":r.returncode==0 and r.stdout.strip()==image,"local_id_verified":r.stdout.strip()==image}
    except (OSError,subprocess.TimeoutExpired):
        return {"ok":False,"reason":"docker_inspection_unavailable"}


def restore_drill(backup,expected,target):
    source=Path(backup).resolve()
    dest=Path(target).resolve()
    if source==dest or dest.exists() or any(Path(str(dest)+s).exists() for s in ("-wal","-shm","-journal")):
        raise ValueError("isolated_new_target_required")
    if not dest.parent.is_dir() or not verify_backup(source,expected)["ok"]:
        raise ValueError("backup_not_verified")
    # Exclusive create prevents overwriting an existing target on a race.
    created=False
    try:
        with dest.open("xb") as out:
            created=True
            os.chmod(dest,0o600)
            with source.open("rb") as inp:
                shutil.copyfileobj(inp,out,1024*1024)
            out.flush()
            os.fsync(out.fileno())
        result=verify_backup(dest,expected)
        if not result["ok"] or sha256_file(source)!=expected:
            raise ValueError("restore_verification_failed")
        return {"schema":SCHEMA,"ok":True,"isolated_target_verified":True,"source_modified":False,
            "digest_verified":True,"integrity":result["integrity"],"native_service_started":False}
    except Exception:
        if created:
            dest.unlink(missing_ok=True)
        raise


def preflight(spec):
    required={"databases","images","disk_path","minimum_disk_bytes","minimum_memory_bytes"}
    if not isinstance(spec,dict) or set(spec)!=required:
        raise ValueError("invalid_preflight_spec")
    dbs,images=spec["databases"],spec["images"]
    if not isinstance(dbs,list) or not 1<=len(dbs)<=MAX_FILES or not isinstance(images,list) or not 1<=len(images)<=MAX_FILES:
        raise ValueError("invalid_preflight_scope")
    db_results=[]
    image_results=[]
    seen=set()
    for row in dbs:
        if set(row)!={"role","database","backup","backup_sha256"} or row["role"] in seen or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}",row["role"]):
            raise ValueError("invalid_database_role")
        seen.add(row["role"])
        db_results.append({"role":row["role"],"database":check_sqlite(row["database"]),
            "backup":verify_backup(row["backup"],row["backup_sha256"])})
    seen=set()
    for row in images:
        if set(row)!={"role","candidate_id","rollback_id"} or row["role"] in seen or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}",row["role"]):
            raise ValueError("invalid_image_role")
        seen.add(row["role"])
        image_results.append({"role":row["role"],"candidate":inspect_image(row["candidate_id"]),
            "rollback":inspect_image(row["rollback_id"])})
    from services.fabric.msc_technical_run_coordinator import _memory_available, MIN_DISK, MIN_MEMORY
    disk_min,mem_min=spec["minimum_disk_bytes"],spec["minimum_memory_bytes"]
    if type(disk_min) is not int or disk_min<MIN_DISK or type(mem_min) is not int or mem_min<MIN_MEMORY:
        raise ValueError("invalid_resource_reserve")
    disk=shutil.disk_usage(spec["disk_path"]).free
    mem=_memory_available()
    ready=(all(x["database"]["ok"] and x["backup"]["ok"] for x in db_results)
        and all(x["candidate"]["ok"] and x["rollback"]["ok"] for x in image_results)
        and disk>=disk_min and mem is not None and mem>=mem_min)
    return {"schema":SCHEMA,"captured_at":datetime.now(timezone.utc).isoformat(),
        "database_checks":db_results,"image_checks":image_results,"disk_free_bytes":disk,"memory_available_bytes":mem,
        "local_readiness_checks_passed":ready,"candidate_startup_verified":False,"rollback_write_compatibility_verified":False,
        "owner_rollout_approved":False,"deployment_permitted":False}


def baseline(learning_copy,fabric_copy):
    return {"schema":SCHEMA,"captured_at":datetime.now(timezone.utc).isoformat(),
        "learning":audit(learning_copy,"learning"),"fabric":audit(fabric_copy,"fabric"),
        "raw_payloads_included":False,"live_host_baseline":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    check=sub.add_parser("preflight")
    check.add_argument("spec",help="Local owner-authorized JSON specification")
    restore=sub.add_parser("restore-drill")
    restore.add_argument("backup")
    restore.add_argument("sha256")
    restore.add_argument("new_isolated_target")
    capture=sub.add_parser("baseline")
    capture.add_argument("learning_copy")
    capture.add_argument("fabric_copy")
    args=p.parse_args()
    if args.action=="preflight":
        with open(args.spec,encoding="utf-8") as f:
            result=preflight(json.load(f))
    elif args.action=="restore-drill":
        result=restore_drill(args.backup,args.sha256,args.new_isolated_target)
    else:
        result=baseline(args.learning_copy,args.fabric_copy)
    print(json.dumps(result,sort_keys=True,indent=2))
