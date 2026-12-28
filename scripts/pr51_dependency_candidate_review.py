"""Manual, read-only review of exact proposed dependency wheels; no install/build."""
from __future__ import annotations

import argparse
from email import policy
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import compatible_tags, cpython_tags, parse_tag
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/planning/pr37-follow-up/DEPENDENCY_CANDIDATE_20261227.json"
MANIFEST_SHA = "1e71c0454e5684861e8547e8b39d80ea150d4ead93b818d66aeaa1e135cacec0"
MAX_WHEEL = 20 * 1024 * 1024
MAX_META = 1024 * 1024
EXPECTED = {"connector": ("3.13", {"cryptography", "cffi", "pycparser"}),
            "ingest": ("3.12", {"pyzipper", "pycryptodomex"})}
SHA = re.compile(r"[0-9a-f]{64}")
FILE = re.compile(r"[A-Za-z0-9_.+-]+\.whl")


def _unique(pairs):
    o = {}
    for key, val in pairs:
        if key in o:
            raise ValueError("duplicate_manifest_key")
        o[key] = val
    return o


def parse_manifest(raw, expected_sha=MANIFEST_SHA):
    if (type(raw) is not bytes or len(raw) > 65536
            or hashlib.sha256(raw).hexdigest() != expected_sha):
        raise ValueError("manifest_pin_mismatch")
    manifest = json.loads(raw, object_pairs_hook=_unique)
    if (type(manifest) is not dict or manifest.get("schema") != "MSC-PR51-PROPOSED-DEPENDENCY-CANDIDATE-1.0"
            or manifest.get("candidate_not_deployed") is not True
            or set(manifest.get("lanes", {})) != set(EXPECTED)):
        raise ValueError("manifest_shape")
    for lane, (python, names) in EXPECTED.items():
        row = manifest["lanes"][lane]
        packages = row.get("packages")
        if row.get("python") != python or type(packages) is not list or len(packages) != len(names):
            raise ValueError("lane_shape")
        if not all(type(p) is dict and type(p.get("name")) is str for p in packages) or {p["name"] for p in packages} != names:
            raise ValueError("package_set_mismatch")
        for p in packages:
            if (type(p.get("filename")) is not str or not FILE.fullmatch(p["filename"])
                    or type(p.get("sha256")) is not str or not SHA.fullmatch(p["sha256"])
                    or type(p.get("size")) is not int or not 0 < p["size"] <= MAX_WHEEL
                    or p.get("registry_yanked") is not False or p.get("registry_advisory_ids") != []):
                raise ValueError("package_identity_invalid")
    return manifest


def target(python):
    version = tuple(map(int, python.split(".")))
    platforms = ["manylinux2014_x86_64", "manylinux_2_17_x86_64"]
    tags = set(cpython_tags(version, platforms=platforms))
    tags.update(compatible_tags(version, interpreter="cp" + "".join(map(str, version)), platforms=platforms))
    env = default_environment()
    env.update(python_version=python, python_full_version=python+".0",
               implementation_name="cpython", platform_python_implementation="CPython",
               sys_platform="linux", platform_system="Linux", platform_machine="x86_64", extra="")
    return tags, env


def applicable(raw, env):
    out = {}
    for item in raw or []:
        req = Requirement(item)
        if req.marker is not None and not req.marker.evaluate(env):
            continue
        name = canonicalize_name(req.name)
        if name in out or req.url or req.extras:
            raise ValueError("unsupported_dependency")
        out[name] = str(req.specifier)
    return out


def verify_wheel(directory, package, python):
    filename = package.get("filename")
    if type(filename) is not str or not FILE.fullmatch(filename):
        raise ValueError("invalid_wheel_name")
    path = directory / filename
    if path.is_symlink() or not path.is_file() or path.stat().st_size != package["size"]:
        raise ValueError("missing_or_wrong_wheel_size")
    if not 0 < package["size"] <= MAX_WHEEL:
        raise ValueError("wheel_size_limit")
    with path.open("rb") as stream:
        b = stream.read(MAX_WHEEL + 1)
    if len(b) != package["size"] or hashlib.sha256(b).hexdigest() != package["sha256"]:
        raise ValueError("artifact_hash_mismatch")
    tags, env = target(python)
    name, version, _, filename_tags = parse_wheel_filename(filename)
    if name != package["name"] or str(version) != package["version"] or not (tags & filename_tags):
        raise ValueError("wheel_identity_or_target")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        members = z.infolist()
        paths = [m.filename for m in members]
        if (len(paths) > 10000 or len(paths) != len(set(paths)) or any(
                PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts
                or "\\" in n for n in paths)):
            raise ValueError("wheel_member_invalid")
        def read_metadata(suffix):
            found = [m for m in members if m.filename.endswith(".dist-info/" + suffix)]
            if len(found) != 1 or found[0].file_size > MAX_META:
                raise ValueError("wheel_metadata_invalid")
            with z.open(found[0]) as stream:
                data = stream.read(MAX_META + 1)
            if len(data) > MAX_META:
                raise ValueError("wheel_metadata_limit")
            return BytesParser(policy=policy.default).parsebytes(data)
        meta = read_metadata("METADATA")
        wheel = read_metadata("WHEEL")
    if (canonicalize_name(meta["Name"] or "") != package["name"] or
            meta["Version"] != package["version"]):
        raise ValueError("metadata_identity_mismatch")
    if meta["Requires-Python"] and not SpecifierSet(meta["Requires-Python"]).contains(python + ".0"):
        raise ValueError("python_version_incompatible")
    wheel_tags = {tag for line in wheel.get_all("Tag", []) for tag in parse_tag(line)}
    if wheel_tags != set(filename_tags) or not (tags & wheel_tags):
        raise ValueError("metadata_target_mismatch")
    deps = applicable(meta.get_all("Requires-Dist"), env)
    if deps != applicable(package["applicable_requirements"], env):
        raise ValueError("metadata_dependency_mismatch")
    return deps


def review(directory, raw, expected_sha=MANIFEST_SHA):
    manifest = parse_manifest(raw, expected_sha)
    results = []
    for lane, group in manifest["lanes"].items():
        versions = {p["name"]: p["version"] for p in group["packages"]}
        for p in group["packages"]:
            row = {"lane": lane, "name": p["name"], "version": p["version"], "status": "held"}
            try:
                deps = verify_wheel(Path(directory), p, group["python"])
                if not all(name in versions and SpecifierSet(spec).contains(versions[name])
                           for name, spec in deps.items()):
                    raise ValueError("transitive_lock_unverified")
                row["status"] = "verified_candidate_bytes_metadata"
            except (ValueError, OSError, zipfile.BadZipFile, KeyError, TypeError):
                row["reason"] = "candidate_artifact_or_metadata_held"
            results.append(row)
    verified = all(r["status"] == "verified_candidate_bytes_metadata" for r in results)
    return {"schema": "MSC-PR51-DEPENDENCY-CANDIDATE-REVIEW-1.0",
            "status": "candidate_bytes_metadata_verified" if verified else "held",
            "candidate_only": True, "artifact_build_provenance_verified": False,
            "base_image_identity_verified": False, "installation_performed": False,
            "activation_authorized": False, "packages": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = review(args.wheel_dir, MANIFEST.read_bytes())
    except (OSError, ValueError, TypeError, KeyError):
        print('{"status":"held","reason":"candidate_review_denied"}')
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "candidate_bytes_metadata_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
