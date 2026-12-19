"""NTP admission binds the marked source, boundary and unresolved obligations."""

from copy import deepcopy
from hashlib import sha256
import unittest

from tools.grammar_catalog import gateway, gateway_routes, ntp


OP = "graded.arabic"
SOURCE = {"text": "كَتَبَ", "mode": "wasl"}


class GradedArabicGatewayTests(unittest.TestCase):
    def test_only_the_ntp_envelope_accepts_a_source_and_boundary(self):
        for mode in ("ibtida", "wasl", "fasl", "waqf"):
            inputs = dict(SOURCE, mode=mode)
            request = ntp.request(OP, inputs)
            self.assertEqual(request["route"], "ntp")
            self.assertEqual(request["payload"], {"operation": OP, "input": inputs})
            self.assertEqual(gateway.validate_request(request), request)
        with self.assertRaises(ValueError):
            gateway.validate_request(dict(request, route=OP, payload=SOURCE))
        with self.assertRaises(ValueError):
            gateway_routes.execute(OP, SOURCE)
        for invalid in ({"text": SOURCE["text"]}, {"mode": "waqf"},
                        dict(SOURCE, text=True), dict(SOURCE, mode=True),
                        dict(SOURCE, mode="uncontrolled"), dict(SOURCE, split=1),
                        dict(SOURCE, root_licensed=True), dict(SOURCE, complete_arabic=True),
                        dict(SOURCE, syllables=[]), dict(SOURCE, witness="client")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ntp.request(OP, invalid)

    def test_installed_owners_and_checker_are_bound_without_certifying_a_run(self):
        catalog = gateway.catalog()
        self.assertNotIn(OP, {r["id"] for r in catalog["routes"]})
        links = catalog["proof_test_links"]
        families = {r["family"]: r for r in links["family_test_links"]}
        operations = {o["id"]: set(o["proof_families"]) for o in catalog["ntp_only_operations"]}
        self.assertTrue(operations["graded.count"] < operations[OP] <= families.keys())
        self.assertIn("tests/test_graded_arabic_gateway.py", families["progressive-units"]["test_paths"])
        self.assertFalse(links["formal_application_established"])
        self.assertFalse(links["test_execution_performed"])
        files = gateway.snapshot()["files"]
        for relative in ("tools/grammar_catalog/graded_arabic.py",
                         "tools/grammar_catalog/graded_surface.py",
                         "tools/grammar_catalog/graded_roles.py",
                         "tools/grammar_catalog/graded_morphology.py",
                         "formal/Nabt/AffixFunctions.lean",
                         "tools/grammar_catalog/graded_partial.py",
                         "integrations/graded_count/LexicalFold.lean",
                         "integrations/graded_count/MarkMask.lean",
                         "integrations/graded_count/ProgressiveArabic.lean"):
            self.assertEqual(files[relative], sha256((gateway.ROOT / relative).read_bytes()).hexdigest())

    def test_replay_rejects_different_vowels_boundary_shape_or_authority(self):
        request = ntp.request(OP, SOURCE)
        receipt = gateway.run(request)
        self.assertEqual(receipt["status"], "EXECUTED")
        owner = receipt["execution"]["owner_result"]
        self.assertEqual(owner["text"], SOURCE["text"])
        self.assertEqual(owner["status"], "SEGMENTED")
        self.assertEqual([s["shape"] for s in owner["syllables"]], ["CV", "CV", "CV"])
        self.assertEqual(owner["authority"], "NO_SEMANTIC_PROMOTION")
        for field in ("root_licensed", "complete_arabic", "neural_selection_permitted",
                      "world_truth_established"):
            self.assertIs(owner[field], False)
        self.assertTrue(owner["source_identity"]["restored"])
        self.assertEqual(set(owner["four_modes"]), {"ibtida", "wasl", "fasl", "waqf"})
        verdict = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(verdict["valid"], verdict)
        self.assertFalse(verdict["semantic_rank_promoted"])
        self.assertFalse(gateway.accept_output(owner, expected_request=request)["valid"])
        for other in (dict(SOURCE, mode="waqf"), dict(SOURCE, text="كُتِبَ")):
            self.assertFalse(gateway.accept_output(receipt, expected_request=ntp.request(OP, other))["valid"])
        for field in ("root_licensed", "syllables"):
            changed = deepcopy(receipt)
            forged = changed["execution"]["owner_result"]
            if field == "syllables":
                forged[field][0]["shape"] = "CVV"
            else:
                forged[field] = True
            self.assertFalse(gateway.accept_output(changed, expected_request=request)["valid"])
