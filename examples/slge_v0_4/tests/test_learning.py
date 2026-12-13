import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from corpus_benchmark import benchmark
from learning import LicenseVector, authorize


class LearningGateTests(unittest.TestCase):
    def test_corpus_proposer_is_measured_by_held_out_transition_family(self):
        report = benchmark()
        self.assertEqual(report["n_transition_cases"], 16)
        self.assertEqual(report["n_transition_families"], 8)
        self.assertEqual(report["split"].split(";")[0], "leave-one-transition-family-out")
        self.assertEqual(report["transition_linkage"]["linked"]["lean_test_id"], 0)
        self.assertEqual(report["transition_linkage"]["linked"]["source_refs"], 0)

    def test_prediction_cannot_authorize_without_evidence(self):
        license = LicenseVector(True, True, True, "UNKNOWN", True)
        ok, reason = authorize("fact", license)
        self.assertFalse(ok)
        self.assertEqual(reason, "evidence_unknown")

    def test_causal_claim_needs_identification_gate(self):
        license = LicenseVector(True, True, True, "SUPPORTED", True, causal_identified=False)
        ok, reason = authorize("causal", license)
        self.assertFalse(ok)
        self.assertEqual(reason, "causal_not_identified")

    def test_execution_needs_authority_and_guard(self):
        license = LicenseVector(True, True, True, "SUPPORTED", True,
                                authority=True, guards_passed=False)
        ok, reason = authorize("execute", license)
        self.assertFalse(ok)
        self.assertEqual(reason, "guard_failed")

    def test_unknown_license_kind_fails_closed(self):
        license = LicenseVector(True, True, True, "SUPPORTED", True)
        ok, reason = authorize("free_text", license)
        self.assertFalse(ok)
        self.assertEqual(reason, "unknown_claim_kind")


if __name__ == "__main__":
    unittest.main()
