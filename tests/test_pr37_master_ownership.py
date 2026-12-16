import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_ownership import (
    ENTRYPOINTS, OwnershipError, RuntimeLease, inventory_for, owned_path, validate_inventory,
)


class MasterOwnershipTests(unittest.TestCase):
    def test_inventory_unique_and_layered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(len(validate_inventory()), 25)
            counts = [len(inventory_for(mode, root)["stores"]) for mode in ENTRYPOINTS]
            self.assertEqual(counts, [1, 6, 12, 25])
            self.assertFalse(inventory_for("server_runtime", root)["grants_authority"])

    def test_duplicate_claims_and_wrong_owner_fail(self):
        with self.assertRaisesRegex(OwnershipError, "duplicate_store_owner"):
            validate_inventory({"one": ("same.db",), "two": ("SAME.db",)})
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OwnershipError):
                owned_path(Path(tmp), "server", "world-model.sqlite3")

    def test_hardlink_alias_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "master.db"
            first.touch()
            try:
                os.link(first, root / "world-model.sqlite3")
            except OSError as exc:
                self.skipTest(f"hardlinks unavailable: {exc.__class__.__name__}")
            with self.assertRaises(OwnershipError):
                inventory_for("server_runtime", root)

    def test_second_process_cannot_claim_same_root_and_can_retry_after_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = ("from pathlib import Path; import sys; "
                    "from services.system.msc_master_ownership import RuntimeLease; "
                    "lease=RuntimeLease(Path(sys.argv[1])).acquire(); lease.close()")
            args = [sys.executable, "-c", code, str(root)]
            with RuntimeLease(root):
                blocked = subprocess.run(args, capture_output=True, text=True, timeout=10)
                self.assertNotEqual(blocked.returncode, 0)
                self.assertIn("master_state_already_owned_or_lock_unavailable", blocked.stderr)
            allowed = subprocess.run(args, capture_output=True, text=True, timeout=10)
            self.assertEqual(allowed.returncode, 0, allowed.stderr)

    def test_all_script_entrypoints_fail_before_store_initialization_when_root_owned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = os.environ.copy()
            env.update(MASTER_DATA_DIR=tmp, MASTER_HOST="127.0.0.1", MASTER_PORT="0")
            with RuntimeLease(root):
                for mode in ENTRYPOINTS:
                    with self.subTest(mode=mode):
                        result = subprocess.run(
                            [sys.executable, mode + ".py"], env=env,
                            capture_output=True, text=True, timeout=15)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("master_state_already_owned_or_lock_unavailable", result.stderr)
                        self.assertFalse(list(root.glob("*.db")))
                        self.assertFalse(list(root.glob("*.sqlite3")))

    def test_native_cycle_uses_canonical_world_instance(self):
        import server_integrated as integrated
        self.assertIs(integrated.CYCLE_ENGINE.world, integrated.WORLD_STORE)
