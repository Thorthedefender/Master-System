import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from ops.maintenance import msc_reasoning_acceptance as runner

class AcceptanceRunnerTests(unittest.TestCase):
    def test_worker_environment_excludes_live_configuration(self):
        with patch.dict(os.environ,{"MSC_MASTER_REASONING_TOKEN":"secret","OPENAI_API_KEY":"secret",
            "PYTHONPATH":"/untrusted","HTTP_PROXY":"http://untrusted"}):
            env=runner.worker_environment(Path("/fixture"))
        self.assertEqual(set(env),{"PATH","HOME","TMPDIR","LANG","LC_ALL","TZ"})
        self.assertEqual(env["HOME"],"/fixture")
        self.assertEqual(env["TMPDIR"],"/fixture")
    def test_tracked_input_rejects_dirty_and_untracked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            def git(*args):
                subprocess.run(["git","-C",str(root),*args],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            git("init")
            (root/"fixture").write_bytes(b"original")
            git("add","fixture")
            git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","fixture")
            self.assertEqual(runner.tracked_bytes(root,"fixture"),b"original")
            (root/"fixture").write_bytes(b"changed")
            with self.assertRaises(ValueError):runner.tracked_bytes(root,"fixture")
            (root/"untracked").write_bytes(b"untracked")
            with self.assertRaises(subprocess.CalledProcessError):runner.tracked_bytes(root,"untracked")
    def test_worker_rejects_unexpected_report_shape(self):
        with patch.object(runner.subprocess,"run") as run:
            def fake(*args,**kwargs):
                self.assertIn("-I",args[0]);self.assertIn("-B",args[0])
                self.assertNotEqual(kwargs["cwd"],Path("/checkout"))
                self.assertNotIn("MSC_MASTER_REASONING_TOKEN",kwargs["env"])
                kwargs["stdout"].write(b'{"native":{}}')
                return subprocess.CompletedProcess(args[0],0)
            run.side_effect=fake
            with self.assertRaises(ValueError):runner.invoke(Path("/checkout"),Path("/harness"),Path("/fixture"),Path("/native"))
