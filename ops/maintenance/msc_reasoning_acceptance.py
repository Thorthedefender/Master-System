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
MAX_OUTPUT=1048576

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],timeout=15,text=True).strip()

def clean_revision(root):
    if git(root,"status","--porcelain","--untracked-files=all"):
        raise ValueError("acceptance_worktree_not_clean")
    return git(root,"rev-parse","HEAD")

def worker(root,harness,fixture):
    # Same harness source in both worktrees; imports native checkers from that worktree.
    sys.path.insert(0,str(root))
    import importlib.util
    spec=importlib.util.spec_from_file_location("acceptance_harness",harness)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    corpus=json.loads(fixture.read_text(encoding="utf-8"))
    print(json.dumps(module.measure(corpus),sort_keys=True,allow_nan=False))

def invoke(root,harness,fixture):
    result=subprocess.run([sys.executable,"-I",str(Path(__file__).resolve()),"--worker",
        str(root),str(harness),str(fixture)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        timeout=180,check=False)
    if result.returncode or len(result.stdout)>MAX_OUTPUT:
        raise ValueError("acceptance_measurement_failed")
    return json.loads(result.stdout)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--candidate",type=Path)
    parser.add_argument("--worker",nargs=3,type=Path,help=argparse.SUPPRESS)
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
        if (a/FIXTURE).read_bytes()!=fixture.read_bytes():
            raise ValueError("acceptance_fixture_changed")
        baseline=invoke(a,harness,fixture)
        candidate=invoke(b,harness,fixture)
        sys.path.insert(0,str(b))
        from services.fabric.msc_reasoning_acceptance import compare
        report=compare(json.loads(fixture.read_text(encoding="utf-8")),baseline,candidate)
        report.update(baseline_revision=BASELINE,candidate_revision=candidate_revision,
                      harness_sha256=hashlib.sha256(harness.read_bytes()).hexdigest())
        if clean_revision(a)!=BASELINE or clean_revision(b)!=candidate_revision:
            raise ValueError("acceptance_worktree_changed")
        print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
        return 0 if report["synthetic_gate_passed"] else 1
    except Exception:
        print(json.dumps({"schema":"MSC-REASONING-ACCEPTANCE-1.0","status":"measurement_unavailable",
                          "synthetic_gate_passed":False,"deployment_authorized":False}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
