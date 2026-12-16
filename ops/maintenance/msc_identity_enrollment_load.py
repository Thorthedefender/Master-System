"""Synthetic bounded enrollment import/page benchmark. No real identity data."""
import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_identity_enrollment import Scope


def benchmark(rows=1000):
    if not 100<=rows<=1000:
        raise ValueError("fixture size must be 100..1000")
    with tempfile.TemporaryDirectory() as td:
        store=HumanIdentityStore(Path(td)/"identity.sqlite3")
        sources=tuple({"source_id":f"source-{i}","registration_key":f"reg-{i}",
            "consent_ref":f"consent-{i}","kind":"authorized_import","identity_kind":"entity",
            "subject_key":f"fixture-{i}","reference_ids":(),"participant_subject_keys":(),"aliases":()} for i in range(rows))
        scope=Scope("fixture-project","fixture-principal",frozenset({"import","enroll","view"}),sources)
        records=[{"source_id":s["source_id"],"registration_key":s["registration_key"],
            "kind":"entity","display_label":"Synthetic technical fixture"} for s in sources]
        imports=[]
        previews=[]
        for i in range(0,rows,100):
            bundle={"schema":"MSC-IDENTITY-ENROLLMENT-IMPORT-1.0","records":records[i:i+100]}
            t=time.perf_counter()
            preview=store.enrollment.import_preview(scope,bundle)
            previews.append((time.perf_counter()-t)*1000)
            t=time.perf_counter()
            store.enrollment.import_commit(scope,bundle,preview["preview_token"],f"batch-{i}")
            imports.append((time.perf_counter()-t)*1000)
        after=""
        seen=set()
        pages=[]
        while True:
            t=time.perf_counter()
            page=store.enrollment.page(scope,after=after,limit=100,export=True)
            pages.append((time.perf_counter()-t)*1000)
            for item in page["items"]:
                assert item["identity_id"] not in seen
                seen.add(item["identity_id"])
            after=page["next_after"]
            if after is None:
                break
        assert len(seen)==rows
        return {"schema":"MSC-IDENTITY-LOAD-1.0","synthetic_records":rows,
            "preview_median_ms":statistics.median(previews),"import_median_ms":statistics.median(imports),
            "page_median_ms":statistics.median(pages),"page_max_ms":max(pages),"unique_records":len(seen),
            "live_host_verified":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rows",type=int,default=1000)
    print(json.dumps(benchmark(p.parse_args().rows),indent=2,sort_keys=True))
