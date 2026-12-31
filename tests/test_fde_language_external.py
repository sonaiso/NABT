"""Frozen independent UD surface annotations, separate from authored cases."""
import unittest
from tools.evaluate_fde_language import cases, evaluate, gold_spans


class ExternalArabicAuditTests(unittest.TestCase):
    def test_original_order_and_multiword_surface_rows_are_frozen(self):
        manifest, rows = cases()
        self.assertEqual(len(rows), 32)
        self.assertEqual([r["id"] for r in rows], manifest["sentence_ids"])
        self.assertEqual(manifest["independence"], "PREEXISTING_EXTERNAL_TEST_ANNOTATIONS_NOT_AUTHORED_BY_NABT")
        self.assertEqual(manifest["license"], "CC-BY-SA-3.0")
        self.assertTrue(all(gold_spans(r["text"], r["gold_surface_forms"]) is not None for r in rows))

    def test_gold_alignment_never_normalizes_a_mismatch(self):
        self.assertIsNone(gold_spans("أ", ["ا"]))
        self.assertIsNone(gold_spans("ا\u0654", ["أ"]))
        self.assertIsNone(gold_spans("أ ب", ["ب"]))
        self.assertEqual(gold_spans("أ ب", ["أ", "ب"]), [(0, 2), (3, 5)])

    def test_external_inputs_keep_source_and_no_world_evidence(self):
        report = evaluate()
        self.assertEqual(report["summary"]["exact_source_preserved"], 32)
        self.assertEqual(report["summary"]["replay_valid"], 32)
        self.assertEqual(report["summary"]["world_evidence_admitted"], 0)
        self.assertGreater(report["external_orthography"]["gold_tokens"], 100)
        self.assertGreater(report["external_orthography"]["exact_span_matches"], 0)
        kind = report["external_morphological_kind"]
        self.assertGreater(kind["selected_aligned_units"], 0)
        self.assertLess(kind["selected_aligned_units"], kind["eligible_gold_units"])
        self.assertEqual(kind["selective_accuracy"], kind["correct_selected_units"] / kind["selected_aligned_units"])
        self.assertFalse(report["claim_limits"]["syntax_accuracy_measured"])
        self.assertFalse(report["claim_limits"]["all_arabic_sufficiency_established"])
        # We do not turn a measured mismatch or an abstention into an assertion
        # of linguistic coverage. Exact observed metrics live in the audit.


if __name__ == "__main__":
    unittest.main()
