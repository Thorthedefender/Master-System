"""PR37-037: actual native health read function, no application startup."""
import ast,json,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from services.system.msc_master_startup_migrations import BASE,apply_startup_migrations
from services.system.msc_master_record_integrity import inspect_record,strict_object

class NativeHealthIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)
        source=(Path(__file__).resolve().parents[1]/"server.py").read_text()
        definitions=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="latest_health"]
        self.assertEqual(len(definitions),1)
        ns={"sqlite3":sqlite3,"closing":closing,"DB":self.path,"inspect_record":inspect_record,"strict_object":strict_object}
        exec(compile(ast.Module(body=definitions,type_ignores=[]),"<native-health-read>","exec"),ns)
        self.read=ns["latest_health"]

    def seed(self,declared,checks,run_status="healthy"):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("INSERT INTO health_runs VALUES(?,?,?,?,?)",("fixture","date",run_status,json.dumps(declared),1))
            for i,(status,evidence) in enumerate(checks):
                c.execute("INSERT INTO health_checks VALUES(?,?,?,?,?,?,?,?,?)",
                    (f"fixture-{i}","fixture","date",f"name-{i}",status,"info","target","message",evidence))

    def test_matching_actual_native_summary_verified_without_writes(self):
        self.seed({"checks":2,"passed":2,"warnings":0,"failures":0},[("pass","{}"),("pass","{}")])
        before=self.path.read_bytes()
        data=self.read()
        self.assertEqual(data["status"],"validated")
        self.assertTrue(data["summary_integrity_verified"])
        self.assertEqual(len(data["checks"]),2)
        self.assertEqual(self.path.read_bytes(),before)

    def test_missing_wrong_count_never_displays_validated_parent(self):
        self.seed({"checks":2,"passed":2,"warnings":0,"failures":0},[("pass","{}")])
        result=self.read()
        self.assertIsNone(result["run"])
        self.assertEqual(result["reason"],"health_summary_does_not_match_checks")
        self.assertFalse(result["summary_integrity_verified"])
        self.assertEqual(result["checks"][0]["integrity_status"],"validated")

    def test_held_check_preserves_unaffected_shape_never_claims_parent_health(self):
        self.seed({"checks":2,"passed":2,"warnings":0,"failures":0},[("pass","{}"),("pass","private-fixture-marker")])
        result=self.read()
        self.assertIsNone(result["run"])
        self.assertEqual(result["quarantined_check_count"],1)
        self.assertFalse(result["summary_integrity_verified"])
        self.assertEqual([r["integrity_status"] for r in result["checks"]],["validated","quarantined"])
        self.assertNotIn("private-fixture-marker",repr(result))

    def test_limited_scope_does_not_claim_whole_summary(self):
        self.seed({"checks":2,"passed":2,"warnings":0,"failures":0},[("pass","{}"),("pass","{}")])
        result=self.read(limit=1)
        self.assertEqual(result["status"],"partial_scope")
        self.assertIsNone(result["run"])
        self.assertFalse(result["summary_integrity_verified"])
        self.assertEqual(result["total_check_count"],2)
        self.assertEqual(len(result["checks"]),1)

    def test_null_or_malformed_run_does_not_substitute_historical_success(self):
        self.assertIsNone(self.read())
        self.seed({"checks":1,"passed":0,"warnings":0,"failures":0},[])
        result=self.read()
        self.assertEqual(result["status"],"integrity_held")
        self.assertEqual(result["checks"],[])
        self.assertFalse(result["summary_integrity_verified"])

    def test_read_limits_reject_before_opening_and_missing_store_not_created(self):
        db=self.read.__globals__["DB"]=self.path.parent/"missing"/"master.db"
        for limit in (False,0,2001,"2"):
            with self.assertRaises(ValueError):
                self.read(limit=limit)
            self.assertFalse(db.exists())
        with self.assertRaises(sqlite3.OperationalError):
            self.read()
        self.assertFalse(db.exists())
