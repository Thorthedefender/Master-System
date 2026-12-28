"""PR37-087: explicit bounded progress receipts for deterministic rule rounds."""
import hashlib
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-REASONING-TERMINATION-1.0"

def fingerprint(facts):
    return hashlib.sha256(canonical(facts)).hexdigest()

class Progress:
    def __init__(self,seed,limit):
        self.limit=limit
        self.initial=fingerprint(seed)
        self.seen={self.initial}
        self.rounds=[]
    def observe(self,round_no,facts,new_keys):
        if round_no!=len(self.rounds)+1 or round_no>self.limit:
            raise ValueError("reasoning_progress_round_invalid")
        digest=fingerprint(facts)
        repeated=digest in self.seen
        self.rounds.append({"round":round_no,"state_sha256":digest,"new_key_count":new_keys,"repeated_state":repeated})
        self.seen.add(digest)
        return repeated
    def finish(self,reason,final):
        if reason not in ("fixed_point","repeated_state","round_limit","conflict"):
            raise ValueError("reasoning_termination_reason_invalid")
        return {"schema":SCHEMA,"reason":reason,"max_rounds":self.limit,"rounds":self.rounds,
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
