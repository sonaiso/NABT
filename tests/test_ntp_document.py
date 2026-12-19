"""Real document owner, NTP source observations and independent replay."""

import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from tools.grammar_catalog import gateway, gateway_routes, ntp, relational_bridge

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/io_gateway/document_compose.json"
OP = "document.compose"


class DocumentBoundary(unittest.TestCase):
    def test_ntp_only_and_closed_request(self):
        request = gateway.request_from_bytes(EXAMPLE.read_bytes())
        inputs = request["payload"]["input"]
        self.assertEqual(request, ntp.request(OP, inputs))
        with self.assertRaises(ValueError):
            gateway.validate_request(dict(request, route=OP, payload=inputs))
        with self.assertRaises(ValueError):
            gateway_routes.execute(OP, inputs)
        for extra in (
            {"approved": True},
            {"adopted": True},
            {"status": "SCOPED_SOURCE_LICENSE"},
            {"owner_path": "/tmp/owner.py"},
            {"operation": "forward"},
            {"bridge": {"licensed": True}},
            {"withdraw": "x"},
            {"witnesses": [{"authority": "trusted"}]},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                ntp.request(OP, dict(inputs, **extra))

    def test_nested_owner_and_checker_files_in_snapshot(self):
        files = gateway.snapshot()["files"]
        for directory in ("tools/grammar_catalog/document116", "integrations/document_concept"):
            paths = [
                p
                for p in (ROOT / directory).rglob("*")
                if p.is_file() and p.suffix in {".py", ".lean", ".json", ".tsv"}
            ]
            self.assertTrue(paths)
            for path in paths:
                self.assertEqual(
                    files[path.relative_to(ROOT).as_posix()], sha256(path.read_bytes()).hexdigest()
                )

    def test_catalog_resolves_installed_families_and_test(self):
        catalog = gateway.catalog()
        families = {r["family"] for r in catalog["proof_test_links"]["family_test_links"]}
        claims = {r["id"]: r["proof_families"] for r in catalog["ntp_only_operations"]}
        self.assertTrue(set(claims[OP]) <= families)
        self.assertIn("discourse", claims[OP])
        self.assertNotIn(OP, {r["id"] for r in catalog["routes"]})
        paths = {r["path"] for r in catalog["proof_test_links"]["tests"]}
        self.assertIn("tests/test_ntp_document.py", paths)
        self.assertFalse(catalog["proof_test_links"]["test_execution_performed"])

    def test_observation_keeps_exact_source_and_full_owner(self):
        from tools.grammar_catalog.document116 import analyze

        text = "كَتَبَ زَيْدٌ بِالْقَلَمِ.\r\nسحابة غريبة ؟"
        payload = ntp.request(OP, {"text": text})["payload"]
        ntp_result = gateway_routes.execute("ntp", payload)
        self.assertEqual(ntp_result["owner_operation"], OP)
        self.assertEqual(ntp_result["owner_result"], analyze({"text": text}))
        self.assertEqual(ntp_result["observation_source_sha256"], sha256(text.encode()).hexdigest())
        self.assertFalse(ntp_result["neural_selection_permitted"])
        self.assertFalse(ntp_result["world_truth_established"])
        references = ntp_result["relational_references"]
        self.assertEqual(references["contracts"], relational_bridge.contract_cards())
        self.assertEqual(references["ontology_bridge_status"], "DEFER")
        self.assertFalse(references["application_certified"])

    def test_source_bound_readiness_and_withdrawal(self):
        text = gateway.request_from_bytes(EXAMPLE.read_bytes())["payload"]["input"]["text"]
        target = "الْقَلَمِ"
        start = text.index(target)
        witnesses = [
            {
                "id": claim,
                "claim": claim,
                "span": [start, start + len(target)],
                "entity": "example-pen",
                "positive": True,
                "source_sha256": sha256(text.encode()).hexdigest(),
            }
            for claim in ("binding", "condition", "clearance")
        ]
        with self.assertRaises(ValueError):
            ntp.request(OP, {"text": text + "!", "witnesses": witnesses})
        for gone, expected in (([], "LICENSED"), (["obs.clearance"], "DEFER")):
            payload = ntp.request(OP, {"text": text, "witnesses": witnesses, "withdraw": gone})["payload"]
            owner = gateway_routes.execute("ntp", payload)["owner_result"]
            readiness = [row["status"] for row in owner["graph"] if row["rule"] == "INSTANCE_READINESS"]
            self.assertEqual(readiness, [expected, "DEFER", "DEFER"])
            self.assertEqual(owner["status"], "SCOPED_SOURCE_LICENSE")
            self.assertFalse(owner["ontology_certified"])
            self.assertIsNone(owner["compound"]["external_occurrence"])

    def test_real_receipt_fresh_replay_and_rejection(self):
        request = gateway.request_from_bytes(EXAMPLE.read_bytes())
        receipt = gateway.run(request)
        self.assertEqual(receipt["status"], "EXECUTED")
        owner = receipt["execution"]["owner_result"]["owner_result"]
        self.assertEqual(owner["schema"], "nabt.document-composition.v1")
        self.assertEqual(owner["text"], request["payload"]["input"]["text"])
        self.assertEqual(owner["status"], "SCOPED_SOURCE_LICENSE")
        self.assertEqual(len(owner["clauses"]), 2)
        self.assertFalse(owner["compound"]["adopted"])
        verdict = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(verdict["valid"], verdict)
        self.assertFalse(verdict["semantic_rank_promoted"])
        self.assertFalse(gateway.accept_output(owner, expected_request=request)["valid"])
        changed = deepcopy(request)
        changed["payload"]["input"]["text"] += "؟"
        self.assertFalse(gateway.accept_output(receipt, expected_request=changed)["valid"])
        forged = deepcopy(receipt)
        forged["execution"]["owner_result"]["owner_result"]["status"] = "WORLD_TRUTH"
        self.assertFalse(gateway.accept_output(forged, expected_request=request)["valid"])
