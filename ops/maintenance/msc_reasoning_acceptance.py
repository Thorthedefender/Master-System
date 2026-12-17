#!/usr/bin/env python3
"""Run the identical measurement harness in two separate clean worktrees."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

BASELINE="7bcca1ac780b54f550991be133c246626dbd939e"
FIXTURE="tests/fixtures/pr37_reasoning_regression_v1.json"
HARNESS="services/fabric/msc_reasoning_acceptance.py"
NATIVE_HARNESS="services/fabric/msc_reasoning_native_acceptance.py"
MAX_OUTPUT=1048576

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],timeout=15,text=True).strip()

def clean_revision(root):
    if git(root,"status","--porcelain","--untracked-files=all"):
        raise ValueError("acceptance_worktree_not_clean")
    return git(root,"rev-parse","HEAD")

def worker(root,harness,fixture,native_harness):
    # Same harness source in both worktrees; imports native checkers from that worktree.
    sys.path.insert(0,str(root))
    import importlib.util
    spec=importlib.util.spec_from_file_location("acceptance_harness",harness)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    corpus=json.loads(fixture.read_text(encoding="utf-8"))
    native_spec=importlib.util.spec_from_file_location("native_acceptance_harness",native_harness)
    native=importlib.util.module_from_spec(native_spec)
    native_spec.loader.exec_module(native)
    print(json.dumps({"synthetic":module.measure(corpus),"native":native.measure()},sort_keys=True,allow_nan=False))

def invoke(root,harness,fixture,native_harness):
    result=subprocess.run([sys.executable,"-I",str(Path(__file__).resolve()),"--worker",
        str(root),str(harness),str(fixture),str(native_harness)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        timeout=900,check=False)
    if result.returncode or len(result.stdout)>MAX_OUTPUT:
        raise ValueError("acceptance_measurement_failed")
    return json.loads(result.stdout)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--candidate",type=Path)
    parser.add_argument("--worker",nargs=4,type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.worker:
        worker(*args.worker)
        return 0
    if args.baseline is None or args.candidate is None:
        parser.error("separate baseline and candidate worktrees required")
    a,b=args.baseline.resolve(),args.candidate.resolve()
    try:
        if a==b or clean_revision(a)!=BASELINE:
            raise ValueError("acceptance_baseline_revision_mismatch")
        candidate_revision=clean_revision(b)
        if candidate_revision==BASELINE:
            raise ValueError("acceptance_candidate_revision_invalid")
        harness=(b/HARNESS).resolve()
        fixture=(b/FIXTURE).resolve()
        native_harness=(b/NATIVE_HARNESS).resolve()
        harness_hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (harness,fixture,native_harness)]
        if (a/FIXTURE).read_bytes()!=fixture.read_bytes():
            raise ValueError("acceptance_fixture_changed")
        baseline=invoke(a,harness,fixture,native_harness)
        candidate=invoke(b,harness,fixture,native_harness)
        sys.path.insert(0,str(b))
        from services.fabric.msc_reasoning_acceptance import compare
        from services.fabric.msc_reasoning_native_acceptance import compare as compare_native
        report=compare(json.loads(fixture.read_text(encoding="utf-8")),baseline["synthetic"],candidate["synthetic"])
        report["native_full_cycle"]=compare_native(baseline["native"],candidate["native"])
        report["native_fixture_gate_passed"]=bool(report["synthetic_gate_passed"] and report["native_full_cycle"]["native_gate_passed"])
        report["end_to_end_acceptance_granted"]=False # live system acceptance is a separate gate
        report["native_harness_sha256"]=harness_hashes[2]
        if harness_hashes!=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (harness,fixture,native_harness)]:
            raise ValueError("acceptance_harness_changed")
        report.update(baseline_revision=BASELINE,candidate_revision=candidate_revision,
                      harness_sha256=hashlib.sha256(harness.read_bytes()).hexdigest())
        if clean_revision(a)!=BASELINE or clean_revision(b)!=candidate_revision:
            raise ValueError("acceptance_worktree_changed")
        print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
        return 0 if report["native_fixture_gate_passed"] else 1
    except Exception:
        print(json.dumps({"schema":"MSC-REASONING-ACCEPTANCE-1.0","status":"measurement_unavailable",
                          synthetic_gate_passed":False,"end_to_end_acceptance_granted":False,"deployment_authorized":False}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
