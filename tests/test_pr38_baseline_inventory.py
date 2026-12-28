import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pr38_inventory", ROOT / "scripts/msc_pr38_baseline_inventory.py")
inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory)


class InventoryTests(unittest.TestCase):
    def test_exact_blob_and_change_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p = root / "source.py"
            p.write_bytes(b"answer=1\n")
            pin = {"source.py": inventory.blob_sha(p.read_bytes())}
            self.assertEqual(inventory.verify_inputs(root, pin)["source.py"], b"answer=1\n")
            p.write_bytes(b"answer=2\n")
            with self.assertRaisesRegex(ValueError, "source drift"):
                inventory.verify_inputs(root, pin)

    def test_missing_and_alias_inputs_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                inventory.read_input(root, "missing")
            (root / "normal").write_text("fixture")
            (root / "alias").symlink_to(root / "normal")
            with self.assertRaisesRegex(ValueError, "aliased"):
                inventory.read_input(root, "alias")

    def test_traversal_and_absolute_not_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("../outside", "/absolute", "a\\b"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    inventory.read_input(root, name)

    def test_literals_not_runtime_callbacks(self):
        raw = b'class H:\n def do_GET(self):\n  if path == "/api/calendar/state":\n   raise RuntimeError("never execute")\n def unrelated(self):\n  return "/other"\n'
        self.assertEqual(inventory.route_literals(raw),
                         [{"handler": "do_GET", "line": 2, "literals": ["/api/calendar/state"]}])

    def test_ddl_evidence_does_not_open_database(self):
        raw = b'class Store:\n def make(self):\n  query = "CREATE TABLE IF NOT EXISTS example (id INT); CREATE INDEX IF NOT EXISTS idx ON example(id)"\n'
        self.assertEqual(inventory.schema_literals(raw)["table_literals"], ["example"])
        self.assertEqual(inventory.schema_literals(raw)["index_literals"], ["idx"])

    def test_invalid_pin_refused(self):
        with self.assertRaises(ValueError):
            inventory.verify_inputs(ROOT, {"source.py": "bad"})


if __name__ == "__main__":
    unittest.main()
