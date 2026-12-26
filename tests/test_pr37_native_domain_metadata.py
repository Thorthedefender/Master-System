import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from services.fabric import msc_native_domain_metadata as n
from services.fabric import msc_domain_reasoning as d

TOKEN="domain-fixture-"+"x"*32

class NativeDomainTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup);self.root=Path(directory.name)
        with sqlite3.connect(self.root/"human-identity.sqlite3") as con:
            con.executescript("""CREATE TABLE people(person_id TEXT PRIMARY KEY,display_name TEXT,status TEXT,updated_at TEXT);
                CREATE TABLE relationships(relationship_id TEXT PRIMARY KEY,source_person_id TEXT,target_person_id TEXT,role TEXT,permissions_json TEXT,status TEXT,updated_at TEXT);
                INSERT INTO people VALUES('actor','Actor','active','v1'),('target','Target','active','v1');
                INSERT INTO relationships VALUES('rel','actor','target','viewer','["view"]','active','v1');""")
        with sqlite3.connect(self.root/"learning-fabric.sqlite3") as con:
            con.executescript("""CREATE TABLE sources(source_id TEXT PRIMARY KEY,source_kind TEXT,source_ref TEXT,person_id TEXT,status TEXT,authorization_scope TEXT,updated_at TEXT);
                CREATE TABLE observations(observation_id TEXT PRIMARY KEY,source_id TEXT,review_state TEXT,updated_at TEXT);
                CREATE TABLE source_people(source_id TEXT,person_id TEXT);
                INSERT INTO sources VALUES('source','ingest_artifact','artifact-fixture','actor','registered','owner','v1');
                INSERT INTO observations VALUES('example','source','approved','v1');
                INSERT INTO source_people VALUES('source','actor');""")
        self.now=datetime.now(timezone.utc)
    def request(self,kind,data,actor="actor",*,source_identity=None):
        obs={d.FIELD:{"schema":d.SCHEMA,"domain":kind,"input":data}}
        g={"grant_id":"domain-one","token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
           "domain":kind,"input_sha256":d.digest(data),"actor_person_id":actor,
           "expires_at":(self.now+timedelta(minutes=5)).isoformat()}
        if kind=="learning":
            g[n.LEARNING_SOURCE_FIELD]=source_identity or n.learning_source_identity("ingest_artifact","artifact-fixture")
        env={n.ENV:json.dumps([g])}
        pin=n.authorize(obs,{n.HEADER:"Bearer "+TOKEN},environ=env,now=self.now)
        return obs,env,pin
    def read(self,request,entrypoint="server_runtime"):
        obs,env,pin=request
        return n.read(obs,True,self.root,entrypoint,pin,environ=env,now=self.now)
    def test_identity_exact_metadata_and_no_profile(self):
        req=self.request("identity",{"person_ref":"target","reported_identity":"Target"})
        r=self.read(req);p=r["native_evidence"]["projection"]
        self.assertTrue(p["reported_label_matches_record"]);self.assertFalse(p["identity_confirmed"])
        self.assertNotIn("Target",json.dumps(r))
        cycle={"observations":req[0],"context_manifest":{"scope_admission_checked":True},"evidence":{"domain_adapter":r}}
        self.assertEqual(d.verify_cycle_domain(cycle),r)
    def test_native_acl_revocation_denies(self):
        req=self.request("identity",{"person_ref":"target","reported_identity":"Target"})
        self.read(req)
        with sqlite3.connect(self.root/"human-identity.sqlite3") as con:
            con.execute("UPDATE relationships SET status='archived'")
        with self.assertRaises(PermissionError):self.read(req)
    def test_grant_does_not_cover_another_exact_reference(self):
        req=self.request("identity",{"person_ref":"target","reported_identity":"Target"})
        obs,env,pin=req
        obs[d.FIELD]["input"]["person_ref"]="actor"
        with self.assertRaises(PermissionError):self.read(req)
    def test_relationship_metadata_is_not_accepted_edge(self):
        r=self.read(self.request("relational",{"source_id":"actor","target_id":"target","predicate":"viewer"}))
        self.assertTrue(r["native_evidence"]["projection"]["active_record_present"])
        self.assertFalse(r["relationship_accepted"])
    def test_learning_metadata_only_and_owner_scope(self):
        req=self.request("learning",{"example_ref":"example","reported_outcome":"success"})
        self.assertEqual(self.read(req)["native_evidence"]["projection"]["review_state"],"approved")
        with sqlite3.connect(self.root/"learning-fabric.sqlite3") as con:
            con.execute("INSERT INTO source_people VALUES('source','target')")
        with self.assertRaises(PermissionError):self.read(req)
    def test_operational_registry_not_live_health(self):
        req=self.request("operational",{"component_ref":"master.component-contracts","reported_status":"healthy"})
        p=self.read(req,"server_integrated")["native_evidence"]["projection"]
        self.assertTrue(p["registered"]);self.assertFalse(p["live_health_verified"])
    def test_lower_layer_denies_identity(self):
        with self.assertRaises(PermissionError):
            self.read(self.request("identity",{"person_ref":"target","reported_identity":"Target"}),"server_integrated")
    def test_missing_or_revoked_grant_before_native_read(self):
        obs,env,pin=self.request("identity",{"person_ref":"target","reported_identity":"Target"})
        for e,p in (({},pin),(env,None)):
            with self.assertRaises(PermissionError):self.read((obs,e,p))
    def test_reported_projection_tampering_rejected(self):
        req=self.request("identity",{"person_ref":"target","reported_identity":"Target"})
        r=self.read(req);r["native_evidence"]["projection"]["identity_confirmed"]=True
        with self.assertRaises(ValueError):n.verify_native(d.inspect(req[0],True),r)

    def test_learning_grant_without_source_identity_is_denied(self):
        obs,env,_=self.request("learning",{"example_ref":"example","reported_outcome":"success"})
        grant=json.loads(env[n.ENV])[0]
        del grant[n.LEARNING_SOURCE_FIELD]
        env[n.ENV]=json.dumps([grant])
        with self.assertRaises(PermissionError):
            n.authorize(obs,{n.HEADER:"Bearer "+TOKEN},environ=env,now=self.now)

    def test_learning_source_swap_denied_despite_same_observation(self):
        req=self.request("learning",{"example_ref":"example","reported_outcome":"success"})
        self.read(req)
        with sqlite3.connect(self.root/"learning-fabric.sqlite3") as con:
            con.execute("UPDATE sources SET source_ref='replacement-artifact' WHERE source_id='source'")
        with self.assertRaises(PermissionError):
            self.read(req)

    def test_learning_source_status_rechecked(self):
        req=self.request("learning",{"example_ref":"example","reported_outcome":"success"})
        self.read(req)
        with sqlite3.connect(self.root/"learning-fabric.sqlite3") as con:
            con.execute("UPDATE sources SET status='superseded' WHERE source_id='source'")
        with self.assertRaises(PermissionError):
            self.read(req)

    def test_learning_source_fence_shared_across_observations_and_revisions(self):
        from services.fabric import msc_source_withdrawal as w
        from services.fabric.msc_context_manifest import ContextHold
        first=self.read(self.request("learning",{"example_ref":"example","reported_outcome":"success"}))
        with sqlite3.connect(self.root/"learning-fabric.sqlite3") as con:
            con.execute("UPDATE sources SET updated_at='v2' WHERE source_id='source'")
            con.execute("INSERT INTO observations VALUES('other','source','pending','v2')")
        second=self.read(self.request("learning",{"example_ref":"other","reported_outcome":"unknown"}))
        identity=n.learning_source_identity("ingest_artifact","artifact-fixture")
        key=w.key("learning_source",identity)
        self.assertNotEqual(first["native_evidence"]["source_revision_sha256"],second["native_evidence"]["source_revision_sha256"])
        self.assertEqual(first["native_evidence"][n.LEARNING_SOURCE_FIELD],identity)
        self.assertEqual(second["native_evidence"][n.LEARNING_SOURCE_FIELD],identity)
        self.assertIn(key,w.domain_keys(first));self.assertIn(key,w.domain_keys(second))
        self.assertNotIn("artifact-fixture",json.dumps(first))
        with sqlite3.connect(self.root/"cycles.sqlite") as con:
            con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);"+w.DDL)
            con.execute("BEGIN IMMEDIATE")
            deps={"dependencies":[],"world_revision":None,"rule_revision":"a"*64}
            for cid,receipt in (("first",first),("second",second)):
                con.execute("INSERT INTO cognitive_cycles VALUES(?)",(cid,))
                w.register(con,cid,w.manifest(deps,receipt))
            grant={"grant_id":"source-withdrawal","operator":"owner","source_key":key,
                "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
                "expires_at":(self.now+timedelta(minutes=5)).isoformat()}
            w.withdraw(con,"learning_source",identity,TOKEN,self.now,environ={w.ENV:json.dumps([grant])})
            self.assertEqual(w.affected(con,"learning_source",identity)["cycle_ids"],["first","second"])
            for receipt in (first,second):
                with self.assertRaises(ContextHold):
                    w.require_keys(con,w.domain_keys(receipt))

    def test_legacy_learning_receipt_is_audit_only(self):
        req=self.request("learning",{"example_ref":"example","reported_outcome":"success"})
        r=self.read(req)
        e=r["native_evidence"]
        del e[n.LEARNING_SOURCE_FIELD]
        e["receipt_sha256"]=d.digest({k:v for k,v in e.items() if k!="receipt_sha256"})
        self.assertEqual(n.verify_native(d.inspect(req[0],True),r),r)
        self.assertNotEqual(self.read(req),r)
