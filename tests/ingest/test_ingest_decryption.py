import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import pyzipper


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestDecryptionTests(unittest.TestCase):
    def _make_aes_zip(self, path: Path, password: bytes = b"thor-test-secret") -> None:
        with pyzipper.AESZipFile(
            path,
            "w",
            compression=pyzipper.ZIP_DEFLATED,
            encryption=pyzipper.WZ_AES,
        ) as zf:
            zf.setpassword(password)
            zf.setencryption(pyzipper.WZ_AES, nbits=256)
            zf.writestr(
                "_msc_ingest.json",
                '{"schema":"MSC-INGEST-MANIFEST-1.0","source_project":"Encrypted-Test","person_ref":"alice"}',
            )
            zf.writestr("notes/learning.txt", "private learning material")

    def test_encrypted_zip_requires_ephemeral_secret_then_stages_and_forgets_it(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-decrypt-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()
            encrypted = drop / "learning-thor.zip"
            self._make_aes_zip(encrypted)

            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })

            script = textwrap.dedent(
                r'''
                import pathlib
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "learning-thor.zip"
                before = n.preflight_source(source)
                assert before["accepted"] is False, before
                assert before["decryption"]["required"] is True, before
                assert before["decryption"]["secret_loaded"] is False, before
                assert before["decryption"]["secret_persisted"] is False, before
                assert before["archive"]["encrypted_members"] >= 1, before
                assert any("temporary decryption passphrase" in x for x in before["blockers"]), before

                secret = n.DECRYPTION_SECRETS.put("learning-thor.zip", "thor-test-secret")
                assert secret["loaded"] is True
                after = n.preflight_source(source)
                assert after["accepted"] is True, after
                assert after["decryption"]["secret_loaded"] is True, after
                assert after["manifest"]["parseable"] is True, after

                result = n.process_source(source)
                assert result["deduplicated"] is False, result
                job = result["job"]
                assert job["status"] == "APPROVED", job
                assert job["disposition"] == "APPROVED_FOR_DOWNSTREAM_IMPORT", job
                assert job["source_project"] == "Encrypted-Test", job
                assert job["summary"]["decryption"]["required"] is True, job
                assert job["summary"]["decryption"]["secret_persisted"] is False, job
                assert job["summary"]["decryption"]["plaintext_staged"] is True, job
                assert job["summary"]["decryption"]["encrypted_original_archived"] is True, job

                artifact = next(x for x in job["artifacts"] if x["relative_path"] == "notes/learning.txt")
                assert artifact["status"] == "APPROVED", artifact
                assert artifact["disposition"] == "APPROVED_FOR_DOWNSTREAM_IMPORT", artifact
                assert artifact["metadata"]["encrypted_container_member"] is True, artifact
                assert artifact["metadata"]["decryption_secret_persisted"] is False, artifact
                staged = pathlib.Path(artifact["staged_path"])
                assert staged.read_text(encoding="utf-8") == "private learning material"

                archived = pathlib.Path(job["summary"]["source_archive"])
                assert archived.read_bytes() == source.read_bytes()

                assert n.DECRYPTION_SECRETS.status("learning-thor.zip")["loaded"] is False
                serialized = repr(job)
                assert "thor-test-secret" not in serialized

                again = n.process_source(source)
                assert again["deduplicated"] is True, again
                print("MSC_ENCRYPTED_INGEST_PASS")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_ENCRYPTED_INGEST_PASS", result.stdout)

    def test_wrong_secret_is_rejected_and_not_retained(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-decrypt-wrong-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()
            encrypted = drop / "locked.zip"
            self._make_aes_zip(encrypted)

            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
            })
            script = textwrap.dedent(
                r'''
                import pathlib
                import msc_ingest_node as n
                source = pathlib.Path(n.DROP_DIR) / "locked.zip"
                n.DECRYPTION_SECRETS.put("locked.zip", "wrong-password")
                try:
                    n.process_source(source)
                except ValueError as exc:
                    message = str(exc).lower()
                    assert "manifest" in message or "decrypt" in message or "preflight" in message, message
                else:
                    raise AssertionError("wrong decryption passphrase unexpectedly succeeded")
                assert n.DECRYPTION_SECRETS.status("locked.zip")["loaded"] is False
                assert "wrong-password" not in repr(n.STORE.list_events(limit=100))
                print("MSC_WRONG_SECRET_REJECTED")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_WRONG_SECRET_REJECTED", result.stdout)


if __name__ == "__main__":
    unittest.main()
