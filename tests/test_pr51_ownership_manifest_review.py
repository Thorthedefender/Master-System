"""Fixed store inventory validation on disposable paths; no process lease/start."""
import ast
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services.system import msc_master_ownership as ownership

ROOT=Path(__file__).resolve().parents[1]


class OwnershipManifestReviewTests(unittest.TestCase):
    def test_native_store_manifest_immutable_and_complete(self):
        with self.assertRaises(TypeError):
            ownership.STORES["foreign"]=("fixture.db",)
        self.assertEqual(len(ownership.validate_inventory()),25)
        with tempfile.TemporaryDirectory() as folder:
            counts=[len(ownership.inventory_for(mode,Path(folder))["stores"]) for mode in ownership.ENTRYPOINTS]
            self.assertEqual(counts,[1,6,12,25])
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_invalid_manifest_shapes_hold_with_typed_error(self):
        for bad in (None, [], {}, {"":("fixture.db",)}, {"owner":()},
                    {"owner":"fixture.db"}, {"owner":None}, {"owner":(42,)},
                    {"owner name":("fixture.db",)}):
            if bad is None: # None is the documented native inventory selector.
                continue
            with self.subTest(bad=bad),self.assertRaises(ownership.OwnershipError):
                ownership.validate_inventory(bad)

    def test_portable_filename_admission(self):
        for name in ("folder\\fixture.db","C:fixture.db","NUL.db","aux.sqlite3","has space.db","x. .db"):
            with self.subTest(name=name),self.assertRaises(ownership.OwnershipError):
                ownership.validate_inventory({"owner":(name,)})
        self.assertEqual(ownership.validate_inventory({"owner":("fixture-01.sqlite3",)}),
                         {"fixture-01.sqlite3":"owner"})

    def test_incomplete_native_layer_inventory_held(self):
        with patch.object(ownership,"STORES",{"server":("master.db",)}):
            with self.assertRaisesRegex(ownership.OwnershipError,"invalid_native_owner_layers"):
                ownership.validate_inventory()

    def test_disjoint_native_layer_alias_conflict_holds_before_file_access(self):
        candidate=dict(ownership.STORES)
        candidate["server_integrated"]=("MASTER.db",)
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(ownership,"STORES",candidate),patch.object(ownership,"owned_path",
                    side_effect=AssertionError("should hold before file access")):
                with self.assertRaisesRegex(ownership.OwnershipError,"duplicate_store_owner"):
                    ownership.inventory_for("server",Path(folder))
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_actual_entrypoints_have_static_preinitialization_guards(self):
        for mode in ownership.ENTRYPOINTS:
            tree=ast.parse((ROOT/(mode+".py")).read_text())
            claims=[n.lineno for n in ast.walk(tree) if isinstance(n,ast.Call)
                    and isinstance(n.func,ast.Name) and n.func.id=="claim_entrypoint"]
            locations=[n.lineno for n in ast.walk(tree) if isinstance(n,ast.Call)
                       and isinstance(n.func,ast.Name) and n.func.id=="owned_path"]
            self.assertEqual(len(claims),1)
            self.assertTrue(locations)
            self.assertLess(claims[0],min(locations))
        src=ast.parse((ROOT/"services/system/msc_master_ownership.py").read_text())
        claim=next(n for n in src.body if isinstance(n,ast.FunctionDef) and n.name=="claim_entrypoint")
        calls=[(n.lineno,n.func.id) for n in ast.walk(claim) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
        self.assertLess(next(line for line,name in calls if name=="inventory_for"),
                        next(line for line,name in calls if name=="bind_startup_config"))
