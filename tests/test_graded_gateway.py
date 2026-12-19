"""Public admission of a graded count, independently of observer output."""

from copy import deepcopy
from hashlib import sha256
import unittest

from nabt.alphabet import parse_word
from nabt.codec import pack_cells
from tests import oracle
from tools.grammar_catalog import gateway, gateway_routes, ntp


OP = "graded.count"
WORD = "كَتَبَ"
INPUT = {"text": WORD, "mode": "waqf", "split": 1}


class GradedGatewayTests(unittest.TestCase):
    def test_ntp_only_and_closed_input(self):
        request = ntp.request(OP, INPUT)
        self.assertEqual(request["route"], "ntp")
        self.assertEqual(request["payload"], {"operation": OP, "input": INPUT})
        with self.assertRaises(ValueError):
            gateway.validate_request(dict(request, route=OP, payload=INPUT))
        with self.assertRaises(ValueError):
            gateway_routes.execute(OP, INPUT)
        for bad in (
            {"text": WORD, "mode": "waqf"},
            {"text": WORD, "split": 1},
            {"mode": "waqf", "split": 1},
            dict(INPUT, mode="unknown"),
            dict(INPUT, split=True),
            dict(INPUT, split=4),
            dict(INPUT, packed_hex=pack_cells(parse_word(WORD)).hex()),
            dict(INPUT, count="1"),
            dict(INPUT, authority="LICENSED"),
            dict(INPUT, model_path="/tmp/untrusted"),
            dict(INPUT, observation={}),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ntp.request(OP, bad)

    def test_count_uses_existing_families_and_binds_installed_sources(self):
        catalog = gateway.catalog()
        self.assertNotIn(OP, {route["id"] for route in catalog["routes"]})
        owners = {op["id"]: op["proof_families"] for op in catalog["ntp_only_operations"]}
        self.assertTrue({"forward", "think", "document.compose", OP} <= owners.keys())
        links = catalog["proof_test_links"]
        families = {edge["family"]: edge for edge in links["family_test_links"]}
        self.assertIn("transition-law", owners[OP])
        self.assertTrue(set(owners[OP]) <= families.keys())
        self.assertIn("tests/test_graded_gateway.py", families["transition-law"]["test_paths"])
        self.assertFalse(links["test_execution_performed"])
        self.assertFalse(links["formal_application_established"])
        files = gateway.snapshot()["files"]
        model = "tools/lexical_training/data/graded_observer_v1.json"
        self.assertIn(model, gateway.OPTIONAL_NEURAL_INPUTS)
        path = gateway.ROOT / model
        expected = sha256(path.read_bytes()).hexdigest() if path.exists() else "UNAVAILABLE"
        self.assertEqual(files[model], expected)
        sources = list((gateway.ROOT / "integrations/graded_count").rglob("*.lean"))
        self.assertTrue(sources)
        for source in sources:
            name = source.relative_to(gateway.ROOT).as_posix()
            self.assertEqual(files[name], sha256(source.read_bytes()).hexdigest())

    def test_replay_requires_the_full_request_and_unchanged_observer(self):
        request = ntp.request(OP, INPUT)
        receipt = gateway.run(request)
        self.assertEqual(receipt["status"], "EXECUTED")
        owner = receipt["execution"]["owner_result"]
        self.assertEqual(owner["status"], "COUNTED")
        self.assertEqual(owner["scope"], "WORD_SHAPE")
        # Three moving consonants. Forward enumeration is independent of
        # the installed suffix-count recurrence and its transition table.
        self.assertEqual(owner["count"], str(oracle.forward_count(3, "waqf")))
        self.assertEqual(owner["authority"], "NO_SEMANTIC_PROMOTION")
        self.assertIs(owner["neural_selection_permitted"], False)
        self.assertIs(owner["world_truth_established"], False)
        self.assertIsInstance(owner["observation"], dict)
        verdict = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(verdict["valid"], verdict)
        self.assertFalse(verdict["semantic_rank_promoted"])
        self.assertFalse(gateway.accept_output(owner, expected_request=request)["valid"])
        # Same weight and same count, but the requested text is independent.
        other = ntp.request(OP, dict(INPUT, text="كُتِبَ"))
        self.assertFalse(gateway.accept_output(receipt, expected_request=other)["valid"])
        # Keep the count and the authority flags intact while changing only
        # an optional model score. Even a non-authoritative trace is bound.
        altered = deepcopy(owner["observation"])
        if altered.get("scores") is None:
            altered["scores"] = {"waqf": 1}
        else:
            altered["scores"]["waqf"] += 1
        for key, value in (("count", "0"), ("world_truth_established", True),
                           ("observation", altered)):
            with self.subTest(key=key):
                changed = deepcopy(receipt)
                changed["execution"]["owner_result"][key] = value
                self.assertFalse(gateway.accept_output(changed, expected_request=request)["valid"])

    def test_packed_source_is_counted_but_not_interchangeable_on_replay(self):
        packed = pack_cells(parse_word(WORD)).hex()
        request = ntp.request(OP, {"packed_hex": packed, "mode": "waqf", "split": 1})
        receipt = gateway.run(request)
        self.assertEqual(receipt["status"], "EXECUTED")
        self.assertEqual(receipt["execution"]["owner_result"]["count"],
                         str(oracle.forward_count(3, "waqf")))
        verdict = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(verdict["valid"], verdict)
        self.assertFalse(gateway.accept_output(receipt, expected_request=ntp.request(OP, INPUT))["valid"])
