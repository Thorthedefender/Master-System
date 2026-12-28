"""Manual evidence summaries only; no incident service or action."""
import copy
import io
import json
import unittest

from services.system import msc_declared_fault_occurrence_review as review

def row(subsystem="INGEST",fault="REGRESSION_FAILURE",reproduction="UNCONFIRMED",impact="UNKNOWN"):
    return {"subsystem":subsystem,"fault_kind":fault,"reproduction":reproduction,"declared_impact":impact}

class ManualOccurrenceReviewTests(unittest.TestCase):
    def test_repeated_declarations_counted_with_distinct_changes(self):
        result=review.review_declarations([row(),row(impact="HIGH",reproduction="REPRODUCED"),row()])
        self.assertEqual(result["declared_report_count"],3)
        self.assertEqual(len(result["groups"]),1)
        group=result["groups"][0]
        self.assertEqual(group["occurrence_count"],3)
        self.assertEqual(group["reproduction_counts"],{"REPRODUCED":1,"UNCONFIRMED":2})
        self.assertEqual(group["declared_impact_counts"],{"HIGH":1,"UNKNOWN":2})
        self.assertFalse(result["incident_identity_verified"])
        self.assertFalse(result["escalation_performed"])

    def test_same_category_on_different_subsystem_not_combined(self):
        result=review.review_declarations([row(),row(subsystem="RELATIONAL")])
        self.assertEqual(len(result["groups"]),2)
        self.assertEqual(len({g["declared_category_fingerprint"] for g in result["groups"]}),2)

    def test_fingerprint_and_counts_order_independent(self):
        rows=[row(),row(impact="MODERATE"),row(fault="PERSISTENCE_FAILURE")]
        self.assertEqual(review.review_declarations(rows),review.review_declarations(list(reversed(rows))))

    def test_unknown_categories_not_treated_as_verified_same_incident(self):
        result=review.review_declarations([row(subsystem="synthetic-private-marker"),row(fault="other-marker"),row()])
        self.assertEqual(result["unclassified_report_count"],2)
        self.assertEqual(len(result["groups"]),1)
        self.assertNotIn("marker",json.dumps(result))

    def test_invalid_row_holds_entire_sample_without_echo(self):
        result=review.review_declarations([row(),{"private-marker":"private-marker"}])
        self.assertEqual(result["status"],"held")
        self.assertIsNone(result["declared_report_count"])
        self.assertEqual(result["groups"],[])
        self.assertNotIn("private-marker",json.dumps(result))

    def test_wide_direct_row_held_without_echo(self):
        result=review.review_declarations([{str(i):"synthetic-private-marker" for i in range(1000)}])
        self.assertEqual(result["status"],"held")
        self.assertNotIn("synthetic-private-marker",json.dumps(result))

    def test_bounded_sample_count_and_over_limit_hold(self):
        rows=[row()]*review.MAX_REPORTS
        valid=review.review_declarations(rows)
        self.assertEqual(valid["groups"][0]["occurrence_count"],review.MAX_REPORTS)
        held=review.review_declarations(rows+[row()])
        self.assertEqual(held["status"],"held")
        self.assertIsNone(held["declared_report_count"])

    def test_duplicate_json_keys_and_oversize_hold(self):
        self.assertEqual(review.review_json(b'[{"subsystem":"A","subsystem":"B"}]')["status"],"held")
        self.assertEqual(review.review_json(b" "*(review.MAX_INPUT_BYTES+1))["status"],"held")

    def test_empty_sample_is_not_live_health_or_permission_claim(self):
        result=review.review_declarations([])
        self.assertEqual(result["declared_report_count"],0)
        self.assertFalse(result["incident_identity_verified"])
        self.assertFalse(result["project_scope_verified"])
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["notifications_sent"])
        self.assertFalse(result["authoritative_write_performed"])

    def test_manual_entrypoint_is_read_only(self):
        rows=[row(),row()]
        before=copy.deepcopy(rows)
        out=io.StringIO()
        self.assertEqual(review.main(stdin=io.BytesIO(json.dumps(rows).encode()),stdout=out),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["groups"][0]["occurrence_count"],2)
        self.assertFalse(result["authoritative_write_performed"])
        self.assertEqual(rows,before)
        out=io.StringIO()
        self.assertEqual(review.main(stdin=io.BytesIO(b'private-marker'),stdout=out),2)
        self.assertNotIn("private-marker",out.getvalue())
