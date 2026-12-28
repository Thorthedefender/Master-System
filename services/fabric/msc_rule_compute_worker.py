"""Internal side-effect-free subprocess: pinned rules in, canonical outcome out."""
import json
import sys
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_rule_revision_replay import _compute,MAX_BYTES

def main():
    raw=sys.stdin.buffer.read(MAX_BYTES+129)
    if len(raw)>MAX_BYTES+128:
        return 2
    snapshot=json.loads(raw)
    if canonical(snapshot)!=raw:
        return 2
    result=canonical(_compute(snapshot))
    if len(result)>2097152:
        return 2
    sys.stdout.buffer.write(result)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
