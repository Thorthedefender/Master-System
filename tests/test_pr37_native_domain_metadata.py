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
            con.executescript("""CREATE TABLE sources(source_id TEXT PRIMARY KEY,person_id TEXT,status TEXT,authorization_scope TEXT,updated_at TEXT);
                CREATE TABLE observations(observation_id TEXT PRIMARY KEY,source_id TEXT,review_state TEXT,updated_at TEXT);
                CREATE TABLE source_people(source_id TEXT,person_id TEXT);
                INSERT INTO sources VALUES('source','actor','registered','owner','v1');
                INSERT INTO observations VALUES('example','source','approved','v1');
                INSERT INTO source_people VALUES('source','actor');""")
        self.now=datetime.now(timezone.utc)
    def request(self,kind,data,actor="actor"):
        obs={d.FIELD:{"schema":d.SCHEMA,"domain":kind,"input":data}}
        g={"grant_id":"domain-one","token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
           "domain":kind,"input_sha256":d.digest(data),"actor_person_id":actor,
           "expires_at":(self.now+timedelta(minutes=5)).isoformat()}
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
