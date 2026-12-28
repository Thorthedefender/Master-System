"""Read-only aggregate census on explicitly authorized legacy database copies."""
import argparse
import json
import sqlite3
from pathlib import Path

SCHEMA="MSC-PR36-LEGACY-EFFICIENCY-AUDIT-1.0"
STATES={"pending","accepted","approved","rejected","declined","retired","held","needs_review","auto_accepted"}
EVENTS={"SIGNAL","LEARN","REASON","PLAN","ACTION","EVALUATE","HEALTH","HEARTBEAT"}
ORIGINS={"sensory","ingest","attention","salience","working_memory","episodic_memory","semantic_memory",
    "knowledge","learning","logic","simulation","planning","goals","action","evaluation","timeline",
    "identity","social","creativity","metacognition","safety","orchestration"}


def _group(c,sql,allowed):
    out={}
    for value,count in c.execute(sql):
        label=value if value in allowed else "unknown"
        out[label]=out.get(label,0)+count
    return out


def audit(path,kind):
    if kind not in ("learning","fabric"):
        raise ValueError("invalid_audit_kind")
    path=Path(path).resolve()
    if not path.is_file():
        return {"schema":SCHEMA,"ok":False,"count":None,"reason":"database_missing"}
    try:
        with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            if kind=="learning":
                counts=_group(c,"SELECT review_state,COUNT(*) FROM observations GROUP BY review_state",STATES)
                return {"schema":SCHEMA,"ok":True,"count":sum(counts.values()),"review_states":counts,
                    "unverified_for_technical_promotion":sum(counts.values()),"promoted":0,
                    "original_records_modified":False}
            types=_group(c,"SELECT event_type,COUNT(*) FROM fabric_events GROUP BY event_type",EVENTS)
            origins=_group(c,"SELECT source,COUNT(*) FROM fabric_events GROUP BY source",ORIGINS)
            return {"schema":SCHEMA,"ok":True,"count":sum(types.values()),"physical_legacy_rows":sum(types.values()),
                "logical_legacy_events":None,"event_types":types,"origins":origins,
                "schema_version":"legacy_unverified","original_records_modified":False}
    except sqlite3.Error:
        return {"schema":SCHEMA,"ok":False,"count":None,"reason":"legacy_schema_or_database_unavailable"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=("learning","fabric"))
    p.add_argument("database",help="Owner-authorized database copy")
    a=p.parse_args()
    print(json.dumps(audit(a.database,a.kind),indent=2,sort_keys=True))
