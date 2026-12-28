"""Synthetic copy/reopen witness for all three store entrypoints.

Run seed with exact baseline source on PYTHONPATH, verify with candidate source.
No production input paths: fixture directory must be newly created for this test.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

FILES=("calendar.db","financial.db","identity.db")
MARKER="msc-pr38-synthetic-store-continuity-v1"

def confined_fixture(path, *, seed):
    root=Path(path).resolve()
    if not root.is_dir() or not root.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError("temporary_fixture_required")
    if not root.name.startswith("msc-pr38-continuity-"):
        raise ValueError("unique_fixture_required")
    if seed and list(root.iterdir()):
        raise ValueError("empty_fixture_required")
    if not seed and (root/"fixture-marker").read_text()!=MARKER:
        raise ValueError("synthetic_marker_required")
    return root

def install_fixture_guard(root):
    def guard(event,args):
        if event.startswith(("socket.","subprocess.")) or event in ("os.system","os.exec","os.posix_spawn"):
            raise PermissionError("external_effect_forbidden")
        if event=="sqlite3.connect":
            import urllib.parse
            name=os.fsdecode(args[0])
            if name.startswith("file:"):
                uri=urllib.parse.urlsplit(name)
                if uri.netloc or uri.query!="mode=ro" or uri.fragment:
                    raise PermissionError("unexpected_database_uri")
                name=urllib.parse.unquote(uri.path)
            if not Path(name).resolve().is_relative_to(root):
                raise PermissionError("database_outside_fixture")
        if event=="open":
            file,_,flags=args
            if isinstance(file,(str,bytes,os.PathLike)) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
                if not Path(os.fsdecode(file)).resolve().is_relative_to(root):
                    raise PermissionError("write_outside_fixture")
    sys.addaudithook(guard)

def classes():
    from services.calendar.msc_calendar_store import CalendarStore
    from services.financial.msc_financial_store import FinancialStore
    from services.identity.msc_identity_store import HumanIdentityStore
    return CalendarStore,FinancialStore,HumanIdentityStore

def sha_bytes(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_snapshot(path):
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True)) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        if c.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or c.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("fixture_integrity_not_verified")
        tables=c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        rows={}
        for (name,) in tables:
            if not name.replace("_","").isalnum():
                raise ValueError("unexpected_fixture_table")
            data=c.execute(f'SELECT * FROM "{name}" LIMIT 1001').fetchall()
            if len(data)>1000:
                raise ValueError("fixture_inventory_bound_exceeded")
            encoded=json.dumps(sorted(data,key=lambda x:repr(x)),separators=(",",":"),default=str)
            rows[name]={"count":len(data),"sha256":hashlib.sha256(encoded.encode()).hexdigest()}
        return rows

def seed(root):
    (root/"fixture-marker").write_text(MARKER)
    Calendar,Financial,People=classes()
    people=People(root/"identity.db")
    ident="person-fixture-continuity"
    people.create_person("Synthetic continuity fixture","household_member",person_id=ident)
    cal=Calendar(root/"calendar.db")
    calendar=cal.create_calendar(person_id=ident,name="Synthetic calendar",timezone="UTC")
    cal.add_event(calendar_id=calendar["calendar_id"],person_id=ident,event_kind="meeting",
                  title="Synthetic event",start_at="2027-01-15T12:00:00+00:00",
                  timezone="UTC",source_kind="manual",source_ref="fixture-event")
    fin=Financial(root/"financial.db")
    account=fin.create_account(person_id=ident,name="Synthetic cash",account_type="cash",currency="USD")
    fin.add_transaction(account_id=account["account_id"],amount_minor=100,currency="USD",
                        occurred_at="2027-01-15",description="Synthetic transaction",
                        transaction_type="purchase",status="posted",source_kind="fixture",source_ref="fixture-tx")
    fin.add_obligation(person_id=ident,payee="Synthetic bill",obligation_type="bill",currency="USD",
                       amount_minor=25,source_kind="fixture",source_ref="fixture-ob",next_due_at="2027-01-16")
    facts={}
    for file in FILES:
        path=root/file
        with closing(sqlite3.connect(path)) as c:
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        facts[file]={"bytes_sha256":sha_bytes(path),"tables":read_snapshot(path)}
    (root/"baseline-receipt.json").write_text(json.dumps(facts,sort_keys=True))
    return {"status":"synthetic_baseline_seeded","stores":len(facts),
            "nonempty_tables":sum(x["count"]>0 for f in facts.values() for x in f["tables"].values())}

def replay_fixture(store,file):
    if file=="calendar.db":
        with closing(store.connect()) as c:
            calendar=c.execute("SELECT calendar_id FROM calendars WHERE person_id=?",("person-fixture-continuity",)).fetchone()[0]
        result=store.add_event(calendar_id=calendar,person_id="person-fixture-continuity",
            event_kind="meeting",title="Synthetic event",start_at="2027-01-15T12:00:00+00:00",
            timezone="UTC",source_kind="manual",source_ref="fixture-event")
        if not result.get("deduplicated"):
            raise ValueError("calendar_fixture_replay_changed")
    elif file=="financial.db":
        with closing(store.connect()) as c:
            account=c.execute("SELECT account_id FROM accounts WHERE person_id=?",("person-fixture-continuity",)).fetchone()[0]
        result=store.add_transaction(account_id=account,amount_minor=100,currency="USD",
            occurred_at="2027-01-15",description="Synthetic transaction",transaction_type="purchase",
            status="posted",source_kind="fixture",source_ref="fixture-tx")
        if not result.get("deduplicated"):
            raise ValueError("financial_fixture_replay_changed")
    else:
        # Legacy person creation is not an idempotent enrollment API.
        # Reopening must retain the explicitly selected fixture identifier.
        if store.get_person("person-fixture-continuity")["person"]["person_id"]!="person-fixture-continuity":
            raise ValueError("identity_fixture_lineage_changed")

def verify(root):
    from shutil import copyfile
    facts=json.loads((root/"baseline-receipt.json").read_text())
    candidate=root/"candidate"
    candidate.mkdir()
    restore=root/"rollback"
    restore.mkdir()
    entries={}
    for file,Store in zip(FILES,classes()):
        source=root/file
        expected=facts[file]
        if sha_bytes(source)!=expected["bytes_sha256"] or read_snapshot(source)!=expected["tables"]:
            raise ValueError("synthetic_source_changed")
        copyfile(source,candidate/file)
        Store(candidate/file)
        observed=read_snapshot(candidate/file)
        if any(observed.get(k)!=v for k,v in expected["tables"].items()):
            raise ValueError("original_fixture_rows_changed")
        reopened=Store(candidate/file)
        replay_fixture(reopened,file)
        if read_snapshot(candidate/file)!=observed:
            raise ValueError("reopen_changed_fixture")
        # Interruption of a local write must not change the already reopened copy.
        try:
            with closing(sqlite3.connect(candidate/file)) as c,c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("CREATE TABLE fixture_interrupted_write(value TEXT)")
                c.execute("INSERT INTO fixture_interrupted_write VALUES('synthetic')")
                raise RuntimeError("synthetic interruption")
        except RuntimeError:
            pass
        if read_snapshot(candidate/file)!=observed:
            raise ValueError("interrupted_fixture_write_persisted")
        copyfile(source,restore/file)
        Store(restore/file)
        restored=read_snapshot(restore/file)
        if any(restored.get(k)!=v for k,v in expected["tables"].items()):
            raise ValueError("rollback_fixture_changed")
        if sha_bytes(source)!=expected["bytes_sha256"]:
            raise ValueError("original_fixture_bytes_changed")
        entries[file]={"source_sha256":expected["bytes_sha256"],
                       "original_tables_preserved":len(expected["tables"]),
                       "reopen_preserved":True,"replay_or_identity_lineage_preserved":True,"interrupted_row_absent":True,
                       "restored_rows_preserved":True}
    return {"status":"verified_synthetic_copy_reopen_rollback","stores":entries,
            "actual_host_or_production_verified":False}

if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1] not in {"seed","verify"}:
        raise SystemExit("fixture witness requires seed|verify and unique temporary fixture root")
    mode=sys.argv[1]
    root=confined_fixture(sys.argv[2],seed=mode=="seed")
    install_fixture_guard(root)
    print(json.dumps(seed(root) if mode=="seed" else verify(root),sort_keys=True))
