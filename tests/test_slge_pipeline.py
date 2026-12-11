"""Contract tests for the opt-in SLGE composition over existing owners."""
import hashlib
import unittest

from tools.grammar_catalog import slge_pipeline


def source(text="زَيْدٌ"):
    return {"id": "test_source", "text": text,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


class SlgePipelineTests(unittest.TestCase):
    def request(self, operation=None):
        request = {"slge_profile": slge_pipeline.PROFILE}
        if operation is not None:
            request["slge_task"] = {"operation": operation}
        return request

    def report(self, text="زَيْدٌ", morphology=None):
        src = source(text)
        return {"source": src, "owner_reports": {"morphology": morphology or {}},
                "dispatch_ledger": []}

    def test_no_task_abstains_and_keeps_full_stage_order(self):
        result = slge_pipeline.compose(self.request(), self.report())
        self.assertEqual([row["id"] for row in result["stages"]], [
            "raw_input", "multi_reading_parse", "intent_proposition_frame",
            "multi_domain_membership", "documented_retrieval",
            "rule_and_operation_contract", "restricted_python", "guardian",
            "result_and_update_effect"])
        self.assertEqual(result["outcome"]["status"], "abstain")
        self.assertFalse(result["update_event"]["automatic_update"])
        self.assertFalse(result["coverage"]["general_arabic_parser_claim"])

    def test_source_byte_count_is_exact_and_fixed_operation_only(self):
        report = self.report("هل؟")
        result = slge_pipeline.compose(self.request("count_source_bytes"), report)
        self.assertEqual(result["outcome"]["value"], len("هل؟".encode("utf-8")))
        self.assertEqual(result["outcome"]["status"], "answer_supported")
        self.assertEqual(result["stages"][-2]["status"], "PASS_WITHIN_CONTRACT")

    def test_occurrence_count_requires_exact_source_bound_owner(self):
        src = source()
        morphology = {"source_id": src["id"], "source_sha256": src["sha256"],
                      "occurrences": [
                          {"readings": [{"support_records": ["r1"], "segmentation": {"licensed": True}}]},
                          {"readings": [{"support_records": [], "segmentation": {"licensed": False}}]},
                      ]}
        result = slge_pipeline.compose(self.request("count_licensed_occurrences"),
                                       self.report(morphology=morphology))
        self.assertEqual(result["outcome"]["value"], 1)
        morphology["source_sha256"] = "0" * 64
        result = slge_pipeline.compose(self.request("count_licensed_occurrences"),
                                       self.report(morphology=morphology))
        self.assertEqual(result["outcome"]["status"], "abstain")

    def test_unknown_or_caller_supplied_code_is_rejected(self):
        with self.assertRaises(ValueError):
            slge_pipeline.validate_profile(slge_pipeline.PROFILE,
                                           {"operation": "count_source_bytes", "code": "__import__('os')"})
        with self.assertRaises(ValueError):
            slge_pipeline.validate_profile(slge_pipeline.PROFILE, {"operation": "eval"})

    def test_source_digest_mismatch_stops_composition(self):
        report = self.report()
        report["source"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            slge_pipeline.compose(self.request(), report)


if __name__ == "__main__":
    unittest.main()
