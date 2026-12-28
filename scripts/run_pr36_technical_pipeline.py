"""Explicit local worker for an owner-granted technical run; disabled by default.

No live deployment or automatic approval. Invoke on an initialized authorized
database, with a manifest file and bearer token in environment. Never logs them.
"""
import argparse
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import resource
import sys
import time

from services.identity.msc_identity_enrollment import Enrollment
from services.storage.msc_sqlite import durable_connect
from services.fabric import msc_technical_run_coordinator as run


class Store:
    def __init__(self,path):
        self.db_path=Path(path).resolve()
        if not self.db_path.is_file():
            raise ValueError("initialized_database_required")
        self.enrollment=Enrollment(self)

    def connect(self):
        return durable_connect(self.db_path)


def limit_process(memory_mib,cpu_seconds):
    if not 128<=memory_mib<=4096 or not 1<=cpu_seconds<=43200:
        raise ValueError("invalid_worker_resource_limit")
    for kind,requested in ((resource.RLIMIT_AS,memory_mib*1024*1024),(resource.RLIMIT_CPU,cpu_seconds)):
        soft,hard=resource.getrlimit(kind)
        ceiling=requested if hard==resource.RLIM_INFINITY else min(requested,hard)
        if soft!=resource.RLIM_INFINITY:
            ceiling=min(ceiling,soft)
        resource.setrlimit(kind,(ceiling,ceiling))


def execute(args):
    if args.execute is not True:
        raise ValueError("explicit_execute_required")
    if not 1<=args.max_seconds<=43200 or not 1<=args.limit<=run.MAX_TICK:
        raise ValueError("invalid_worker_bound")
    token=os.environ.get("MSC_TECHNICAL_RUN_TOKEN","")
    header="Bearer "+token
    with open(args.manifest,"rb") as f:
        raw=f.read(run.MAX_MANIFEST+1)
    if len(raw)>run.MAX_MANIFEST:
        raise ValueError("run_manifest_limit")
    value=json.loads(raw)
    fp,_=run.manifest(value)
    scope=run.authorize(header,args.project)
    if fp not in scope.manifests:
        raise PermissionError("run_manifest_not_authorized")
    limit_process(args.memory_mib,args.cpu_seconds)
    store=Store(args.database)
    # OS lock is a supplementary local worker fence. DB reservations remain
    # authoritative across API calls; no automatic stealing after termination.
    lock_path=store.db_path.with_name(store.db_path.name+".technical-run.lock")
    fd=os.open(lock_path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return {"schema":run.SCHEMA,"state":"held","reason":"worker_overlap"}
        rid=run._run_id(scope,fp)
        if args.start:
            p=run.plan(store,scope,{"manifest":value},header)
            if not p["ready"]:
                return {"schema":run.SCHEMA,"state":"held","reason":"preflight_not_ready"}
            run.start(store,scope,{"manifest":value,"preview_token":p["preview_token"],"confirm":True},header)
        start=time.monotonic()
        total=0
        while time.monotonic()-start<args.max_seconds:
            scope=run.authorize(header,args.project)
            result=run.tick(store,scope,{"manifest":value,"limit":args.limit,"confirm":True},header)
            total+=result.get("processed",0)
            inventory=run.inventory(store,scope,rid)
            if inventory["state"]!="active" or result.get("reason")=="running_reservation":
                break
            if args.once:
                break
            remaining=args.max_seconds-(time.monotonic()-start)
            if remaining<=0:
                break
            time.sleep(min(value["cadence_seconds"],remaining))
        return {"schema":run.SCHEMA,"run_id":rid,"processed_this_worker":total,
            "state":inventory["state"],"counts":inventory["counts"],"native_effect":False,
            "hard_process_limits_configured":True,"owner_signoff":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",required=True)
    parser.add_argument("--manifest",required=True)
    parser.add_argument("--project",required=True)
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--start",action="store_true",help="Explicitly start the authorized exact manifest")
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--limit",type=int,default=5)
    parser.add_argument("--max-seconds",type=int,default=60)
    parser.add_argument("--memory-mib",type=int,default=512)
    parser.add_argument("--cpu-seconds",type=int,default=60)
    try:
        print(json.dumps(execute(parser.parse_args()),sort_keys=True))
    except (PermissionError,ValueError,OSError):
        print(json.dumps({"schema":run.SCHEMA,"state":"held","reason":"worker_preflight_or_authorization_failed"}))
        sys.exit(2)
