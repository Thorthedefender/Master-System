"""Disposable direct-process counterpart of ci-legacy-upgrade.sh.

Requires clean exact source checkouts and a local Python runtime.
Never uses a supplied state directory, Docker service or production host.
"""
import argparse
from contextlib import closing
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request

BASELINE="1d5db6ae2878581fd979dabe2152e6d8f5df353c"
INIT='''
import json, os, sqlite3
from pathlib import Path
from server_runtime import RELATIONAL_STORE as store
relation=store.create_relation(person_a_id="ci-equipment-a",person_b_id="ci-equipment-b",label="Synthetic upgrade fixture")
event=store.record_event(relation_id=relation["relation_id"],source_kind="ci_fixture",source_ref="equipment-test",
 source_revision_id="ci-v1",evidence_unit_id="sample-1",event_time="2026-01-01T00:00:00+00:00",
 available_to_engine_at="2026-01-01T00:00:01+00:00",source_tier="tier1",modality="message",summary="Synthetic test record")
with sqlite3.connect(store.db_path) as conn:
 columns={r[1] for r in conn.execute("PRAGMA table_info(action_observations)")}
 assert "source_action_key" not in columns
 conn.execute("INSERT INTO action_observations(action_id,relation_id,event_id,domain,observed_or_received,confidence,metadata_json,created_at) VALUES(?,?,?,?,?,?,?,?)",
 ("ci-action",relation["relation_id"],event["event_id"],"equipment","observed",1.0,"{}","2026-01-01T00:00:01+00:00"))
Path(os.environ["MASTER_DATA_DIR"]).joinpath("ci-identity.json").write_text(json.dumps([relation["relation_id"],event["event_id"]]))
'''
VERIFY='''
import json, os, sqlite3
from pathlib import Path
from server_runtime import RELATIONAL_STORE as store
relation_id,event_id=json.loads(Path(os.environ["MASTER_DATA_DIR"]).joinpath("ci-identity.json").read_text())
with sqlite3.connect(store.db_path) as conn:
 assert conn.execute("SELECT relation_id,event_id,source_action_key FROM action_observations WHERE action_id='ci-action'").fetchone()==(relation_id,event_id,None)
 assert conn.execute("SELECT count(*) FROM relations WHERE relation_id=?",(relation_id,)).fetchone()[0]==1
 assert conn.execute("SELECT count(*) FROM evidence_events WHERE event_id=?",(event_id,)).fetchone()[0]==1
 index=conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_rel_action_source_key'").fetchone()
 assert index and "WHERE source_action_key IS NOT NULL" in index[0]
 assert conn.execute("PRAGMA quick_check").fetchone()[0]=="ok"
'''


def clean_revision(path):
    if not path.is_dir():
        raise ValueError("checkout_missing")
    def git(*args):
        return subprocess.check_output(["git","-C",str(path),*args],text=True,timeout=20,
                                       stderr=subprocess.DEVNULL).strip()
    if git("status","--porcelain","--untracked-files=all"):
        raise ValueError("checkout_not_clean")
    return git("rev-parse","HEAD")


def boot(source,env,label,scratch):
    with closing(socket.socket()) as local:
        local.bind(("127.0.0.1",0));port=local.getsockname()[1]
    config={**env,"MASTER_PORT":str(port)}
    with (scratch/(label+".log")).open("wb") as out:
        process=subprocess.Popen([sys.executable,"-B","server_runtime.py"],cwd=source,env=config,
                                 stdout=out,stderr=subprocess.STDOUT)
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            deadline=time.monotonic()+100
            while time.monotonic()<deadline:
                if process.poll() is not None:raise ValueError("server_exited_before_health")
                try:
                    with opener.open(f"http://127.0.0.1:{port}/api/health",timeout=2) as response:
                        payload=json.loads(response.read(262144))
                        if (response.status==200 and process.poll() is None and type(payload) is dict
                                and payload.get("ok") is True and payload.get("service")=="master-system"
                                and payload.get("storage")=="sqlite"):return
                except (OSError,ValueError):pass
                time.sleep(.25)
            raise ValueError("loopback_health_timeout")
        finally:
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=8)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=8)


def check(baseline,candidate,expected_candidate):
    report={"schema":"MSC-LOCAL-LEGACY-UPGRADE-1.0","baseline_revision":BASELINE,
            "candidate_revision":expected_candidate,"python":sys.version.split()[0],
            "phases":[],"local_direct_process_gate_passed":False,"old_row_preserved":False,
            "docker_image_verified":False,"network_isolation_verified":False,
            "rollback_write_verified":False,"live_host_acceptance_granted":False,
            "actions_triggered":False,"deployment_authorized":False}
    stage="checkout_validation"
    try:
        if sys.flags.optimize or type(expected_candidate) is not str or not re.fullmatch(r"[a-f0-9]{40}",expected_candidate):
            raise ValueError("exact_revision_and_assertions_required")
        baseline,candidate=Path(baseline).resolve(),Path(candidate).resolve()
        if (baseline==candidate or clean_revision(baseline)!=BASELINE
                or clean_revision(candidate)!=expected_candidate or expected_candidate==BASELINE):
            raise ValueError("checkout_revision_mismatch")
        subprocess.run(["git","-C",str(candidate),"merge-base","--is-ancestor",BASELINE,expected_candidate],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=20)
        with TemporaryDirectory(prefix="msc-local-legacy-upgrade-") as td:
            scratch=Path(td);state=scratch/"state";state.mkdir(mode=0o700)
            home=scratch/"home";home.mkdir(mode=0o700)
            env={"PATH":os.defpath,"HOME":str(home),"TMPDIR":str(scratch),"LANG":"C.UTF-8","TZ":"UTC",
                 "PYTHONDONTWRITEBYTECODE":"1","PYTHONUNBUFFERED":"1","MASTER_DATA_DIR":str(state),
                 "MASTER_HOST":"127.0.0.1","MASTER_INGEST_URL":"http://127.0.0.1:9",
                 "MASTER_SANDBOX_URL":"http://127.0.0.1:9","MSC_CONNECTOR_INTERNAL_URL":""}
            def python(source,code):
                result=subprocess.run([sys.executable,"-B","-c",code],cwd=source,env=env,
                                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=120)
                if result.returncode:raise ValueError("synthetic_row_check_failed")
            for stage,callback in (
                ("real_legacy_schema_fixture",lambda:python(baseline,INIT)),
                ("legacy_initial_health",lambda:boot(baseline,env,"legacy-initial",scratch)),
                ("candidate_upgrade_health",lambda:boot(candidate,env,"candidate-upgrade",scratch)),
                ("candidate_legacy_row_integrity",lambda:python(candidate,VERIFY)),
                ("legacy_rollback_start_health",lambda:boot(baseline,env,"legacy-rollback",scratch)),
                ("candidate_restart_health",lambda:boot(candidate,env,"candidate-restart",scratch)),
                ("candidate_restart_row_integrity",lambda:python(candidate,VERIFY))):
                callback();report["phases"].append({"phase":stage,"passed":True})
        stage="final_checkout_integrity"
        if clean_revision(baseline)!=BASELINE or clean_revision(candidate)!=expected_candidate:
            raise ValueError("source_checkout_changed")
        report.update(local_direct_process_gate_passed=True,old_row_preserved=True,status="passed")
    except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
        report.update(status="failed",failed_stage=stage)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--expected-candidate-revision",dest="revision",required=True,help="Exact 40-character Git revision (not an artifact digest).")
    args=parser.parse_args()
    result=check(args.baseline,args.candidate,args.revision)
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(0 if result["local_direct_process_gate_passed"] else 1)
