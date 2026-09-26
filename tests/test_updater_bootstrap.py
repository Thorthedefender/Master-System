import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_REL = Path("deploy/unraid/updater-bootstrap.sh")


class UpdaterBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()

        current = subprocess.check_output(
            ["git", "-C", str(ROOT), "archive", "--format=tar", "HEAD"]
        )
        with tarfile.open(fileobj=io.BytesIO(current), mode="r:") as tf:
            tf.extractall(self.source)

        subprocess.run(["git", "-C", str(self.source), "init", "-q", "-b", "main"], check=True)
        subprocess.run(["git", "-C", str(self.source), "config", "gc.auto", "0"], check=True)
        subprocess.run(["git", "-C", str(self.source), "config", "maintenance.auto", "false"], check=True)
        subprocess.run(["git", "-C", str(self.source), "config", "user.name", "MSC CI"], check=True)
        subprocess.run(["git", "-C", str(self.source), "config", "user.email", "msc-ci@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(self.source), "add", "."], check=True)
        subprocess.run(
            ["git", "-C", str(self.source), "commit", "-q", "-m", "synthetic package baseline"],
            check=True,
        )
        self.baseline = subprocess.check_output(
            ["git", "-C", str(self.source), "rev-parse", "HEAD"], text=True
        ).strip()
        subprocess.run(
            ["git", "-C", str(self.source), "branch", "deploy-approved", self.baseline],
            check=True,
        )

        self.remote = self.root / "remote.git"
        subprocess.run(
            ["git", "clone", "--bare", str(self.source), str(self.remote)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def tearDown(self):
        self.temp.cleanup()

    def make_package(self, dirty=False):
        package = self.root / ("dirty-package" if dirty else "package")
        package.mkdir()
        archive = subprocess.check_output(
            ["git", "-C", str(self.source), "archive", "--format=tar", self.baseline]
        )
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tf:
            tf.extractall(package)
        install = package / "INSTALL-UNRAID.txt"
        install.write_text(
            f"MSC test package\nSource baseline: main @ {self.baseline}\n",
            encoding="utf-8",
        )
        env = package / "deploy" / "unraid" / ".env"
        env.write_text("MSC_CONNECTOR_INTERNAL_TOKEN=test-only\n", encoding="utf-8")
        if dirty:
            tracked = package / "deploy" / "unraid" / "README.md"
            tracked.write_text(tracked.read_text(encoding="utf-8") + "\nDIRTY\n", encoding="utf-8")
        return package

    def run_bootstrap(self, package):
        return subprocess.run(
            [
                "bash",
                str(package / SCRIPT_REL),
                "--remote-url",
                self.remote.as_uri(),
                "--baseline-sha",
                self.baseline,
            ],
            cwd=package,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def test_package_install_converts_to_clean_git_checkout_without_touching_env(self):
        package = self.make_package()
        result = self.run_bootstrap(package)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((package / ".git").is_dir())
        self.assertTrue((package / "deploy" / "unraid" / ".env").is_file())
        head = subprocess.check_output(
            ["git", "-C", str(package), "rev-parse", "HEAD"], text=True
        ).strip()
        self.assertEqual(head, self.baseline)
        status = subprocess.check_output(
            ["git", "-C", str(package), "status", "--porcelain", "--untracked-files=all"],
            text=True,
        ).strip()
        self.assertEqual(status, "")
        self.assertIn("MSC updater bootstrap complete", result.stdout)

    def test_external_bootstrap_script_can_convert_legacy_package_root(self):
        package = self.make_package()
        external = self.root / "updater-bootstrap-external.sh"
        shutil.copy2(package / SCRIPT_REL, external)
        result = subprocess.run(
            [
                "bash",
                str(external),
                "--root",
                str(package),
                "--remote-url",
                self.remote.as_uri(),
                "--baseline-sha",
                self.baseline,
            ],
            cwd=self.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((package / ".git").is_dir())
        head = subprocess.check_output(
            ["git", "-C", str(package), "rev-parse", "HEAD"], text=True
        ).strip()
        self.assertEqual(head, self.baseline)
        self.assertIn(f"Deployment root:   {package}", result.stdout)

    def test_incomplete_git_metadata_is_repaired(self):
        package = self.make_package()
        subprocess.run(["git", "-C", str(package), "init", "-q"], check=True)
        self.assertTrue((package / ".git").is_dir())

        result = self.run_bootstrap(package)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Incomplete Git metadata detected", result.stdout)
        head = subprocess.check_output(
            ["git", "-C", str(package), "rev-parse", "HEAD"], text=True
        ).strip()
        self.assertEqual(head, self.baseline)

    def test_dirty_package_is_rejected_and_partial_git_metadata_removed(self):
        package = self.make_package(dirty=True)
        result = self.run_bootstrap(package)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((package / ".git").exists())
        self.assertIn("Package contents do not match the claimed baseline", result.stderr)

    def test_validate_only_does_not_create_git_metadata(self):
        package = self.make_package()
        result = subprocess.run(
            ["bash", str(package / SCRIPT_REL), "--validate-only"],
            cwd=package,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((package / ".git").exists())


if __name__ == "__main__":
    unittest.main()
