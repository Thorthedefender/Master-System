"""PR37-027: detached read-only contract metadata; no runtime invocation."""
import copy
from dataclasses import replace
from types import MappingProxyType
import unittest
from unittest.mock import patch
from services.system import msc_component_contracts as catalog
from services.system.msc_master_ownership import ENTRYPOINTS


class ComponentCatalogClosureTests(unittest.TestCase):
    def test_mutating_returned_request_metadata_never_changes_contract(self):
        first=catalog.contract_report("server_runtime")
        expected=copy.deepcopy(first)
        field=first["items"][0]["request"][0]
        before=dict(field)
        try:
            field["required"]=False
            field["path"]="fixture.changed"
            self.assertEqual(catalog.contract_report("server_runtime"),expected)
        finally:
            # Restore the exact prior dict in the old failing implementation.
            field.clear()
            field.update(before)

    def test_mutating_returned_success_metadata_does_not_change_other_profiles(self):
        expected=copy.deepcopy(catalog.contract_report("server"))
        report=catalog.contract_report("server_runtime")
        field=report["items"][0]["success"][0]
        before=dict(field)
        try:
            field["kind"]="fixture"
            self.assertEqual(catalog.contract_report("server"),expected)
        finally:
            field.clear()
            field.update(before)

    def test_descriptor_objects_have_no_writable_instance_dictionary(self):
        for contract in catalog.CONTRACTS.values():
            self.assertFalse(hasattr(contract,"__dict__"))
            for field in contract.request+contract.response:
                self.assertFalse(hasattr(field,"__dict__"))
                with self.assertRaises(AttributeError):
                    field.path="fixture.changed"

    def test_catalog_revision_drift_remains_held(self):
        capability=next(iter(catalog.CONTRACTS))
        changed=dict(catalog.CONTRACTS)
        changed[capability]=replace(changed[capability],revision=2)
        with patch.object(catalog,"CONTRACTS",MappingProxyType(changed)):
            with self.assertRaisesRegex(RuntimeError,"contract_catalog_revision_drift"):
                catalog.contract_report("server_runtime")

    def test_all_actual_reports_retain_declared_constraints_and_no_authority(self):
        for profile in ENTRYPOINTS:
            report=catalog.contract_report(profile)
            self.assertFalse(report["complete_project_catalog"])
            self.assertFalse(report["grants_authority"])
            self.assertEqual({r["capability_id"] for r in report["items"]},set(catalog.CONTRACTS))
            for row in report["items"]:
                contract=catalog.CONTRACTS[row["capability_id"]]
                self.assertEqual(row["revision"],contract.revision)
                self.assertEqual(row["request"],[{"path":f.path,"kind":f.kind,"required":f.required} for f in contract.request])
                self.assertEqual(row["success"],[{"path":f.path,"kind":f.kind,"required":f.required} for f in contract.response])
                self.assertEqual(row["errors"],[{"status":code,"error":error} for code,error in contract.errors])
