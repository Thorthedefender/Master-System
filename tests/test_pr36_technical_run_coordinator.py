"""Synthetic full scoped pipeline and interruption fixtures. No live inputs."""
import base64
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_identity_enrollment import authorize as identity_auth, digest
from services.identity import msc_technical_relationships as links
from services.relational import msc_technical_relational_memory as rel
from services.fabric import msc_technical_semantic_memory as sem
from services.fabric import msc_technical_learning_review as learn
from services.fabric import msc_technical_event_journal as ev
from services.fabric import msc_technical_run_coordinator as run

TOKEN="synthetic-run-fixture-"+"x"*40
HEADER="Bearer "+TOKEN
PROJECT="fixture-project"
PRINCIPAL="fixture-principal"
REVISION="a"*40
READY={"ok":True,"disk_free_bytes":1024**3,"memory_available_bytes":1024**3}


def common(actions):
    return {"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"project":PROJECT,
        "principal":PRINCIPAL,"actions":actions}


def item(ident,steps,raw=b"fixture",source="manifest"):
    return {"item_id":ident,"source_id":source,"source_revision":"v1","source_sha256":hashlib.sha256(raw).hexdigest(),
        "steps":[{"stage":stage,"input":payload} for stage,payload in steps]}


def artifact(ident):
    raw=ident.encode()
    return item(ident,[("artifact",{"content_base64":base64.b64encode(raw).decode()})],raw,source=ident)


def manifest(items):
    return {"schema":run.SCHEMA,"config":run.CONFIG,"component_revision":REVISION,"cadence_seconds":5,
        "disk_reserve_bytes":run.MIN_DISK,"memory_reserve_bytes":run.MIN_MEMORY,"accelerator":"cpu","items":items}


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=HumanIdentityStore(Path(tmp.name)/"run.sqlite3")
        self.g=common(sorted(run.ACTIONS))
        self.g.update(manifest_digests=[],expires_at="9999-01-01T00:00:00+00:00")
        self.env=patch.dict(os.environ,{"MSC_TECHNICAL_RUN_COMPONENT_REVISION":REVISION})
        self.env.start()
        self.addCleanup(self.env.stop)
        resource=patch.object(run,"resources",return_value=READY)
        resource.start()
        self.addCleanup(resource.stop)

    def grant(self,*values):
        self.g["manifest_digests"]=[digest(v) for v in values]
        os.environ["MSC_TECHNICAL_RUN_GRANTS"]=json.dumps([self.g])
        self.scope=run.authorize(HEADER,PROJECT)

    def put(self,key,grant):
        os.environ[key]=json.dumps([grant])

    def start(self,value):
        p=run.plan(self.store,self.scope,{"manifest":value},HEADER)
        self.rid=p["run_id"]
        body={"manifest":value,"preview_token":p["preview_token"],"confirm":True}
        return run.start(self.store,self.scope,body,HEADER)

    def due(self):
        with self.store.connect() as c:
            c.execute("UPDATE technical_run SET next_tick_at='2000-01-01T00:00:00+00:00'")
            c.execute("UPDATE technical_run_step SET retry_at='2000-01-01T00:00:00+00:00' WHERE state='retryable'")

    def tick(self,value,limit=10):
        self.due()
        return run.tick(self.store,self.scope,{"manifest":value,"limit":limit,"confirm":True},HEADER)

    def status(self):
        return run.inventory(self.store,self.scope,self.rid)

    def control(self,action):
        body={"run_id":self.rid,"action":action,"revision":self.status()["revision"],
            "operation_key":"control-"+action+"-"+str(self.status()["revision"]),"confirm":True}
        return run.control(self.store,self.scope,body)

    def release(self,ident,ordinal):
        body={"run_id":self.rid,"item_id":ident,"ordinal":ordinal}
        p=run.recover_preview(self.store,self.scope,body)
        result=run.recover(self.store,self.scope,{**body,"preview_token":p["preview_token"],
            "worker_quiesced":True,"correction_ref":"fixture-reviewed","confirm":True})
        if result["state"]=="paused":
            self.control("resume")

    def full_fixture(self):
        raw=b'{"subject":"service-a","property":"version","value":"1.2"}'
        encoded=base64.b64encode(raw).decode()
        key={"source_id":"manifest","source_revision":"v1","occurrence_id":"one"}
        self.put("MSC_IDENTITY_ENROLLMENT_GRANTS",{**common(["enroll","review","view"]),
            "sources":[{"source_id":"manifest","kind":"authorized_import","consent_ref":"fixture-consent",
                "registration_key":"register-a","identity_kind":"entity","subject_key":"service-a"}],
            "privacy_subject_keys":[]})
        self.put("MSC_TECHNICAL_RELATIONSHIP_GRANTS",{**common(["declare","view_graph","memory_intake","memory_view","memory_review"]),
            "endpoints":[{"endpoint_id":x,"kind":"service"} for x in ("service-a","service-b")],
            "declarations":[{**key,"predicate":"depends_on","from_id":"service-a","to_id":"service-b","permission_ref":"fixture-link"}],
            "memory_grants":[{**key,"destination":"fixture-memory","permission_ref":"fixture-destination"}]})
        self.put("MSC_TECHNICAL_SEMANTIC_GRANTS",{**common(["stage","view","review"]),
            "sources":[{"source_id":"manifest","source_revision":"v1","sha256":hashlib.sha256(raw).hexdigest(),
                "source_class":"technical_manifest","format":"jsonl","permission_ref":"fixture-source",
                "retain_until":"9999-01-01","subjects":[{"id":"service-a","kind":"service"}]}]})
        lesson={"subject":"service-a","kind":"service","lesson":"check_dependency","reason":"technical_error"}
        self.put("MSC_TECHNICAL_LEARNING_GRANTS",{**common(["submit","view","review"]),
            "observations":[{**key,"lesson":lesson,"permission_ref":"fixture-learning",
                "evidence_receipt":"fixture-evidence","retain_until":"9999-01-01","confidence":.9,"impact":"read_only"}]})
        self.put("MSC_TECHNICAL_EVENT_GRANTS",{**common(["append","consume","view"]),
            "streams":[{"stream":"fixture-stream","origin":"orchestration","permission_ref":"fixture-event"}],
            "consumers":[{"consumer":"fixture-worker","streams":["fixture-stream"]}]})
        event=ev.append(self.store,ev.authorize(HEADER,PROJECT),{"stream":"fixture-stream","operation_key":"fixture-op",
            "occurrence_key":"fixture-occ","expected_version":0,"event_type":"state_transition","state":"completed",
            "correlation":"full-item","confirm":True})
        steps=[
            ("artifact",{"content_base64":encoded}),
            ("entity",{"source_id":"manifest","registration_key":"register-a","kind":"entity","display_label":"Fixture Service"}),
            ("link",{**key,"schema":"MSC-TECHNICAL-REFERENCE-1.0","kind":"service_dependency","from_id":"service-a","to_id":"service-b","confirm":True}),
            ("relational",{**key,"destination":"fixture-memory","predicate":"depends_on","from_id":"service-a","to_id":"service-b","confirm":True}),
            ("semantic",{"source_id":"manifest","source_revision":"v1","content_base64":encoded,"confirm":True}),
            ("learning",{**key,"lesson":lesson,"evidence_receipt":"fixture-evidence","confirm":True}),
            ("handoff",{"consumer":"fixture-worker","stream":"fixture-stream","event_id":event["event_id"],"confirm":True})]
        return manifest([item("full-item",steps,raw),artifact("healthy-lane")])

    def test_all_stages_and_explicit_review_continuity(self):
        value=self.full_fixture()
        self.grant(value)
        self.start(value)
        self.tick(value)
        status=self.status()
        self.assertEqual(status["counts"]["completed"],2)
        self.assertEqual(status["counts"]["held"],1)
        self.assertEqual(status["counts"]["pending"],5)
        # Only explicit owner calls may approve protected candidates.
        identity_scope=identity_auth(HEADER,PROJECT)
        candidate=self.store.enrollment.register(identity_scope,value["items"][0]["steps"][1]["input"])
        self.store.enrollment.review(identity_scope,candidate["identity_id"],"confirm",candidate["revision"],"fixture-confirm")
        self.release("full-item",1)
        self.tick(value)
        self.assertEqual(self.status()["stage_counts"]["link"],{"completed":1})
        relation_scope=links.authorize_technical(HEADER,PROJECT)
        key={"source_id":"manifest","source_revision":"v1","occurrence_id":"one","destination":"fixture-memory"}
        preview=rel.preview(self.store,relation_scope,{**key,"action":"accept"})
        rel.decide(self.store,relation_scope,{**key,"action":"accept","revision":preview["revision"],
            "preview_token":preview["preview_token"],"operation_key":"fixture-rel-accept","confirm":True})
        self.release("full-item",3)
        self.tick(value)
        semantic_scope=sem.authorize(HEADER,PROJECT)
        row=sem.inventory(self.store,semantic_scope)["items"][0]
        body={"source_id":"manifest","source_revision":"v1","candidate_id":row["candidate_id"],"action":"accept"}
        p=sem.preview(self.store,semantic_scope,body)
        sem.review(self.store,semantic_scope,{**body,"revision":p["revision"],"preview_token":p["preview_token"],"confirm":True})
        self.release("full-item",4)
        self.tick(value)
        learning_scope=learn.authorize(HEADER,PROJECT)
        row=learn.inventory(self.store,learning_scope)["items"][0]
        p=learn.preview(self.store,learning_scope,{"candidate_id":row["candidate_id"],"action":"accept"})
        learn.decide(self.store,learning_scope,{"candidate_id":row["candidate_id"],"action":"accept",
            "preview_token":p["preview_token"],"operation_key":"fixture-learn-accept","confirm":True})
        self.release("full-item",5)
        self.tick(value)
        self.assertTrue(self.status()["all_completed"])
        self.assertEqual(self.status()["counts"]["completed"],8)
        self.assertTrue(self.start(value)["idempotent_replay"])
        self.assertEqual(self.tick(value)["processed"],0)
        self.assertFalse(run.audit(self.store,self.scope,self.rid)["external_effect_verified"])

    def test_overlap_cancel_pause_and_manifest_scope(self):
        a,b=manifest([artifact("first")]),manifest([artifact("second")])
        self.grant(a,b)
        self.start(a)
        self.assertTrue(self.start(a)["idempotent_replay"])
        with self.assertRaisesRegex(ValueError,"overlap"):
            self.start(b)
        self.rid=run._run_id(self.scope,digest(a))
        self.control("pause")
        self.assertEqual(self.tick(a)["processed"],0)
        self.control("resume")
        self.control("cancel")
        self.assertEqual(self.status()["state"],"cancelled")
        changed=deepcopy(a)
        changed["cadence_seconds"]=10
        with self.assertRaises(PermissionError):
            run.plan(self.store,self.scope,{"manifest":changed},HEADER)

    def test_resource_pressure_and_recovery(self):
        value=manifest([artifact("one")])
        self.grant(value)
        self.start(value)
        with patch.object(run,"resources",return_value={"ok":False}):
            self.tick(value)
        self.assertEqual(self.status()["state"],"paused")
        self.assertEqual(self.status()["counts"],{"pending":1})
        self.control("resume")
        self.tick(value)
        self.assertTrue(self.status()["all_completed"])

    def test_network_fault_other_lane_advances_and_retry(self):
        value=manifest([artifact("a-fault"),artifact("b-healthy")])
        self.grant(value)
        self.start(value)
        original=run._classify
        def fault(store,scope,header,item,step,**kw):
            if item["item_id"]=="a-fault":
                raise ConnectionError("fixture outage")
            return original(store,scope,header,item,step,**kw)
        with patch.object(run,"_classify",side_effect=fault):
            self.tick(value)
        self.assertEqual(self.status()["counts"],{"completed":1,"retryable":1})
        self.tick(value)
        self.assertTrue(self.status()["all_completed"])

    def test_interrupted_receipt_restart_and_explicit_recovery(self):
        value=manifest([artifact("one")])
        self.grant(value)
        self.start(value)
        original=run._transition
        def interrupted(c,row,state,reason,**kwargs):
            if state=="completed":
                raise sqlite3.OperationalError("fixture interruption")
            return original(c,row,state,reason,**kwargs)
        with patch.object(run,"_transition",side_effect=interrupted):
            with self.assertRaises(sqlite3.OperationalError):
                self.tick(value)
        self.store=HumanIdentityStore(self.store.db_path)
        self.assertEqual(self.status()["counts"],{"running":1})
        self.assertEqual(self.tick(value)["reason"],"running_reservation")
        self.release("one",0)
        self.tick(value)
        self.assertTrue(self.status()["all_completed"])
        self.assertEqual(self.status()["items"][0]["attempts"],2)

    def test_expired_credential_and_corruption_hold(self):
        value=manifest([artifact("one")])
        self.grant(value)
        self.start(value)
        with patch.dict(os.environ,{"MSC_TECHNICAL_RUN_GRANTS":json.dumps([{**self.g,"expires_at":"2000-01-01T00:00:00+00:00"}])}):
            with self.assertRaises(PermissionError):
                self.tick(value)
        with self.store.connect() as c:
            c.execute("UPDATE technical_run_step SET input_digest=?",("0"*64,))
        self.assertEqual(self.status()["integrity_holds"],1)
        with self.assertRaisesRegex(ValueError,"integrity_hold"):
            self.tick(value)
        self.assertFalse(self.status()["all_completed"])

    def test_concurrent_ticks_single_logical_receipt(self):
        value=manifest([artifact("one")])
        self.grant(value)
        self.start(value)
        self.due()
        body={"manifest":value,"limit":1,"confirm":True}
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _:run.tick(self.store,self.scope,body,HEADER),range(2)))
        self.assertTrue(self.status()["all_completed"])
        self.assertEqual(self.status()["items"][0]["attempts"],1)


if __name__=="__main__":
    unittest.main()
