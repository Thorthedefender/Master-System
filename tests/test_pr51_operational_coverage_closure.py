"""Source-only coverage diagnostics, disposable fixtures, no server import."""
import json
import tempfile
import unittest
from pathlib import Path
from services.system.msc_master_coverage import coverage_report

SCOPE = 'exact_quoted_api_literals_not_route_execution'

class CoverageClosureTests(unittest.TestCase):
    def make_fixture(self, root, baseline=None, raw=None, source=None):
        path = root/'docs/planning/pr37/operational-coverage-baseline.json'
        path.parent.mkdir(parents=True)
        if baseline is None:
            baseline = {'schema':'MSC-MASTER-COVERAGE-BASELINE-1.0', 'source_reference_scope':SCOPE,
                        'source_refs':{name:[] for name in ('server.py','server_integrated.py','server_attention_integrated.py','server_runtime.py')}}
            baseline['source_refs']['server.py']=['/api/health']
        path.write_text(raw if raw is not None else json.dumps(baseline), encoding='utf-8')
        (root/'server.py').write_text(source if source is not None else 'if path=="/api/health": pass',encoding='utf-8')
        return baseline

    def test_gap_summary_includes_all_truncated_gaps_without_new_route_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.make_fixture(root,source='\n'.join('if path=="/api/fixture/item-%d": pass'%i for i in range(130)))
            report=coverage_report('server',root,'limit=1')
            self.assertTrue(report['gaps_truncated'])
            self.assertEqual(len(report['gaps']),100)
            self.assertEqual(sum(report['gap_reason_counts'].values()), report['gap_count'])
            self.assertEqual(report['gap_reason_counts']['unmapped_route_reference'],130)
            self.assertFalse(report['complete_project_coverage'])

    def test_incorrect_scope_holds_baseline_instead_of_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            baseline=self.make_fixture(root)
            baseline['source_reference_scope']='arbitrary'
            p=root/'docs/planning/pr37/operational-coverage-baseline.json'
            p.write_text(json.dumps(baseline),encoding='utf-8')
            r=coverage_report('server',root)
            self.assertEqual(r['review_baseline_status'],'invalid_or_unavailable')
            self.assertEqual(r['reference_count'],0)
            self.assertEqual(r['gap_reason_counts']['review_baseline_invalid_or_unavailable'],1)

    def test_invalid_or_duplicate_reference_does_not_echo_input(self):
        for refs in (['PRIVATE MARKER'], ['/api/health','/api/health'], ['/api/'+'x'*513]):
            with self.subTest(refs=refs), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                baseline=self.make_fixture(root)
                baseline['source_refs']['server.py']=refs
                (root/'docs/planning/pr37/operational-coverage-baseline.json').write_text(json.dumps(baseline),encoding='utf-8')
                r=coverage_report('server',root)
                self.assertEqual(r['review_baseline_status'],'invalid_or_unavailable')
                self.assertNotIn('PRIVATE MARKER',json.dumps(r))
                self.assertEqual(r['reference_count'],0)

    def test_duplicate_json_key_and_missing_source_map_are_invalid(self):
        valid_map={name:[] for name in ('server.py','server_integrated.py','server_attention_integrated.py','server_runtime.py')}
        valid_map['server.py']=['/api/health']
        valid=json.dumps({'schema':'MSC-MASTER-COVERAGE-BASELINE-1.0','source_reference_scope':SCOPE,'source_refs':valid_map})
        for raw in ('{"schema":"wrong",'+valid[1:],
                    json.dumps({'schema':'MSC-MASTER-COVERAGE-BASELINE-1.0','source_reference_scope':SCOPE,'source_refs':{'server.py':['/api/health']}})):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                self.make_fixture(root,raw=raw)
                r=coverage_report('server',root)
                self.assertEqual(r['review_baseline_status'],'invalid_or_unavailable')
                self.assertEqual(r['reference_count'],0)

    def test_actual_fixed_repository_report_is_bounded_and_unverified(self):
        root=Path(__file__).resolve().parents[1]
        for profile in ('server','server_integrated','server_attention_integrated','server_runtime'):
            report=coverage_report(profile,root,'limit=7')
            self.assertEqual(report['review_baseline_status'],'format_valid_not_execution_verified')
            self.assertEqual(len(report['route_references']),7)
            self.assertGreater(report['reference_count'],7)
            self.assertEqual(sum(report['gap_reason_counts'].values()),report['gap_count'])
            self.assertFalse(report['live_invocation_verified'])
            self.assertFalse(report['grants_authority'])
            self.assertFalse(report['recovery_verified'])
