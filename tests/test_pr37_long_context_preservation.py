import random
import unittest
from services.fabric.msc_context_budget import ContextBudget,canonical
from services.fabric.msc_long_context_preservation import check,digest,verify_cycle_long_context
from services.fabric.msc_reasoning_request import validate_inputs

def fixture(seed=0):
    rng=random.Random(seed)
    pairs=[("noise_"+str(i),"x"*120) for i in range(150)]
    pairs.append(("critical",{"nested":{"limit":17,"flag":False}}))
    rng.shuffle(pairs)
    constraints=["constraint "+str(i)+" "+"z"*900 for i in range(31)]
    constraints.append("never execute without approval")
    rng.shuffle(constraints)
    inputs,_=validate_inputs("review",dict(pairs),constraints)
    b=ContextBudget(inputs["goal"],inputs["observations"],inputs["constraints"])
    optional={k:b.select(k,[{"content":"d"*15000,"id":str(i)} for i in range(10)]) for k in ("memory","world","association")}
    receipt=b.receipt()
    rows=[{"lane":"objective","reference":"goal","observed_projection_sha256":digest(inputs["goal"])}]
    rows.extend({"lane":"constraint","reference":str(i),"observed_projection_sha256":digest(v)} for i,v in enumerate(inputs["constraints"]))
    rows.extend({"lane":"observation","reference":k,"observed_projection_sha256":digest(v)} for k,v in inputs["observations"].items())
    rng.shuffle(rows)
    cycle={**inputs,"context_budget":receipt,"context_manifest":{"items":rows,"context_budget":receipt},
        "memory_recall":{"items":optional["memory"]},"world_context":{"relevant_entities":optional["world"]},
        "associative_reasoning":{"associations":optional["association"]},
        "evidence":{"observations":[{"key":k,"value":v,"verified":False} for k,v in inputs["observations"].items()]}}
    cycle["evidence"]["long_context_preservation"]=check(cycle)
    return cycle

class LongContextTests(unittest.TestCase):
    def test_randomized_positions_and_distractors(self):
        for seed in range(12):
            c=fixture(seed)
            r=verify_cycle_long_context(c)
            self.assertTrue(r["all_mandatory_retained"])
            self.assertEqual(r["required_manifest_count"],184)
            self.assertEqual(c["observations"]["critical"]["nested"]["limit"],17)
            self.assertFalse(r["semantic_comprehension_verified"])
    def test_late_constraint_loss_rejected(self):
        c=fixture()
        c["constraints"].pop()
        with self.assertRaises(ValueError):
            check(c)
    def test_nested_fact_mutation_rejected(self):
        c=fixture()
        c["observations"]["critical"]["nested"]["flag"]=0
        with self.assertRaises(ValueError):
            check(c)
    def test_manifest_omission_and_duplicate_rejected(self):
        for duplicate in (False,True):
            c=fixture()
            row=c["context_manifest"]["items"].pop()
            if duplicate:
                c["context_manifest"]["items"].extend([row,row])
            with self.assertRaises(ValueError):
                check(c)
    def test_evidence_value_mutation_rejected(self):
        c=fixture()
        c["evidence"]["observations"][0]["value"]="changed"
        with self.assertRaises(ValueError):
            check(c)
    def test_optional_record_mutation_rejected_even_same_size(self):
        c=fixture()
        c["memory_recall"]["items"][0]["id"]="q"
        with self.assertRaises(ValueError):
            verify_cycle_long_context(c)
    def test_allocator_returns_detached_records(self):
        b=ContextBudget("review",{},[])
        record={"nested":{"value":1}}
        selected=b.select("memory",[record])
        record["nested"]["value"]=2
        selected[0]["nested"]["value"]=3
        self.assertEqual(b.payload["memory"][0]["nested"]["value"],1)
