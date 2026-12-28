"""PR37-041: local state-root identity and synthetic startup safety."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_master_config import parse_master_config
from services.system.msc_master_environment import MARKER, bind_root, preflight, read_marker, check_import_root
from services.system.msc_master_ownership import OwnershipError, RuntimeLease


class EnvironmentSeparationTests(unittest.TestCase):
    def config(self, root, production, **extra):
        env={"MASTER_DATA_DIR":str(root),"MSC_MASTER_ENVIRONMENT":"synthetic",
             "MSC_MASTER_PRODUCTION_ROOT":str(production),"MASTER_HOST":"127.0.0.1",**extra}
        return parse_master_config("server",root.parent,env),env

    def test_production_adoption_and_synthetic_relabel_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            prod=base/"production"
            prod.mkdir()
            (prod/"master.db").write_bytes(b"legacy")
            with RuntimeLease(prod):
                identity=bind_root(prod,"production")
                self.assertEqual(bind_root(prod,"production"),identity)
                with self.assertRaises(OwnershipError):
                    bind_root(prod,"synthetic")
            self.assertEqual((prod/"master.db").read_bytes(),b"legacy")
            config,env=self.config(prod,base/"other")
            with self.assertRaises(OwnershipError):
                preflight(config,base,environ=env)

    def test_synthetic_requires_empty_distinct_root_and_loopback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            prod=base/"production"
            synthetic=base/"synthetic"
            for root,extra in ((prod,{}),(prod/"child",{}),(synthetic,{"MASTER_HOST":"0.0.0.0"}),
                               (synthetic,{"MSC_MASTER_LAB_ROOT":str(synthetic)}),
                               (synthetic,{"MSC_CONNECTOR_INTERNAL_TOKEN":"secret"})):
                config,env=self.config(root,prod,**extra)
                with self.subTest(extra=extra,root=root),self.assertRaises(OwnershipError):
                    preflight(config,base,environ=env)
            self.assertFalse(synthetic.exists())
            synthetic.mkdir()
            (synthetic/"master.db").touch()
            config,env=self.config(synthetic,prod)
            with self.assertRaises(OwnershipError):
                preflight(config,base,environ=env)

    def test_synthetic_identity_survives_restart_and_production_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            synthetic=base/"synthetic"
            config,env=self.config(synthetic,base/"production")
            root=preflight(config,base,environ=env)
            with RuntimeLease(root):
                first=bind_root(root,"synthetic")
            with RuntimeLease(root):
                self.assertEqual(bind_root(root,"synthetic"),first)
            prod=parse_master_config("server",base,{"MASTER_DATA_DIR":str(root)})
            with self.assertRaises(OwnershipError):
                preflight(prod,base,environ={})
            with patch.dict(os.environ,{},clear=True),self.assertRaises(OwnershipError):
                check_import_root(root,base)

    def test_lab_and_synthetic_integrated_profiles_stop_before_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            root=base/"state"
            for mode,profile in (("lab","server"),("synthetic","server_runtime")):
                env={"MASTER_DATA_DIR":str(root),"MSC_MASTER_ENVIRONMENT":mode,
                     "MSC_MASTER_PRODUCTION_ROOT":str(base/"production"),"MASTER_HOST":"127.0.0.1"}
                config=parse_master_config(profile,base,env)
                with self.assertRaises(OwnershipError):
                    preflight(config,base,environ=env)
            self.assertFalse(root.exists())

    def test_symlink_and_invalid_marker_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            actual=base/"actual"
            actual.mkdir()
            alias=base/"alias"
            try:
                alias.symlink_to(actual,target_is_directory=True)
            except (OSError,NotImplementedError):
                self.skipTest("symlink unavailable")
            config,env=self.config(alias,base/"production")
            with self.assertRaises(OwnershipError):
                preflight(config,base,environ=env)
            (actual/MARKER).write_text("invalid")
            with self.assertRaises(OwnershipError):
                read_marker(actual)
