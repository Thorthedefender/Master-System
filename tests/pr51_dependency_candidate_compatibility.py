"""Manual candidate-only third-party interoperability fixtures; no MSC imports."""
import argparse
import importlib.metadata
import io
import pathlib
import shutil
import sys
import unittest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", choices=("connector", "ingest"), required=True)
    lane = parser.parse_args().lane
    expected = ({"cryptography":"51.0.1","cffi":"2.1.1","pycparser":"3.12"}
                if lane == "connector" else {"pyzipper":"0.4.0","pycryptodomex":"3.24.2"})
    if sys.version_info[:2] != ((3,13) if lane=="connector" else (3,12)):
        raise SystemExit("Required isolated candidate interpreter unavailable")
    if any(importlib.metadata.version(name) != version for name,version in expected.items()):
        raise SystemExit("Exact isolated candidate versions required")
    violations, architecture = [], []
    def guard(event, args):
        if event == "subprocess.Popen":
            exe, argv, _, _ = args
            if (lane == "ingest" and shutil.which(exe) == shutil.which("file")
                    and len(argv) == 3 and argv[1] == "-b"
                    and pathlib.Path(argv[2]).resolve() == pathlib.Path(sys.executable).resolve()):
                architecture.append("fixed interpreter architecture check")
                return
            violations.append(event)
            raise RuntimeError("Unexpected process")
        if event.startswith(("socket.","os.exec","os.spawn","os.system")) or (
                event=="import" and args[0].split(".")[0] in (
                    "services","server","server_runtime","server_integrated","server_attention_integrated")):
            violations.append(event)
            raise RuntimeError("Forbidden fixture effect")
    sys.addaudithook(guard)
    if lane == "connector":
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        class Tests(unittest.TestCase):
            def test_exact_versions(self):
                self.assertEqual({name:importlib.metadata.version(name) for name in expected},expected)
            def test_disposable_signature_roundtrip(self):
                key=ec.generate_private_key(ec.SECP256R1())
                data=b"isolated compatibility fixture"
                sig=key.sign(data,ec.ECDSA(hashes.SHA256()))
                pub=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
                serialization.load_pem_public_key(pub).verify(sig,data,ec.ECDSA(hashes.SHA256()))
            def test_public_serialization(self):
                key=ec.generate_private_key(ec.SECP256R1())
                a=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
                b=serialization.load_der_public_key(a).public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
                self.assertEqual(a,b)
    else:
        import pyzipper
        class Tests(unittest.TestCase):
            def test_exact_versions(self):
                self.assertEqual({name:importlib.metadata.version(name) for name in expected},expected)
            def test_disposable_archive_roundtrip(self):
                payload=b"synthetic archive compatibility fixture"
                vault=io.BytesIO()
                with pyzipper.AESZipFile(vault,"w",compression=pyzipper.ZIP_DEFLATED,encryption=pyzipper.WZ_AES) as z:
                    z.setpassword(b"fixture-only-not-a-real-secret")
                    z.writestr("fixture.txt",payload)
                vault.seek(0)
                with pyzipper.AESZipFile(vault,"r") as z:
                    z.setpassword(b"fixture-only-not-a-real-secret")
                    self.assertEqual(z.read("fixture.txt"),payload)
                    self.assertEqual(z.namelist(),["fixture.txt"])
            def test_regular_archive_compatibility(self):
                import zipfile
                b=io.BytesIO()
                with zipfile.ZipFile(b,"w") as z:z.writestr("fixture.txt",b"plain fixture")
                b.seek(0)
                with pyzipper.AESZipFile(b) as z:self.assertEqual(z.read("fixture.txt"),b"plain fixture")
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    print("lane",lane,"python",sys.version.split()[0],"tests",result.testsRun,
          "architecture_checks",len(architecture),"forbidden",len(violations))
    return 0 if result.wasSuccessful() and not violations and not result.skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
