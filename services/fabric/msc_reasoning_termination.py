"""PR37-087: explicit bounded progress receipts for deterministic rule rounds."""
import hashlib
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-REASONING-TERMINATION-1.0"

def fingerprint(facts):
    return hashlib.sha256(canonical(facts)).hexdigest()

class Progress:
    def __init__(self,seed,limit):
        if type(limit) is not int or not 1<=limit<=16 or type(seed) is not dict:
            raise ValueError("reasoning_progress_limit_invalid")
        self._limit=limit
        self.initial=fingerprint(seed)
        self.seen={self.initial}
        self.rounds=[]
    @property
    def limit(self):
        return self._limit

    def observe(self,round_no,facts,new_keys):
        if (type(round_no) is not int or type(new_keys) is not int or not 0<=new_keys<=512
                or type(facts) is not dict or round_no!=len(self.rounds)+1 or round_no>self.limit):
            raise ValueError("reasoning_progress_round_invalid")
        digest=fingerprint(facts)
        repeated=digest in self.seen
        self.rounds.append({"round":round_no,"state_sha256":digest,"new_key_count":new_keys,"repeated_state":repeated})
        self.seen.add(digest)
        return repeated
    def finish(self,reason,final):
        if (reason not in ("fixed_point","repeated_state","round_limit","conflict") or not self.rounds
                or (reason=="fixed_point" and (self.rounds[-1]["new_key_count"]!=0
                    or self.rounds[-1]["state_sha256"]!=fingerprint(final)))
                or (reason=="round_limit" and len(self.rounds)!=self.limit)
                or (reason=="repeated_state" and self.rounds[-1]["repeated_state"] is not True)):
            raise ValueError("reasoning_termination_reason_invalid")
        return {"schema":SCHEMA,"reason":reason,"max_rounds":self.limit,"rounds":[dict(row) for row in self.rounds],
                "initial_state_sha256":self.initial,"retained_state_sha256":fingerprint(final),
                "review_hold":reason!="fixed_point","automatic_retry_allowed":False,
                "external_execution_allowed":False,"grants_authority":False}

def verify_cycle_termination(cycle):
    receipt=cycle["logic"]["reasoning_termination"]
    if canonical(receipt)!=canonical(cycle["evidence"]["reasoning_termination"]):
        raise ValueError("reasoning_termination_receipt_mismatch")
    if receipt["review_hold"] and cycle["evidence"]["missing_information"]["prerequisites_unresolved"] is not True:
        raise ValueError("reasoning_termination_hold_missing")
    return receipt
