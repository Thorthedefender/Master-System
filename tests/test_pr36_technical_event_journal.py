"""Synthetic event identity, ordering, recovery, and causal-chain fixtures."""
import hashlib
import json
import os
import sqlite3
import tempfile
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
            "actions":["append","consume","view"],"streams":[{"stream":"a","origin":"ingest","permission_ref":"fixture-a"},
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
        with self.assertRaisesRegex(ValueError,"causal_cycle"):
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


if __name__=="__main__":
    unittest.main()
