"""PR37-060: reserve mandatory context before selecting optional records.

Canonical JSON bytes, not model tokens or a process resource limit.
"""
import hashlib
import json
import math

SCHEMA="MSC-COGNITIVE-CONTEXT-BUDGET-1.0"
MAX_CONTEXT_BYTES=131072
LANES=("memory","world","association")


def canonical(value):
    return json.dumps(value,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(",",":")).encode("ascii")


class ContextBudget:
    def __init__(self,goal,observations,constraints,*,limit=MAX_CONTEXT_BYTES):
        if type(limit) is not int or not 1<=limit<=MAX_CONTEXT_BYTES:
            raise ValueError("invalid_context_budget_limit")
        self._limit=limit
        self._mandatory_raw=canonical({"goal":goal,"observations":observations,"constraints":constraints})
        self.mandatory=json.loads(self._mandatory_raw)
        self.payload={**json.loads(self._mandatory_raw),**{lane:[] for lane in LANES}}
        self.mandatory_bytes=len(canonical(self.payload))
        if self.mandatory_bytes>limit:
            raise ValueError("mandatory_context_budget_exceeded")
        self.omitted={lane:{"byte_budget":0,"invalid_record":0,"item_limit":0} for lane in LANES}
        self.accepted={lane:0 for lane in LANES}
        self._next=0

    @property
    def limit(self):
        return self._limit

    def select(self,lane,items,*,item_limit=10):
        if self._next>=len(LANES) or lane!=LANES[self._next]:
            raise ValueError("context_budget_lane_order")
        if type(item_limit) is not int or not 0<=item_limit<=10:
            raise ValueError("invalid_optional_item_limit")
        if type(items) is not list or len(items)>500:
            raise ValueError("invalid_optional_context")
        self._next+=1
        # Preserve the native ranking order; never trim a record's content.
        for item in items:
            if len(self.payload[lane])>=item_limit:
                self.omitted[lane]["item_limit"]+=1
                continue
            if type(item) is not dict:
                self.omitted[lane]["invalid_record"]+=1
                continue
            try:
                detached=json.loads(canonical(item))
            except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
                self.omitted[lane]["invalid_record"]+=1
                continue
            self.payload[lane].append(detached)
            try:
                fits=len(canonical(self.payload))<=self.limit
            except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
                self.payload[lane].pop()
                self.omitted[lane]["invalid_record"]+=1
                continue
            if not fits:
                self.payload[lane].pop()
                self.omitted[lane]["byte_budget"]+=1
        self.accepted[lane]=len(self.payload[lane])
        return json.loads(canonical(self.payload[lane]))

    def receipt(self):
        if self._next!=len(LANES):
            raise ValueError("context_budget_incomplete")
        try:
            used=len(canonical(self.payload))
            retained=canonical({k:self.payload[k] for k in ("goal","observations","constraints")})
        except (KeyError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            raise ValueError("mandatory_context_budget_violation") from None
        if (type(self.limit) is not int or not 1<=self.limit<=MAX_CONTEXT_BYTES or used>self.limit
                or self._mandatory_raw!=retained or any(type(self.payload.get(lane)) is not list
                or len(self.payload[lane])!=self.accepted[lane] for lane in LANES)):
            raise ValueError("mandatory_context_budget_violation")
        return {"schema":SCHEMA,"limit_bytes":self.limit,"mandatory_reserved_bytes":self.mandatory_bytes,
            "allocated_bytes":used,"remaining_bytes":self.limit-used,
            "mandatory_sha256":hashlib.sha256(self._mandatory_raw).hexdigest(),
            "constraint_count":len(json.loads(self._mandatory_raw)["constraints"]),"all_mandatory_retained":True,
            "selected":dict(self.accepted),"omitted":{lane:dict(counts) for lane,counts in self.omitted.items()},"lane_order":list(LANES),
            "partial_records_permitted":False,"hard_runtime_budget_enforced":False,
            "constraints_satisfied_verified":False,"grants_authority":False}


def allocate_memory(budget,memory):
    items=budget.select("memory",memory.get("items",[]))
    confidence=sum(x["confidence"]*x["retrieval_score"] for x in items)/max(.0001,sum(x["retrieval_score"] for x in items))
    return {**memory,"items":items,"count":len(items),"retrieval_confidence":round(max(0,min(1,confidence)),6),
            "preallocation_count":len(memory.get("items",[]))}


def allocate_world(budget,world):
    items=budget.select("world",world.get("relevant_entities",[]))
    # PR37-057 holds all legacy relation edges; never reintroduce them.
    return {**world,"relevant_entities":items,"relevant_relations":[],"preallocation_entity_count":len(world.get("relevant_entities",[]))}


def allocate_associations(budget,reasoning):
    items=budget.select("association",reasoning.get("associations",[]))
    confidence=round(min(.98,sum(x["score"] for x in items[:3])/max(1,min(3,len(items)))),4)
    return {**reasoning,"associations":items,"confidence":confidence,
            "preallocation_count":len(reasoning.get("associations",[]))}
