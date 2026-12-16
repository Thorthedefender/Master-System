import unittest
from services.migrations.msc_pr33_coverage_audit import audit_coverage


def fixture():
    tx = []
    for n in range(544):
        tag = f"LT-AUDIT-MIG-{n+1:03d}" if n < 261 else (
            f"GAP-{n-274:03d}" if 275 <= n <= 296 else (
                f"LT-FS03-CAP-{n-60:03d}" if 322 <= n <= 543 else "other"))
        tx.append(f'- [{" " if 297 <= n <= 316 else "x"}] **{n:02d} — {tag}**')
    source = {"records": [{"path": str(n), "file_id": str(n)} for n in range(569)]}
    pat = [{"id": f"PAT-{n:03d}", "domain": "ABCDEFGHIJKL"[(n-1)//10],
            "criticality": "REQUIRED" if 61 <= n <= 80 or 91 <= n <= 100 else "BLOCKING"} for n in range(1,121)]
    return "\n".join(tx), "", source, pat


class CoverageAuditTests(unittest.TestCase):
    def test_structural_pass_not_acceptance(self):
        result = audit_coverage(*fixture())
        self.assertTrue(result['repository_structure_pass'])
        self.assertEqual(result['capability_count'], 483)
        self.assertEqual(result['open_transactions'], list(range(297,317)))
        self.assertFalse(result['release_authorized'])
        self.assertFalse(result['live_source_bytes_verified'])

    def test_duplicate_transaction_detected(self):
        build, coverage, source, pat = fixture()
        result = audit_coverage(build + '\n' + build.splitlines()[0], coverage, source, pat)
        self.assertIn(0, result['structural_defects']['duplicate_transactions'])
        self.assertFalse(result['repository_structure_pass'])

    def test_duplicate_inline_history_not_unique_implementation(self):
        build, _, source, pat = fixture()
        row = '- [x] **Transaction 14 / CAP-015 — test**'
        result = audit_coverage(build, row + '\n' + row, source, pat)
        self.assertEqual(result['duplicate_inline_receipt_transactions'], [14])
        self.assertTrue(result['repository_structure_pass'])

    def test_source_and_pat_missing(self):
        build, coverage, source, pat = fixture()
        source['records'].pop()
        pat.pop()
        result = audit_coverage(build, coverage, source, pat)
        self.assertTrue(result['structural_defects']['source_count_mismatch'])
        self.assertEqual(result['structural_defects']['missing_pat_ids'], ['PAT-120'])
        self.assertFalse(result['repository_structure_pass'])

    def test_original_pat_criticality_cannot_be_reclassified(self):
        build, coverage, source, pat = fixture()
        pat[0]["criticality"] = "REQUIRED"
        pat[60]["criticality"] = "BLOCKING"
        result = audit_coverage(build, coverage, source, pat)
        self.assertEqual(result["structural_defects"]["invalid_pat_criticality_assignments"],
                         ["PAT-001", "PAT-061"])
        self.assertFalse(result["repository_structure_pass"])

    def test_invalid_pat_domain(self):
        build, coverage, source, pat = fixture()
        pat[0]['domain'] = 'B'
        result = audit_coverage(build, coverage, source, pat)
        self.assertEqual(result['structural_defects']['invalid_pat_ids_or_domains'], ['PAT-001'])


if __name__ == '__main__':
    unittest.main()
