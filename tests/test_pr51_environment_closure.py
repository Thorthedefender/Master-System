"""PR37-041 defensive application root marker checks for disposable fixtures."""
import ast
import json
import os
from pathlib import Path
import tempfile
import unittest

from services.system.msc_master_environment import MARKER, SCHEMA, bind_root, preflight, read_marker
from services.system.msc_master_config import parse_master_config
from services.system.msc_master_ownership import OwnershipError, RuntimeLease

ROOT = Path(__file__).resolve().parents[1]
ID = "0"*32


class EnvironmentClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.reference = self.base/"reference"
        self.reference.mkdir()
        self.sentinel = self.reference/"fixture.db"
        self.sentinel.write_bytes(b"disposable-original")
        self.root = self.base/"synthetic"

    def config(self, root=None, reference=None, **extra):
        env = {"MASTER_DATA_DIR":str(root or self.root),"MSC_MASTER_ENVIRONMENT":"synthetic",
               "MSC_MASTER_PRODUCTION_ROOT":str(reference or self.reference),
               "MASTER_HOST":"127.0.0.1",**extra}
        return parse_master_config("server",self.base,env),env

    def assert_intact(self):
        self.assertEqual(self.sentinel.read_bytes(),b"disposable-original")
        self.assertFalse((self.reference/MARKER).exists())

    def test_declared_root_overlap_and_relabel_denial_preserves_fixture_source(self):
        for root, reference, extra in (
            (self.reference,self.reference,{}),
            (self.reference/"child",self.reference,{}),
            (self.base,self.reference,{}),
            (self.root,self.reference,{"MSC_MASTER_LAB_ROOT":str(self.root/"lab")}),
        ):
            cfg, env = self.config(root, reference, **extra)
            with self.subTest(root=root,extra=extra),self.assertRaises(OwnershipError):
                preflight(cfg,self.base,environ=env)
        self.assert_intact()
        self.assertFalse(self.root.exists())

    def test_ambient_integration_markers_fail_before_root_creation(self):
        cfg, env = self.config()
        for key in ("OPENAI_API_KEY","AWS_ACCESS_KEY_ID","MSC_MASTER_STATE_EXPORT_GRANTS",
                    "MSC_MASTER_RECONSTRUCTION_GRANTS","MASTER_SANDBOX_URL"):
            with self.subTest(key=key), self.assertRaises(OwnershipError):
                preflight(cfg,self.base,environ={**env,key:"synthetic-marker"})
            self.assertFalse(self.root.exists())
        self.assert_intact()

    def test_nested_marker_prevents_second_environment_root(self):
        outer = self.base/"outer"
        with RuntimeLease(outer):
            marker = bind_root(outer,"synthetic")
        child = outer/"nested"
        cfg, env = self.config(child)
        with self.assertRaisesRegex(OwnershipError,"nested_environment_root"):
            preflight(cfg,self.base,environ=env)
        self.assertFalse(child.exists())
        self.assertEqual(read_marker(outer),marker)
        self.assert_intact()

    def test_bad_marker_never_rewritten(self):
        self.root.mkdir()
        marker = self.root/MARKER
        cases = (
            b"invalid",
            b"{}",
            ('{"schema":"'+SCHEMA+'","environment":"synthetic","environment":"production","root_id":"'+ID+'"}').encode(),
            json.dumps({"schema":SCHEMA,"environment":"other","root_id":ID}).encode(),
            json.dumps({"schema":SCHEMA,"environment":"synthetic","root_id":"bad"}).encode(),
            b"x"*1025,
        )
        for raw in cases:
            marker.write_bytes(raw)
            with self.subTest(raw=raw[:64]),RuntimeLease(self.root),self.assertRaises(OwnershipError):
                bind_root(self.root,"synthetic")
            self.assertEqual(marker.read_bytes(),raw)
        self.assert_intact()

    def test_nonregular_and_linked_marker_held(self):
        self.root.mkdir()
        marker = self.root/MARKER
        marker.mkdir()
        with self.assertRaises(OwnershipError):
            read_marker(self.root)
        marker.rmdir()
        other = self.base/"marker-source"
        other.write_text(json.dumps({"schema":SCHEMA,"environment":"synthetic","root_id":ID}))
        os.link(other,marker)
        with self.assertRaises(OwnershipError):
            read_marker(self.root)
        self.assertEqual(marker.read_bytes(),other.read_bytes())
        self.assert_intact()

    def test_entrypoint_source_preflight_before_lease_and_marker_before_config_bind(self):
        source = ast.parse((ROOT/"services/system/msc_master_ownership.py").read_text())
        claim = next(n for n in ast.walk(source) if isinstance(n,ast.FunctionDef)
                     and n.name=="claim_entrypoint")
        calls = {ast.unparse(n.func):n.lineno for n in ast.walk(claim) if isinstance(n,ast.Call)}
        self.assertLess(calls["preflight"],calls["RuntimeLease(root).acquire"])
        self.assertLess(calls["RuntimeLease(root).acquire"],calls["bind_root"])
        self.assertLess(calls["bind_root"],calls["bind_startup_config"])
        for file in ("server.py","server_integrated.py","server_attention_integrated.py","server_runtime.py"):
            tree = ast.parse((ROOT/file).read_text())
            self.assertTrue(any(isinstance(n,ast.Call) and ast.unparse(n.func)=="claim_entrypoint"
                                for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
