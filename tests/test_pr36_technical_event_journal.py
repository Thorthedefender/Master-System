"""Synthetic event identity, ordering, recovery, and causal-chain fixtures."""
import hashlib
import json
import os
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from pathlib import Path
from unittest.mock import patch
from services.identity.msc_identity_store import HumanIdentityStore
from services.fabric import msc_technical_event_journal as ev


class EventJournalTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=HumanIdentityStore(Path(temp.name)/"events.sqlite3")
        self.token="synthetic-event-"+"x"*32
        self.grant={"project":"fixture","principal":"owner","token_sha256":hashlib.sha256(self.token.encode()).hexdigest(),
            "actions":["append","consume","view","recover","archive","lease"],"streams":[{"stream":"a","origin":"ingest","permission_ref":"fixture-a"},
                {"stream":"b","origin":"learning","permission_ref":"fixture-b"}],
            "consumers":[{"consumer":"worker","streams":["a"]}]}
        self.scope=self.authorize()

    def authorize(self,grant=None):
        with patch.dict(os.environ,{"MSC_TECHNICAL_EVENT_GRANTS":json.dumps([grant or self.grant])}):
            return ev.authorize("Bearer "+self.token,"fixture")

    def body(self,operation="op-one",occurrence="occ-one",version=0,state="running",**other):
        return {"stream":"a","operation_key":operation,"occurrence_key":occurrence,
            "expected_version":version,"event_type":"state_transition","state":state,
            "correlation":"fixture-chain","confirm":True,**other}

    def add(self,**kwargs):
        return ev.append(self.store,self.scope,self.body(**kwargs))

    def test_logical_occurrence_and_noop(self):
        first=self.add()
        self.assertTrue(self.add()["idempotent_replay"])
        replay=self.add(occurrence="occ-two")
        self.assertEqual(first["event_id"],replay["event_id"])
        self.assertEqual(replay["occurrence_disposition"],"duplicate")
        noop=self.add(operation="op-noop",occurrence="occ-noop",version=1)
        self.assertFalse(noop["scheduled"])
        self.assertEqual(noop["version"],1)
        report=ev.census(self.store,self.scope)
        self.assertEqual(report["logical_events"],1)
        self.assertEqual(report["physical_occurrence_receipts"],3)
        self.assertEqual(report["dispositions"],{"appended":1,"duplicate":1,"noop":1})

    def test_collision_stale_and_gap(self):
        self.add()
        with self.assertRaisesRegex(ValueError,"occurrence_collision"):
            self.add(state="completed")
        with self.assertRaisesRegex(ValueError,"payload_collision"):
            self.add(occurrence="occ-other",state="completed")
        with self.assertRaisesRegex(ValueError,"stale_version"):
            self.add(operation="op-old",occurrence="occ-old")
        with self.assertRaisesRegex(ValueError,"missing_predecessor"):
            self.add(operation="op-gap",occurrence="occ-gap",version=3)

    def test_consumer_order_checkpoint_restart_and_scope(self):
        a=self.add()
        b=self.add(operation="op-two",occurrence="occ-two",version=1,state="completed",parent_id=a["event_id"])
        def body(row,stream="a"):
            return {"consumer":"worker","stream":stream,"event_id":row["event_id"],"confirm":True}
        self.assertEqual(ev.consume(self.store,self.scope,body(b))["reason"],"missing_predecessor")
        self.assertEqual(ev.consume(self.store,self.scope,body(a))["checkpoint"],1)
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertEqual(ev.pending(self.store,self.scope,"worker","a")["items"][0]["event_id"],b["event_id"])
        self.assertTrue(ev.consume(self.store,self.scope,body(a))["idempotent_replay"])
        self.assertEqual(ev.consume(self.store,self.scope,body(b))["checkpoint"],2)
        self.assertEqual(ev.pending(self.store,self.scope,"worker","a")["items"],[])
        with self.assertRaises(PermissionError):
            ev.consume(self.store,self.scope,body(b,"b"))

    def test_causal_correlation_and_cycle(self):
        a=self.add()
        with self.assertRaisesRegex(ValueError,"correlation_mismatch"):
            self.add(operation="op-two",occurrence="occ-two",version=1,state="completed",
                correlation="other",parent_id=a["event_id"])
        with self.store.connect() as c:
            c.execute("UPDATE technical_fabric_event SET parent_id=event_id")
        with self.assertRaisesRegex(ValueError,"causal_cycle|event_integrity_hold"):
            self.add(operation="op-two",occurrence="occ-two",version=1,state="completed",parent_id=a["event_id"])

    def test_atomic_outbox_and_consumer_receipt_fault(self):
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fail_outbox BEFORE INSERT ON technical_fabric_outbox
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add()
        self.assertEqual(ev.census(self.store,self.scope)["logical_events"],0)
        with self.store.connect() as c:
            c.execute("DROP TRIGGER fail_outbox")
        a=self.add()
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER fail_checkpoint BEFORE INSERT ON technical_fabric_checkpoint
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        body={"consumer":"worker","stream":"a","event_id":a["event_id"],"confirm":True}
        with self.assertRaises(sqlite3.IntegrityError):
            ev.consume(self.store,self.scope,body)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM technical_fabric_consumer_receipt").fetchone()[0],0)
            c.execute("DROP TRIGGER fail_checkpoint")
        self.assertEqual(ev.consume(self.store,self.scope,body)["checkpoint"],1)

    def test_version_and_permission_boundary(self):
        with self.assertRaisesRegex(ValueError,"unsupported_fabric_event_schema"):
            self.add(schema_version="legacy")
        self.add()
        narrow=self.authorize({**self.grant,"streams":self.grant["streams"][1:],"consumers":[]})
        self.assertEqual(ev.census(self.store,narrow)["logical_events"],0)
        with self.assertRaises(PermissionError):
            ev.append(self.store,narrow,self.body())

    def test_trailing_outbox_gap(self):
        self.add()
        with self.store.connect() as c:
            c.execute("DELETE FROM technical_fabric_outbox")
        self.assertTrue(ev.pending(self.store,self.scope,"worker","a")["gap"])

    def test_loop_ceiling_release_and_alert_deduplication(self):
        with patch.object(ev,"LOOP_LIMIT",2):
            self.add()
            self.add(operation="op-two",occurrence="occ-two",version=1,state="completed")
            held=self.add(operation="op-three",occurrence="occ-three",version=2,state="running")
            self.assertEqual(held["disposition"],"loop_held")
            self.assertEqual(ev.record_alerts(self.store,self.scope,{"confirm":True})["new_alerts"],1)
            self.assertEqual(ev.record_alerts(self.store,self.scope,{"confirm":True})["new_alerts"],0)
            p=ev.loop_preview(self.store,self.scope,{"stream":"a","correlation":"fixture-chain"})
            release={"stream":"a","correlation":"fixture-chain","preview_token":p["preview_token"],
                "correction_ref":"fixture-reviewed","confirm":True}
            self.assertEqual(ev.loop_release(self.store,self.scope,release)["epoch"],1)
            self.assertEqual(self.add(operation="op-four",occurrence="occ-four",version=2,state="running")["version"],3)
            self.assertEqual(self.add(operation="op-three",occurrence="occ-three",version=2,state="running")["disposition"],"loop_held")

    def test_backpressure_and_lease_fencing(self):
        a=self.add()
        with patch.object(ev,"PENDING_LIMIT",1):
            blocked=self.add(operation="op-two",occurrence="occ-two",version=1,state="completed")
            self.assertEqual(blocked["disposition"],"backpressure")
            lease=ev.acquire_lease(self.store,self.scope,{"consumer":"worker","stream":"a","seconds":60,"confirm":True})
            body={"consumer":"worker","stream":"a","event_id":a["event_id"],"confirm":True}
            with self.assertRaises(PermissionError):
                ev.consume(self.store,self.scope,body)
            newer=ev.acquire_lease(self.store,self.scope,{"consumer":"worker","stream":"a","seconds":60,"confirm":True,
                "lease_token":lease["lease_token"]})
            with self.assertRaises(PermissionError):
                ev.consume(self.store,self.scope,{**body,"lease_token":lease["lease_token"]})
            self.assertEqual(ev.consume(self.store,self.scope,{**body,"lease_token":newer["lease_token"]})["checkpoint"],1)
            self.assertEqual(self.add(operation="op-two",occurrence="occ-two",version=1,state="completed")["version"],2)

    def test_poison_isolation_release_and_ordered_replay(self):
        self.grant["consumers"].append({"consumer":"healthy","streams":["a"]})
        self.scope=self.authorize()
        a=self.add()
        f={"consumer":"worker","stream":"a","event_id":a["event_id"],"operation_key":"fail-one","reason":"poison","confirm":True}
        self.assertEqual(ev.report_failure(self.store,self.scope,f)["state"],"dead_letter")
        self.assertTrue(ev.report_failure(self.store,self.scope,f)["idempotent_replay"])
        self.assertEqual(ev.pending(self.store,self.scope,"worker","a")["reason"],"dead_letter")
        self.assertEqual(ev.consume(self.store,self.scope,{"consumer":"healthy","stream":"a","event_id":a["event_id"],"confirm":True})["checkpoint"],1)
        key={k:f[k] for k in ("consumer","stream","event_id")}
        p=ev.failure_preview(self.store,self.scope,key)
        ev.failure_release(self.store,self.scope,{**key,"preview_token":p["preview_token"],"correction_ref":"adapter-fixed","confirm":True})
        self.assertEqual(ev.consume(self.store,self.scope,{**key,"confirm":True})["checkpoint"],1)
        self.assertTrue(ev.consume(self.store,self.scope,{**key,"confirm":True})["idempotent_replay"])

    def test_batch_fairness_and_telemetry(self):
        self.grant["consumers"][0]["streams"]=["a","b"]
        self.scope=self.authorize()
        self.add()
        self.add(operation="op-two",occurrence="occ-two",version=1,state="completed")
        self.add(stream="b",operation="op-b",occurrence="occ-b")
        for typ in ("retry","health"):
            self.add(operation="op-"+typ,occurrence="occ-"+typ,version=2,event_type=typ,state=None)
        result=ev.consume_batch(self.store,self.scope,{"consumer":"worker","streams":["a","b"],"limit":3,"confirm":True})
        self.assertEqual([r["stream"] for r in result["items"]],["a","b","a"])
        m=ev.metrics(self.store,self.scope)
        self.assertEqual(m["useful_state_transitions"],3)
        self.assertEqual(m["authorized_consumer_backlog"],0)
        self.assertEqual(ev.census(self.store,self.scope)["dispositions"]["telemetry"],2)

    def test_archive_atomic_failure_and_replay(self):
        self.add()
        with self.store.connect() as c:
            c.execute("UPDATE technical_fabric_occurrence SET created_at='2000-01-01T00:00:00.000000+00:00'")
        body={"stream":"a","cutoff":"2001-01-01T00:00:00+00:00","limit":10}
        p=ev.archive_preview(self.store,self.scope,body)
        request={**body,"preview_token":p["preview_token"],"confirm":True}
        with self.store.connect() as c:
            c.execute("""CREATE TRIGGER archive_fault BEFORE DELETE ON technical_fabric_occurrence
                BEGIN SELECT RAISE(ABORT,'fixture fault'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            ev.archive_commit(self.store,self.scope,request)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM technical_fabric_occurrence_archive").fetchone()[0],0)
            c.execute("DROP TRIGGER archive_fault")
        self.assertEqual(ev.archive_commit(self.store,self.scope,request)["archived"],1)
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertTrue(self.add()["idempotent_replay"])
        self.assertEqual(ev.census(self.store,self.scope)["physical_occurrence_receipts"],1)

    def test_concurrent_publish_logical_uniqueness(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda i:self.add(occurrence="occ-"+str(i)),range(8)))
        self.assertEqual(len({r["event_id"] for r in results}),1)
        self.assertEqual(ev.census(self.store,self.scope)["logical_events"],1)
        self.assertEqual(ev.census(self.store,self.scope)["physical_occurrence_receipts"],8)

    def test_lag_and_query_plan(self):
        a=self.add()
        with self.store.connect() as c:
            c.execute("UPDATE technical_fabric_event SET created_at='2020-01-01T00:00:00+00:00'")
        m=ev.metrics(self.store,self.scope)
        self.assertEqual(m["lag_samples"],1)
        self.assertEqual(m["lag_p50_seconds"],m["lag_p95_seconds"])
        self.assertEqual(m["oldest_unresolved_seconds"],m["lag_p95_seconds"])
        self.assertTrue(ev.index_audit(self.store,self.scope)["plans"]["event_order"])
        self.assertNotIn(a["event_id"],json.dumps(ev.audit(self.store,self.scope)))


if __name__=="__main__":
    unittest.main()
