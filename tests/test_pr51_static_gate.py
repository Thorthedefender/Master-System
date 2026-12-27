"""Static-only fixture tests; no services, deployment, workflow or script execution."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from scripts import pr51_static_gate as gate


class StaticGateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def write(self,path,text):
        target=self.root/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text,encoding="utf-8")

    def test_strict_json_rejects_duplicate_key_and_nonfinite(self):
        for text in ('{"a":1,"a":2}','{"a":NaN}'):
            self.write("contract.json",text)
            with self.assertRaises(ValueError):
                gate.strict_json(self.root,"contract.json")

    def test_schema_external_reference_and_invalid_shape_rejected(self):
        basic={"$schema":"https://json-schema.org/draft/2020-12/schema",
               "type":"object","required":["schema"],"properties":{"schema":{"type":"string"}}}
        self.write("contract.json",json.dumps(basic))
        try:
            gate.check_schema(self.root,"contract.json")
        except gate.Held:
            self.skipTest("schema validator unavailable")
        basic["properties"]["schema"]["$ref"]="urn:external"
        self.write("contract.json",json.dumps(basic))
        with self.assertRaises(ValueError):
            gate.check_schema(self.root,"contract.json")

    def test_route_mapping_requires_matching_gap_and_unique_rows(self):
        item={"route":"/master","file":gate.WEB+"routes/master/index.html","normalized_prefix":True}
        route={"route_prefix":"/master","routes":[item]}
        gap={"route_prefix":"/master","source_contract":gate.ROUTES,"route_count":1,"routes":[item]}
        self.write(item["file"],"<html>fixture</html>")
        self.write(gate.ROUTES,json.dumps(route))
        self.write(gate.GAPS,json.dumps(gap))
        self.assertEqual(gate.check_routes(self.root)["declared_routes"],1)
        route["routes"].append(item)
        self.write(gate.ROUTES,json.dumps(route))
        with self.assertRaises(ValueError):
            gate.check_routes(self.root)
        self.write(gate.ROUTES,json.dumps({"route_prefix":"/master","routes":[{**item,"file":"../outside"}]}))
        with self.assertRaises(ValueError):
            gate.check_routes(self.root)

    def test_migration_literal_graph_compiles_but_cycle_or_invalid_ddl_holds(self):
        path="services/system/msc_master_startup_migrations.py"
        self.write(path,'_STEPS=(Migration("one",(),("CREATE TABLE IF NOT EXISTS x(id INTEGER)",)),)')
        self.assertEqual(gate.check_migrations(self.root)["migration_steps"],1)
        for broken in ('_STEPS=(Migration("one",("one",),("CREATE TABLE IF NOT EXISTS x(id INTEGER)",)),)',
                       '_STEPS=(Migration("one",(),("CREATE TABLE IF NOT EXISTS broken(",)),)',
                       '_STEPS=(Migration("one",(),("SELECT 1",)),)'):
            self.write(path,broken)
            with self.assertRaises((ValueError,gate.sqlite3.Error)):
                gate.check_migrations(self.root)

    def test_actual_static_shell_parser_never_runs_script(self):
        if shutil.which("bash") is None:
            self.skipTest("Bash unavailable")
        self.write("fixture.sh","printf 'fixture' > must-not-exist\n")
        self.assertFalse(gate.static_parser(self.root,"fixture.sh","shell")["script_executed"])
        self.assertFalse((self.root/"must-not-exist").exists())
        self.write("fixture.sh","if true; then\n")
        with self.assertRaisesRegex(ValueError,"syntax_rejected"):
            gate.static_parser(self.root,"fixture.sh","shell")

    def test_actual_static_JS_parser_checks_syntax_only(self):
        if shutil.which("node") is None:
            self.skipTest("Node unavailable")
        self.write("fixture.js","throw Error('this must not be evaluated');\n")
        self.assertFalse(gate.static_parser(self.root,"fixture.js","javascript")["script_executed"])
        self.write("fixture.js","function broken( {\n")
        with self.assertRaisesRegex(ValueError,"syntax_rejected"):
            gate.static_parser(self.root,"fixture.js","javascript")

    def test_missing_parser_is_held(self):
        self.write("fixture.ps1","Write-Output 'fixture'\n")
        with patch.object(gate.shutil,"which",return_value=None):
            with self.assertRaisesRegex(gate.Held,"parser_unavailable"):
                gate.static_parser(self.root,"fixture.ps1","powershell")

    def test_full_local_gate_reports_missing_parser_not_success(self):
        original=gate.shutil.which
        with patch.object(gate.shutil,"which",side_effect=lambda name: None if name=="pwsh" else original(name)):
            r=gate.check(gate.ROOT)
        self.assertEqual(r["status"],"held")
        self.assertGreaterEqual(r["counts"]["held"],4)
        self.assertEqual(r["counts"]["failed"],0)
        self.assertFalse(r["full_repository_verified"])
        self.assertFalse(r["deployment_authorized"])
        self.assertFalse(r["live_host_verified"])

