"""Manual synthetic before/after archive staging profile.

Uses the exact prior full-buffer reader and the actual bounded stream review.
No supplied archive/path, no restore, no disk extraction, no host claim.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, closing
import gzip
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
from time import perf_counter_ns
import tracemalloc

from services.backups import msc_backup_review_cli as cli
from services.system.msc_local_evidence_labels import labeled_local_evidence

SCHEMA="MSC-ARCHIVE-STAGING-PROFILE-1.0"


@contextmanager
def _prior_buffered(archive):
    # Exact previous expanded staging strategy; fixture comparator only.
    with gzip.GzipFile(fileobj=io.BytesIO(archive), mode="rb") as compressed:
        raw_tar=compressed.read(cli.MAX_TAR_BYTES+1)
    if len(raw_tar)>cli.MAX_TAR_BYTES:
        raise cli.ReviewError("expanded_archive_too_large")
    with tarfile.open(fileobj=io.BytesIO(raw_tar),mode="r:") as bundle:
        yield bundle


def _write_bytes():
    # Current process kernel-reported write_bytes, not disk/host telemetry.
    try:
        for line in Path("/proc/self/io").read_text().splitlines():
            key, _, value=line.partition(":")
            if key=="write_bytes":
                result=int(value.strip())
                return result if result>=0 else None
    except (OSError,ValueError):
        return None
    return None


def _profile(archive,pin,opener):
    if tracemalloc.is_tracing():
        raise ValueError("allocation_tracing_already_active")
    before=_write_bytes()
    tracemalloc.start()
    start=perf_counter_ns()
    try:
        manifest,stores,required,byte_manifest,policy=cli._review_archive(
            archive,pin,"fixture","server",_open_bundle=opener)
        duration=perf_counter_ns()-start
        _,peak=tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    after=_write_bytes()
    result_digest=hashlib.sha256(cli._canonical({
        "manifest_sha256":hashlib.sha256(manifest).hexdigest(),"stores":byte_manifest,
        "required":required,"content_policy":policy})).hexdigest()
    return {"elapsed_ns":duration,"traced_staging_peak_bytes":peak,
            "observed_process_disk_write_bytes":(after-before if before is not None and after is not None
                                                 and after>=before else None),
            "selected_store_bytes":sum(map(len,stores.values())),"result_sha256":result_digest}


def measure(ignored_mib=16):
    if type(ignored_mib) is not int or not 1<=ignored_mib<=32:
        raise ValueError("invalid_fixture_archive_size")
    with tempfile.TemporaryDirectory(prefix="msc-archive-profile-") as folder:
        root=Path(folder)
        path=root/"synthetic.tar.gz"
        with closing(sqlite3.connect(":memory:")) as c,c:
            c.execute("CREATE TABLE fixture(value INTEGER)")
            c.execute("INSERT INTO fixture VALUES(1)")
            selected=c.serialize()
        with tarfile.open(path,"w:gz") as bundle:
            for name,data in (("fixture/other/inert.bin",bytes(ignored_mib*1024*1024)),
                              ("fixture/master/master.db",selected)):
                entry=tarfile.TarInfo(name)
                entry.size=len(data)
                bundle.addfile(entry,io.BytesIO(data))
        del data
        archive=path.read_bytes()
        pin=hashlib.sha256(archive).hexdigest()
        before_files=sorted(p.name for p in root.iterdir())
        base=_profile(archive,pin,_prior_buffered)
        candidate=_profile(archive,pin,cli._stream_archive)
        preserved=path.read_bytes()==archive and sorted(p.name for p in root.iterdir())==before_files
        parity=base["result_sha256"]==candidate["result_sha256"]
        writes_known=base["observed_process_disk_write_bytes"] is not None and candidate["observed_process_disk_write_bytes"] is not None
        improved=candidate["traced_staging_peak_bytes"]<base["traced_staging_peak_bytes"]
        writes_not_increased=writes_known and candidate["observed_process_disk_write_bytes"]<=base["observed_process_disk_write_bytes"]
        return {"schema":SCHEMA,**labeled_local_evidence("archive_staging_profile"),
                "status":"measured" if parity and preserved and improved and writes_not_increased else "held",
                "fixture_unselected_bytes":ignored_mib*1024*1024,"compressed_archive_bytes":len(archive),
                "source_archive_sha256":pin,"source_and_directory_preserved":preserved,
                "complete_review_projection_parity":parity,"staging_allocation_reduced":improved,
                "process_write_observations_available":writes_known,"process_writes_not_increased":writes_not_increased,
                "baseline":base,"candidate":candidate,"disk_extraction_supported":False,
                "timing_is_instrumented_fixture_only":True,"live_host_verified":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ignored-mib",type=int,default=16)
    args=parser.parse_args(argv)
    try:
        report=measure(args.ignored_mib)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="measured" else 2


if __name__=="__main__":
    raise SystemExit(main())
