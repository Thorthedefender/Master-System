import unittest
from services.fabric.msc_plan_preferences import assess,SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL
from services.fabric.msc_plan_graph import SCHEMA as GRAPH

def fixture():
    def step(key,required,deps):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
            "capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}
    return {"goal_contract":{"schema":GOAL,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[step("a",False,[]),step("b",True,["a"]),step("c",False,["b"])]},
        "plan_preferences":{"schema":SCHEMA,"current":[{"step_id":"c","prefer":False,"weight":10,"revision":1}],
        "historical":[{"step_id":"c","prefer":True,"weight":100,"revision":20}]},"ready":True}
def run(o,scoped=True):return assess("Assess evidence",o,[],scoped)
class PreferenceTests(unittest.TestCase):
    def test_current_precedes_higher_historical_revision(self):
        r=run(fixture())
        self.assertFalse(r["effective"][0]["prefer"])
        self.assertTrue(r["overrides"][0]["changed"])
    def test_historical_only_is_held(self):
        o=fixture();o["plan_preferences"]["current"]=[]
        r=run(o);self.assertEqual(r["effective"],[])
        self.assertEqual(r["held"][0]["reason"],"historical_preference_unverified")
    def test_mandatory_dependency_cannot_be_excluded(self):
        o=fixture();o["plan_preferences"]["current"][0]["step_id"]="a"
        r=run(o)
        self.assertIn("mandatory_step_cannot_be_excluded",[x["reason"] for x in r["held"]])
    def test_unadmitted_scope_held(self):
        r=run(fixture(),False)
        self.assertEqual(r["effective"],[])
        self.assertTrue(r["review_hold"])
    def test_bad_weights_and_unknown_fields(self):
        for weight in (True,0,101,1.5):
            o=fixture();o["plan_preferences"]["current"][0]["weight"]=weight
            with self.assertRaises(ValueError):run(o)
        o=fixture();o["plan_preferences"]["current"][0]["may_execute"]=True
        with self.assertRaises(ValueError):run(o)
    def test_duplicate_preference_rejected(self):
        o=fixture();o["plan_preferences"]["current"]*=2
        with self.assertRaises(ValueError):run(o)
    def test_no_preference_contract_no_hold(self):
        o=fixture();del o["plan_preferences"]
        self.assertFalse(run(o)["review_hold"])
    def test_no_owner_or_authority_inferred(self):
        r=run(fixture())
        self.assertFalse(r["owner_identity_verified"])
        self.assertFalse(r["hard_constraints_changed"])
        self.assertFalse(r["execution_allowed"])

    def test_authenticated_current_preference_is_persistent_without_dispatch(self):
        import sqlite3,json,hashlib
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_plan_preferences import DDL,OWNER_ENV,OWNER_ACTION,owner_authorize,attest
        from services.fabric.msc_plan_revision import snapshot
        o=fixture()
        cycle={"cycle_id":"cycle-a","runtime_context":{"run_id":"run-a","project":"legacy-shared",
            "principal":"owner","policy_revision":"v1"},"goal":"Assess evidence","observations":o,"constraints":[],
            "context_manifest":{"scope_admission_checked":True},"candidate_plan":[],
            "evidence":{"plan_graph":__import__("services.fabric.msc_plan_graph",fromlist=["validate"]).validate("Assess evidence",o,[],True),
                "plan_alternatives":{},"plan_feasibility":{},"plan_preferences":run(o)}}
        cycle["evidence"]["plan_revision"]=snapshot(cycle)
        pref=cycle["evidence"]["plan_preferences"]
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        token="preference-test-"+("X"*32)
        grant={"cycle_id":"cycle-a","revision_sha256":cycle["evidence"]["plan_revision"]["revision_sha256"],
            "pref_sha256":pref["preference_sha256"],"grant_id":"g1","owner":"owner",
            "token_sha256":hashlib.sha256(token.encode()).hexdigest(),
            "expires_at":(now+timedelta(minutes=10)).isoformat()}
        body={"cycle_id":grant["cycle_id"],"revision_sha256":grant["revision_sha256"],
            "pref_sha256":grant["pref_sha256"],"action":OWNER_ACTION}
        auth=owner_authorize({"Authorization":"Bearer "+token},body,environ={OWNER_ENV:json.dumps([grant])},now=now)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.execute(DDL)
            con.execute("INSERT INTO cognitive_cycles VALUES('cycle-a')")
            receipt=attest(con,cycle,auth,now)
            self.assertEqual(receipt,attest(con,cycle,auth,now))
            self.assertFalse(receipt["execution_allowed"])
            self.assertTrue(receipt["current_precedence_preserved"])
            self.assertFalse(pref["effective"][0]["prefer"])
            modified={**grant,"pref_sha256":"0"*64}
            with self.assertRaises(PermissionError):attest(con,cycle,modified,now)
    def test_owner_grant_must_be_current_and_exact(self):
        import json,hashlib
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_plan_preferences import OWNER_ENV,OWNER_ACTION,owner_authorize
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        token="preference-test-"+("X"*32)
        body={"cycle_id":"a","revision_sha256":"1"*64,"pref_sha256":"2"*64,"action":OWNER_ACTION}
        grant={**{k:v for k,v in body.items() if k!="action"},"owner":"owner","grant_id":"g",
            "token_sha256":hashlib.sha256(token.encode()).hexdigest(),
            "expires_at":(now+timedelta(seconds=1)).isoformat()}
        for headers,stamp in (({},now),({"Authorization":"Bearer "+token},now+timedelta(seconds=2)),
                               ({"Authorization":"Bearer "+"Z"*40},now)):
            with self.assertRaises(PermissionError):
                owner_authorize(headers,body,environ={OWNER_ENV:json.dumps([grant])},now=stamp)

    def test_durable_history_current_preference_overrides_prior_owner_attestation(self):
        import sqlite3,json
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_plan_preferences import DDL,attest,history
        from services.fabric import msc_plan_revision as ledger
        from services.fabric.msc_plan_graph import validate
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        def candidate(cid,prefer):
            o=fixture();o["plan_preferences"]["current"][0]["prefer"]=prefer
            if cid=="old":
                o["plan_preferences"]["historical"].append({"step_id":"b","prefer":True,"weight":5,"revision":1})
            c={"cycle_id":cid,"runtime_context":{"run_id":"run-"+cid,"project":"legacy-shared","principal":"owner","policy_revision":"v1"},
                "goal":"Assess evidence","observations":o,"constraints":[],"context_manifest":{"scope_admission_checked":True},
                "candidate_plan":[],"evidence":{"plan_graph":validate("Assess evidence",o,[],True),"plan_alternatives":{},
                    "plan_feasibility":{},"plan_preferences":run(o)}}
            c["evidence"]["plan_revision"]=ledger.snapshot(c)
            grant={"cycle_id":cid,"revision_sha256":c["evidence"]["plan_revision"]["revision_sha256"],
                "pref_sha256":c["evidence"]["plan_preferences"]["preference_sha256"],"grant_id":"grant-"+cid,
                "owner":"owner","token_sha256":"a"*64,"expires_at":(now+timedelta(minutes=5)).isoformat()}
            return c,grant
        old,old_grant=candidate("old",True);new,new_grant=candidate("new",False)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT)")
            con.execute(DDL);con.execute(ledger.DDL)
            for c in (old,new):
                con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",(c["cycle_id"],json.dumps(c)))
                ledger.register(con,c)
            attest(con,old,old_grant,now)
            report=history(con,new,new_grant,now+timedelta(seconds=1))
            self.assertEqual(report["current_override_step_ids"],["c"])
            self.assertEqual(report["historical_suggestions"],[])
            self.assertFalse(report["historical_automatically_applied"])
            self.assertEqual(history(con,new,{**new_grant,"owner":"other"},now)["current_override_step_ids"],[])
