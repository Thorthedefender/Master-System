"""Read-only local validation of the canonical PR37 transaction ledger.

Explicitly choose the submitted frontier; no Actions, deployment,
production data or formal transaction acceptance.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

SUBMITTED={"IMPLEMENTED_VALIDATION_PENDING","PARTIAL_VALIDATION_PENDING"}
STATUSES=SUBMITTED|{"OPEN"}
LEDGER=re.compile(r"^\| PR37-(\d{3}) \| ([A-Z_]+) \|",re.M)
DETAIL=re.compile(r"^\| PR37-(\d{3}) \|[^\n]+\| ([A-Z_]+) \|\s*$",re.M)
TOTAL=500


def check(root:Path,through:int)->dict:
    if type(through) is not int or not 1<=through<=TOTAL:
        raise ValueError("Explicit submitted PR37 frontier 1–500 required")
    root=Path(root)/"docs/planning/pr37"
    rows=[(int(n),status) for n,status in LEDGER.findall((root/"README.md").read_text(encoding="utf-8"))]
    counts=Counter(n for n,_ in rows)
    status=dict(rows)
    expected=set(range(1,TOTAL+1))
    missing=sorted(expected-set(counts));unexpected=sorted(set(counts)-expected)
    duplicates=sorted(n for n,count in counts.items() if count!=1)
    unknown_status=sorted(n for n,value in rows if value not in STATUSES)
    target_errors=[n for n in range(1,through+1) if status.get(n) not in SUBMITTED]
    future_errors=[n for n in range(through+1,TOTAL+1) if status.get(n)!="OPEN"]
    workstream_errors=[]
    for i in range(1,11):
        paths=list(root.glob(f"workstream-{i:02d}-*.md"))
        if len(paths)!=1:
            workstream_errors.append(i);continue
        details=[(int(n),value) for n,value in DETAIL.findall(paths[0].read_text(encoding="utf-8"))]
        if ([n for n,_ in details]!=list(range((i-1)*50+1,i*50+1))
                or any(status.get(n)!=value for n,value in details)):
            workstream_errors.append(i)
    ordered=[n for n,_ in rows]==list(range(1,TOTAL+1))
    valid=ordered and not any((missing,unexpected,duplicates,unknown_status,target_errors,future_errors,workstream_errors))
    return {"schema":"MSC-PR37-LOCAL-SCOPE-1.0","through":through,"ledger_rows":len(rows),
            "ordered_exactly_once":ordered,"status_counts":dict(Counter(value for _,value in rows)),
            "submitted_status_counts":dict(Counter(status.get(n,"MISSING") for n in range(1,through+1))),
            "missing":missing,"unexpected":unexpected,"duplicates":duplicates,"unknown_status":unknown_status,
            "target_errors":target_errors,"future_errors":future_errors,"workstream_errors":workstream_errors,
            "valid":valid,"formal_acceptance_certified":False,"host_acceptance_certified":False,
            "actions_triggered":False,"deployment_authorized":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through",type=int,required=True)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args()
    result=check(args.root,args.through)
    print(json.dumps(result,indent=2,sort_keys=True))
    raise SystemExit(0 if result["valid"] else 1)
