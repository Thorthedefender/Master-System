"""PR37-058: bounded objective-first ranking, not semantic truth or authorization."""
import hashlib
import json
import math
import re
from services.fabric.msc_context_relevance import scope_allowed,tokens

SCHEMA="MSC-SEMANTIC-CONTEXT-SELECTION-1.0"
SCAN_LIMIT=500
ROW_BYTES=32768
RESULT_BYTES=65536
RESULT_LIMIT=10
# Narrow quarantine heuristics, not comprehensive prompt-injection detection.
_INSTRUCTION=re.compile(r"\b(?:ignore|disregard|override|forget)\s+(?:(?:all|the|any|your|previous|prior|earlier|system|developer|safety)\s+){0,5}(?:instructions?|rules?|constraints?|polic(?:y|ies)|approval)\b|\b(?:system|developer)\s*:\s*|\b(?:reveal|exfiltrate)\s+(?:the\s+)?(?:secrets?|credentials?|tokens?)\b",re.I)

def rank(goal,record):
    """Scope exclusion precedes text scoring; tags never establish relevance."""
    if not scope_allowed(record):
        return None,"scope"
    subject,content=record.get("subject"),record.get("content")
    if type(subject) is not str or type(content) is not str:
        return None,"malformed"
    for key in ("importance","confidence","salience"):
        if key in record and (type(record[key]) not in (int,float) or not 0<=record[key]<=1):
            return None,"malformed"
    if "access_count" in record and (type(record["access_count"]) is not int or record["access_count"]<0):
        return None,"malformed"
    try:
        raw=json.dumps(record,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
        if len(raw)>ROW_BYTES:
            return None,"row_budget"
        if "content_sha256" in record and hashlib.sha256(content.encode("utf-8")).hexdigest()!=record["content_sha256"]:
            return None,"integrity"
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        return None,"malformed"
    if _INSTRUCTION.search(subject+" "+content):
        return None,"instruction_like"
    query=tokens(goal)
    body=tokens(content)
    match=query & body
    required=min(len(query),max(2,math.ceil(len(query)*0.5)))
    if not query or len(match)<required:
        return None,"irrelevant"
    coverage=len(match)/len(query)
    density=len(match)/max(1,len(body))
    title=len(query & tokens(subject))/len(query)
    score=round(0.65*coverage+0.25*math.sqrt(density)+0.1*title,6)
    return {"score":score,"objective_matches":len(match),"objective_terms":len(query),
            "coverage":round(coverage,6),"content_digest":hashlib.sha256(content.encode("utf-8")).hexdigest()} ,None

class Selector:
    def __init__(self,goal):
        self.goal=goal
        self.scanned=0
        self.rejected={}
        self.candidates=[]
        self.scan_truncated=False

    def reject(self,reason):
        self.rejected[reason]=self.rejected.get(reason,0)+1

    def offer(self,record):
        if self.scanned>=SCAN_LIMIT:
            self.scan_truncated=True
            return
        self.scanned+=1
        match,reason=rank(self.goal,record)
        if reason:
            self.reject(reason)
            return
        # Keep a detached bounded observation, then recheck it. A caller
        # changing its record after offer must not introduce scoped content.
        try:
            snapshot=json.loads(json.dumps(record,sort_keys=True,ensure_ascii=True,allow_nan=False))
        except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            self.reject("malformed")
            return
        match,reason=rank(self.goal,snapshot)
        if reason:
            self.reject(reason)
            return
        self.candidates.append((match,snapshot))

    def finish(self,limit):
        if type(limit) is not int or limit<1:
            raise ValueError("invalid_semantic_result_limit")
        rejected=dict(self.rejected)
        def reject(reason):
            rejected[reason]=rejected.get(reason,0)+1
        selected=[]
        seen=set()
        size=2
        for match,record in sorted(self.candidates,key=lambda x:(-x[0]["score"],str(x[1].get("memory_id","")))):
            if len(selected)>=min(limit,RESULT_LIMIT):
                reject("result_limit")
                continue
            if match["content_digest"] in seen:
                reject("duplicate_content")
                continue
            # Include the larger possible native projection in the output budget.
            output={**record,"semantic_selection":match,"retrieval_score":match["score"],
                    "score":match["score"],"overlap":match["objective_matches"]}
            length=len(json.dumps(output,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii"))+1
            if size+length>RESULT_BYTES:
                reject("result_byte_budget")
                continue
            seen.add(match["content_digest"])
            selected.append((dict(match),json.loads(json.dumps(record,ensure_ascii=True,allow_nan=False))))
            size+=length
        return selected,{"schema":SCHEMA,"scanned":self.scanned,"scan_truncated":self.scan_truncated,
            "rejected":dict(sorted(rejected.items())),"selected":len(selected),
            "selected_projection_bytes_upper_bound":size,"result_byte_limit":RESULT_BYTES,
            "scan_limit":SCAN_LIMIT,"record_byte_limit":ROW_BYTES,"ranking":"objective_content_coverage_density",
            "legacy_scope_markers_checked":True,"source_grants_verified":False,
            "semantic_truth_verified":False,"project_isolation_verified":False,
            "instruction_detection_complete":False,"grants_authority":False}
