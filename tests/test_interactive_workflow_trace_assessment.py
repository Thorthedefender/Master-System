"""GAP-019 synthetic paired-trace fixtures, not real behavioral acceptance."""
import unittest

from services.migrations.msc_interactive_workflow_trace_assessment import (
    MANIFEST_SCHEMA, assess_interactive_workflow_traces,
)


def step(key="a", **overrides):
    return dict(step_key=key, trigger_mode="USER_EXPLICIT", depends_on=[],
                context_sha256="a"*64, outcome="COMPLETED",
                receipt_contract_sha256="b"*64) | overrides


def trace(role, steps=None, **overrides):
    return dict(schema=MANIFEST_SCHEMA, role=role, project_id="p", fixture_id="fixture",
                build_id=role, capture_ref="local", capture_sha256="c"*64,
                fixture_input_sha256="d"*64,
                steps=[step()] if steps is None else steps) | overrides


def compare(left=None, right=None):
    return assess_interactive_workflow_traces(
        source_trace=trace("SOURCE_PROJECT", left),
        destination_trace=trace("DESTINATION_MSC", right))


class InteractiveWorkflowTraceTests(unittest.TestCase):
    def test_missing_capture_unknown(self):
        result = assess_interactive_workflow_traces()
        self.assertIsNone(result["source_supplied_step_count"])
        self.assertIsNone(result["comparison"])
        self.assertIsNone(result["historical_workflow_total"])

    def test_one_capture_not_comparison(self):
        result = assess_interactive_workflow_traces(source_trace=trace("SOURCE_PROJECT"))
        self.assertEqual(result["source_supplied_step_count"], 1)
        self.assertIsNone(result["destination_supplied_step_count"])
        self.assertIsNone(result["comparison"])

    def test_matching_metadata_not_acceptance(self):
        result = compare()
        self.assertTrue(result["comparison"]["all_supplied_step_metadata_matches"])
        for flag in ("semantic_parity_verified", "behavioral_acceptance_granted",
                     "source_bytes_verified", "capture_authenticity_verified",
                     "native_receipts_independently_verified", "workflow_execution_performed",
                     "exhaustive_workflow_recovery_verified", "source_state_mutated"):
            self.assertFalse(result[flag])
        self.assertIsNone(result["workflow_coverage_percent"])

    def test_empty_traces_do_not_prove_coverage(self):
        result = compare([], [])
        self.assertFalse(result["comparison"]["all_supplied_step_metadata_matches"])
        self.assertIsNone(result["historical_workflow_total"])

    def test_automatic_step_missing_and_extra_manual_prompt(self):
        result = compare([step(), step("b", trigger_mode="AUTOMATIC_CHAIN", depends_on=["a"])],
                         [step(), step("c", depends_on=["a"])])["comparison"]
        self.assertEqual(result["source_automatic_or_contextual_steps_missing_in_destination"], ["b"])
        self.assertEqual(result["destination_only_explicit_user_step_keys"], ["c"])
        self.assertFalse(result["missing_step_proves_workflow_absent"])

    def test_contextual_continuation_replaced_by_manual(self):
        result = compare([step(trigger_mode="CONTEXTUAL_CONTINUATION")],
                         [step()])["comparison"]
        self.assertEqual(result["source_automatic_or_contextual_steps_replaced_by_manual"], ["a"])
        self.assertEqual(result["shared_steps"][0]["different_fields"], ["trigger_mode"])

    def test_context_receipt_and_outcome_differences(self):
        result = compare([step()], [step(context_sha256="e"*64, outcome="BLOCKED",
                                        receipt_contract_sha256="f"*64)])["comparison"]
        self.assertEqual(result["shared_steps"][0]["different_fields"],
                         ["context_sha256", "outcome", "receipt_contract_sha256"])

    def test_unknowns_not_matches(self):
        row = step(trigger_mode="UNKNOWN", depends_on=None, context_sha256=None,
                   outcome="UNKNOWN", receipt_contract_sha256=None)
        result = compare([row], [row])["comparison"]
        self.assertFalse(result["all_supplied_step_metadata_matches"])
        self.assertEqual(len(result["shared_steps"][0]["unknown_fields"]), 5)

    def test_order_from_dependencies_not_array_position(self):
        a, b = step(), step("b", depends_on=["a"])
        self.assertTrue(compare([a,b], [b,a])["comparison"]["all_supplied_step_metadata_matches"])
        self.assertEqual(compare([a,b], [a,step("b")])["comparison"]["shared_steps"][1]["different_fields"],
                         ["depends_on"])

    def test_missing_parent_visible_even_if_both_match(self):
        row = step(depends_on=["missing"])
        result = compare([row], [row])
        self.assertEqual(result["source"]["missing_dependencies"],
                         [{"step_key":"a","missing_dependency":"missing"}])
        self.assertFalse(result["comparison"]["all_supplied_step_metadata_matches"])

    def test_cycles_and_duplicate_keys_fail_closed(self):
        for rows in ([step(depends_on=["a"])],
                     [step(depends_on=["b"]), step("b", depends_on=["a"])],
                     [step(), step()]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compare(rows, [])

    def test_scope_input_and_fixture_conflicts_rejected(self):
        for changes in ({"project_id":"other"}, {"fixture_id":"other"},
                        {"fixture_input_sha256":"e"*64}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "mismatched"):
                assess_interactive_workflow_traces(source_trace=trace("SOURCE_PROJECT"),
                    destination_trace=trace("DESTINATION_MSC", **changes))

    def test_invalid_metadata_and_raw_payload_rejected(self):
        for row in (step(trigger_mode="AUTO_EXECUTE"), step(context_sha256="bad"),
                    step(depends_on=["b","b"]), step(raw_text="private")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                compare([row], [])

    def test_capture_builds_bound_without_raw_text(self):
        result = compare()
        self.assertEqual(result["source"]["build_id"], "SOURCE_PROJECT")
        self.assertEqual(result["destination"]["build_id"], "DESTINATION_MSC")
        self.assertNotEqual(result["source"]["manifest_sha256"], result["destination"]["manifest_sha256"])
        self.assertTrue(result["owner_review_required"])


if __name__ == "__main__":
    unittest.main()
