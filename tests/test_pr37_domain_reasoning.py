import unittest
from services.fabric.msc_domain_reasoning import inspect,SCHEMA,FIELD,verify_cycle_domain
from services.fabric.msc_context_manifest import ContextHold

def req(domain,data):
    return {FIELD:{"schema":SCHEMA,"domain":domain,"input":data}}

class DomainReasoningTests(unittest.TestCase):
    def test_generic_compatibility(self):
        self.assertFalse(inspect({"x":1},False)["typed"])
    def test_operational_status_typed(self):
        r=inspect(req("operational",{"component_ref":"master","reported_status":"healthy"}),True)
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["domain_authority_verified"])
    def test_identity_relational_learning_held(self):
        for domain,data in (("identity",{"person_ref":"p1","reported_identity":"name"}),
            ("relational",{"source_id":"p1","predicate":"knows","target_id":"p2"}),
            ("learning",{"example_ref":"ex1","reported_outcome":"success"})):
            r=inspect(req(domain,data),True)
            self.assertTrue(r["review_hold"])
            self.assertFalse(r["grants_authority"])
    def test_wrong_domain_fields_rejected(self):
        with self.assertRaises(ValueError):
            inspect(req("identity",{"example_ref":"ex1","reported_outcome":"success"}),True)
    def test_scope_required(self):
        with self.assertRaises(ContextHold):
            inspect(req("operational",{"component_ref":"master","reported_status":"healthy"}),False)
    def test_extra_permission_and_wrong_type_rejected(self):
        for data in ({"component_ref":"master","reported_status":"healthy","approved":True},
                     {"component_ref":"master","reported_status":True}):
            with self.assertRaises(ValueError):
                inspect(req("operational",data),True)
    def test_receipt_tamper_rejected(self):
        obs=req("learning",{"example_ref":"ex1","reported_outcome":"success"})
        c={"observations":obs,"context_manifest":{"scope_admission_checked":True},
           "evidence":{"domain_adapter":inspect(obs,True)}}
        verify_cycle_domain(c)
        c["evidence"]["domain_adapter"]["review_hold"]=False
        with self.assertRaises(ValueError):
            verify_cycle_domain(c)
