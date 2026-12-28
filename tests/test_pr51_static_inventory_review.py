"""Disposable static review fixtures; selected source is never executed."""
import hashlib
import json
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch

from scripts import pr51_static_inventory_review as review


def entry(name, data):
    return [name, hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest(), len(data)]


def pack(rows):
    raw = json.dumps(rows).encode()
    return raw, hashlib.sha256(raw).hexdigest()


class StaticInventoryReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return entry(name, content)

    def summary(self, rows):
        return review.review(self.root, *pack(rows))

    def test_bad_digest_denied_before_source_access(self):
        raw, _ = pack([entry("sample.py", b"x=1")])
        with patch.object(review, "checked_source", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                review.review(self.root, raw, "0" * 64)

    def test_duplicate_traversal_bad_shape_size_rejected(self):
        good = entry("sample.py", b"x=1")
        for rows in ([good,good], [good, entry("SAMPLE.py", b"x=1")], [entry("../a.py", b"x")], [["a.py","f"*40,True]],
                     [["a.py","f"*40,review.gate.MAX_SOURCE_BYTES+1]], [entry("a.exe", b"x")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                review.parse_manifest(*pack(rows))

    def test_malformed_python_and_json_fail_without_running_source(self):
        rows = [self.write("valid.py", b"raise RuntimeError('not executed')"),
                self.write("bad.py", b"if True:"),
                self.write("bad.json", b'{"a":1,"a":2}')]
        result = self.summary(rows)
        self.assertEqual(result["counts"], {"passed":1,"held":0,"failed":2})
        self.assertFalse(result["selected_source_executed"])
        self.assertFalse(result["runtime_acceptance"])

    def test_changed_and_missing_sources_held_before_parser(self):
        row = self.write("a.sh", b"echo good")
        (self.root/"a.sh").write_bytes(b"echo bad!")
        with patch.object(review.gate, "static_parser", side_effect=AssertionError):
            result = self.summary([row, entry("missing.py", b"pass")])
        self.assertEqual(result["counts"], {"passed":0,"held":2,"failed":0})
        self.assertEqual(result["status"], "held")

    def test_symlink_ancestor_not_read(self):
        target = self.root/"real";target.mkdir()
        (target/"x.py").write_bytes(b"pass")
        (self.root/"alias").symlink_to(target, target_is_directory=True)
        result = self.summary([entry("alias/x.py", b"pass")])
        self.assertEqual(result["counts"]["held"], 1)

    def test_syntax_only_shell_parser_and_missing_tool(self):
        good = self.write("a.sh", b"printf 'x' > must-not-exist\n")
        bad = self.write("b.sh", b"if true; then\n")
        result = self.summary([good,bad])
        self.assertEqual(result["counts"]["passed"], 1)
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertFalse((self.root/"must-not-exist").exists())
        with patch.object(review.gate.shutil,"which", return_value=None):
            result = self.summary([good])
        self.assertEqual(result["counts"]["held"],1)

    def test_changed_parser_source_cannot_inherit_pin(self):
        row = self.write("sample.sh", b"echo a")
        def change(*args):
            (self.root/"sample.sh").write_bytes(b"echo b")
            return {"script_executed":False}
        with patch.object(review.gate,"static_parser",side_effect=change):
            self.assertEqual(self.summary([row])["counts"]["held"],1)

    def test_actual_powershell_parser_does_not_execute_fixture(self):
        if shutil.which("pwsh") is None:
            self.skipTest("PowerShell parser unavailable")
        good = self.write("fixture.ps1", b"Set-Content -LiteralPath must-not-exist -Value marker")
        bad = self.write("bad.ps1", b"if ($true) {")
        result = self.summary([good,bad])
        self.assertEqual(result["counts"],{"passed":1,"held":0,"failed":1})
        self.assertFalse((self.root/"must-not-exist").exists())

    def test_external_parser_observes_exact_private_copy(self):
        content = b"printf 'fixture'\n"
        row = self.write("nested/source.sh", content)
        observed=[]
        def parser(root, name, kind):
            path=root/name
            self.assertNotEqual(path.resolve(), (self.root/"nested/source.sh").resolve())
            self.assertEqual(path.read_bytes(),content)
            self.assertEqual(kind,"shell")
            observed.append(path)
            return {"script_executed":False}
        with patch.object(review.gate,"static_parser",side_effect=parser):
            self.assertEqual(self.summary([row])["counts"]["passed"],1)
        self.assertEqual(len(observed),1)
        self.assertFalse(observed[0].exists())
