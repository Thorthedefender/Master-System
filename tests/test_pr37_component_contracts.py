import unittest
from services.system.msc_component_contracts import CONTRACTS, contract_report, validate_success
from services.system.msc_master_compatibility import negotiate


class ComponentContractTests(unittest.TestCase):
    def test_explicit_schema_and_legacy_boundary(self):
        for body in ({"contract_revision":1}, {"contract_revision":1,"goal":"fixture","observations":[]},
                     {"contract_revision":1,"goal":"fixture","extra":True}):
            with self.assertRaises(ValueError):
                negotiate("/api/brain/cycle","server_integrated",body)
        self.assertEqual(negotiate("/api/brain/cycle","server_integrated",{})["mode"],"legacy_unversioned")
        for row in contract_report("server_runtime")["items"]:
            self.assertEqual(row["revision"],CONTRACTS[row["capability_id"]].revision)

    def test_generated_required_field_and_type_drift(self):
        values={"true":True,"false":False,"text":"fixture","integer":1,
                "number":0.5,"object":{},"text_list":["fixture"],"candidate_only":"candidate_only"}
        for capability, contract in CONTRACTS.items():
            def fixture():
                payload={}
                for field in contract.response:
                    target=payload
                    keys=field.path.split(".")
                    for key in keys[:-1]:
                        target=target.setdefault(key,{})
                    target[keys[-1]]=values[field.kind]
                return payload
            validate_success(capability,fixture())
            for field in contract.response:
                payload=fixture()
                target=payload
                keys=field.path.split(".")
                for key in keys[:-1]: target=target[key]
                del target[keys[-1]]
                with self.assertRaises(ValueError): validate_success(capability,payload)
                target[keys[-1]]=None
                with self.assertRaises(ValueError): validate_success(capability,payload)
