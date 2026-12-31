"""Contract tests for the opt-in SLGE composition over existing owners."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.grammar_catalog import slge_pipeline


ROOT = Path(__file__).resolve().parents[1]
NATIVE_READY = all(os.access(ROOT / "formal/.lake/build/bin" / name, os.X_OK) for name in
                   ("alignedAcquisition", "progressiveUnitProbe", "lexicalDenotation", "connectedAcquisitionV3"))
if os.environ.get("NABT_REQUIRE_ORCHESTRATION_NATIVE") == "1" and not NATIVE_READY:
    raise RuntimeError("SLGE requires the installed native source owners")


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

    def test_speech_acts_belong_to_mantuq_and_are_detached(self):
        report = self.report("خَبَرٌ. هَلْ؟")
        acts = [{"clause_id": "a", "force": "ASSERT", "span": {"start": 0, "end": 12}},
                {"clause_id": "q", "force": "QUESTION", "span": {"start": 14, "end": 22}}]
        syntax = {"clauses": [{"clause_id": "a"}, {"clause_id": "q"}], "claims": ["c"],
                  "speech_acts": [{"force": "DECOY"}]}
        report["owner_reports"].update(syntax=syntax, mantuq={"speech_acts": acts})
        before = deepcopy(report)
        result = slge_pipeline.compose(self.request(), report)
        frame = result["stages"][2]["value"]
        self.assertEqual(frame["speech_acts"], acts)
        self.assertEqual(frame["clauses"], syntax["clauses"])
        self.assertEqual(frame["claims"], syntax["claims"])
        self.assertFalse(frame["world_truth_established"])
        frame["speech_acts"][1]["span"]["start"] = -1
        self.assertEqual(report, before)

    def test_no_syntax_fallback_when_mantuq_not_reached_or_malformed(self):
        report = self.report()
        owners = report["owner_reports"]
        owners["syntax"] = {"clauses": [{"force": "ASSERT"}], "speech_acts": ["decoy"]}
        for layer in ({}, {"mantuq": None}, {"mantuq": {}}, {"mantuq": {"speech_acts": "ASSERT"}}):
            with self.subTest(layer=layer):
                report["owner_reports"] = {**owners, **layer}
                frame = slge_pipeline.compose(self.request(), report)["stages"][2]["value"]
                self.assertEqual(frame["speech_acts"], [])

    def test_definitions_without_domain_evidence_defer(self):
        report = self.report()
        nodes = [{"id": "d", "kind": "NATIVE_CONCEPT_DEFINITION"},
                 {"id": "p", "domain_paths": []}, {"id": "q", "domains": []},
                 {"id": "s", "domains": "grammar"}, {"id": "n", "domain_paths": None}]
        report["owner_reports"]["concept"] = {"concept_graph": {"nodes": nodes}}
        result = slge_pipeline.compose(self.request("count_source_bytes"), report)
        stage = result["stages"][3]
        review = result["projection_review"]
        self.assertEqual(review["authority"], "PROJECTION_PRESENCE_ONLY")
        self.assertEqual(review["outputs"]["domain_candidates"]["status"], "DEFER")
        self.assertEqual(stage["status"], "DEFER_NO_DOMAIN_MEMBERSHIP_OWNER_OUTPUT")
        self.assertEqual(stage["value"], {"status": stage["status"], "memberships": [],
                                         "exclusive": False})
        self.assertEqual(result["outcome"]["value"], len(report["source"]["text"].encode()))
        self.assertFalse(result["stages"][-2]["value"]["external_action_authorized"])

    def test_only_nonempty_owner_lists_propose_and_withdraw(self):
        report = self.report()
        nodes = [{"id": "none"}, {"id": "a", "domain_paths": [["language", "syntax"]]},
                 {"id": "empty", "domains": []}, {"id": "b", "domain_paths": [], "domains": ["law", "language"]},
                 {"id": "c", "domains": ["grammar"]}]
        report["owner_reports"]["concept"] = {"concept_graph": {"nodes": nodes}}
        result = slge_pipeline.compose(self.request(), report)
        stage = result["stages"][3]
        self.assertEqual(stage["status"], "CANDIDATES_ONLY")
        self.assertEqual(stage["value"]["status"], stage["status"])
        self.assertFalse(stage["value"]["exclusive"])
        self.assertEqual(stage["value"]["memberships"], [
            {"concept_id": "a", "candidates": [["language", "syntax"]], "status": "PROPOSED_OWNER_OUTPUT"},
            {"concept_id": "b", "candidates": ["law", "language"], "status": "PROPOSED_OWNER_OUTPUT"},
            {"concept_id": "c", "candidates": ["grammar"], "status": "PROPOSED_OWNER_OUTPUT"}])
        self.assertEqual(result["outcome"]["status"], "abstain")
        self.assertFalse(result["automatic_learning"])
        self.assertEqual(result["update_event"]["status"], "PROPOSAL_ONLY")
        nodes[1]["domain_paths"][0].clear()
        nodes[1]["domain_paths"].clear()
        nodes[3]["domains"].clear()
        nodes[4]["domains"].clear()
        self.assertEqual(stage["value"]["memberships"][0]["candidates"], [["language", "syntax"]])
        fresh = slge_pipeline.compose(self.request(), report)
        self.assertEqual(fresh["stages"][3]["status"], "DEFER_NO_DOMAIN_MEMBERSHIP_OWNER_OUTPUT")

    def test_source_digest_mismatch_stops_composition(self):
        report = self.report()
        report["source"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            slge_pipeline.compose(self.request(), report)


class SlgeReplayTests(unittest.TestCase):
    def nominal(self):
        data = json.loads((ROOT / "examples/awamil_agent/nominal.json").read_text(encoding="utf-8"))
        return dict(data, text="زَيْدٌ حَكِيمٌ.", source_id="slge_test", slge_profile=slge_pipeline.PROFILE)

    def test_owner_replay_rejects_changed_projections_and_stale_request(self):
        from tools.grammar_catalog import orchestration as o

        # Isolate the projection from native acquisition, retrieval and concept generation.
        # Keep real dispatch, lexical/syntax readers, mantuq, composition and fresh replay.
        views = [{"id": row[0]} for row in o.VIEWS]
        concept = {"concept_graph": {"nodes": [{"id": "d", "kind": "NATIVE_CONCEPT_DEFINITION"}]}}
        request = self.nominal()
        with (patch.object(o, "inventory", return_value={"views": views}),
              patch.object(o, "_shape", return_value=({}, True)),
              patch("tools.arabic_training.source_reading.analyze", return_value={"derived_sources": []}),
              patch("tools.lexical_training.cognitive_graph.analyze", return_value=concept)):
            receipt = o.run(deepcopy(request))
            acts = receipt["owner_reports"]["mantuq"]["speech_acts"]
            self.assertEqual([a["force"] for a in acts], ["ASSERT"])
            self.assertEqual(receipt["slge_pipeline"]["stages"][2]["value"]["speech_acts"], acts)
            self.assertEqual(receipt["status"], "DEFER")
            self.assertFalse(receipt["world_truth_established"])
            self.assertEqual(receipt["slge_pipeline"]["stages"][3]["value"]["memberships"], [])
            self.assertTrue(o.verify(receipt, expected_request=request)["valid"])
            for index, field, value in ((2, "speech_acts", []), (3, "memberships", [{"concept_id": "d"}])):
                with self.subTest(field=field):
                    changed = deepcopy(receipt)
                    changed["slge_pipeline"]["stages"][index]["value"][field] = value
                    check = o.verify(changed, expected_request=request)
                    self.assertFalse(check["valid"])
                    self.assertFalse(check["semantic_rank_promoted"])
            question = dict(request, text="زَيْدٌ حَكِيمٌ؟")
            self.assertFalse(o.verify(receipt, expected_request=question)["valid"])
            frame = o.run(question)["slge_pipeline"]["stages"][2]["value"]
            self.assertEqual([a["force"] for a in frame["speech_acts"]], ["QUESTION"])
            withdrawn = o.run({k: v for k, v in request.items() if k != "lexical_text"})
            self.assertEqual(withdrawn["stopped_at"], "morphology")
            self.assertNotIn("mantuq", withdrawn["owner_reports"])
            self.assertEqual(withdrawn["slge_pipeline"]["stages"][2]["value"]["speech_acts"], [])
            self.assertTrue(o.verify(receipt, expected_request=request)["valid"])

    @unittest.skipUnless(NATIVE_READY, "native source owners unavailable")
    def test_ntp_gateway_replays_full_slge_receipt(self):
        from tools.grammar_catalog import gateway, ntp

        request = ntp.request("cognitive.orchestrate", self.nominal())
        receipt = gateway.run(deepcopy(request))
        check = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(check["valid"], check)
        self.assertFalse(check["semantic_rank_promoted"])
        owner = receipt["execution"]["owner_result"]["owner_result"]
        stages = owner["slge_pipeline"]["stages"]
        acts = owner["owner_reports"]["mantuq"]["speech_acts"]
        self.assertTrue(acts)
        self.assertEqual(stages[2]["value"]["speech_acts"], acts)
        self.assertEqual(stages[3]["status"], "DEFER_NO_DOMAIN_MEMBERSHIP_OWNER_OUTPUT")
        for index, field, value in ((2, "speech_acts", []), (3, "memberships", [{"concept_id": "fake"}])):
            with self.subTest(field=field):
                changed = deepcopy(receipt)
                pipeline = changed["execution"]["owner_result"]["owner_result"]["slge_pipeline"]
                pipeline["stages"][index]["value"][field] = value
                rejection = gateway.accept_output(changed, expected_request=request)
                self.assertFalse(rejection["valid"])
                self.assertEqual(rejection["message"], "IO_OUTPUT_REPLAY_MISMATCH")
        other = deepcopy(request)
        other["payload"]["input"]["text"] = "زَيْدٌ حَكِيمٌ؟"
        self.assertFalse(gateway.accept_output(receipt, expected_request=other)["valid"])


class SlgeMatrixTests(unittest.TestCase):
    def review(self, case="prior", **changes):
        from tools.grammar_catalog import gateway_routes, ntp
        request = ntp.request("slge.matrix", {"case": case, **changes})
        result = gateway_routes.execute("ntp", request["payload"])
        self.assertFalse(result["world_truth_established"])
        self.assertFalse(result["neural_selection_permitted"])
        self.assertEqual(result["authority"], "FIXED_TEACHING_CASE_ONLY")
        return result["owner_result"]

    def test_sensor_is_independent_of_entailment(self):
        cut = self.review(withdraw=["sensor"], pending=["sensor"])
        self.assertEqual(cut["lost"], ["fact1", "fact2", "verified"])
        self.assertEqual(cut["outputs"]["implied"]["status"], "SUPPORTED")
        self.assertEqual(cut["outputs"]["verified"]["minimal_repairs"], [["direct"], ["sensor"]])
        self.assertEqual(cut["pending_review"], ["sensor"])
        self.assertNotIn("sensor", cut["live"])
        self.assertEqual(self.review()["lost"], [])

    def test_direct_path_saves_only_its_output(self):
        cut = self.review("prior_direct", withdraw=["token1"])
        self.assertIn("implied", cut["lost"])
        self.assertIn("said1", cut["lost"])
        self.assertNotIn("said2", cut["lost"])
        self.assertEqual(cut["outputs"]["verified"]["status"], "SUPPORTED")
        self.assertFalse(cut["world_truth_established"])
        self.assertFalse(cut["external_action_authorized"])
        self.assertFalse(cut["automatic_learning"])

    def test_common_missing_witness_subsumes_costlier_repairs(self):
        cut = self.review("prior_direct", withdraw=["clock", "proof"])
        self.assertEqual(cut["outputs"]["verified"]["minimal_repairs"], [["clock"]])
        self.assertEqual(self.review(withdraw=["proof"])["lost"], ["implied", "verified"])

    def test_loan_not_reserved_is_not_silence(self):
        unknown = self.review("loan_unknown")["outputs"]["PL"]
        self.assertEqual(unknown["status"], "DEFER")
        self.assertEqual(unknown["minimal_repairs"], [["-.حجز"]])
        blocked = self.review("loan_reserved")["outputs"]["PL"]
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["minimal_repairs"], [])
        self.assertEqual(self.review("loan", withdraw=["source.H"])["lost"], ["H", "L", "P", "PL"])

    def test_all_loan_combinations_against_independent_definitions(self):
        from tools.grammar_catalog.slge_support import _review, DATA
        paths = json.loads(DATA.read_text(encoding="utf-8"))["loan"]["paths"]
        keys = ["+.تجويف", "+.احتفاظ", "source.V", "+.عروة", "source.H", "+.مصب",
                "source.P", "+.تسجيل", "-.حجز", "source.L", "bridge.L", "same.object"]
        for mask in range(4096):
            bits = [bool(mask & (1 << i)) for i in range(12)]
            live = {key for key, yes in zip(keys, bits) if yes}
            v = all(bits[:3])
            h = v and all(bits[3:5])
            p = h and all(bits[5:7])
            loan = h and all(bits[7:11])
            result = _review(paths, live, set())
            self.assertEqual({k: r["status"] == "SUPPORTED" for k, r in result.items()},
                             dict(V=v, H=h, P=p, L=loan, PL=p and loan and bits[11]), mask)

    def test_no_alias_no_caller_license_or_unreviewed_grants(self):
        from tools.grammar_catalog import gateway_routes, ntp, slge_support
        with self.assertRaises(ValueError):
            gateway_routes.execute("slge.matrix", {"case": "prior"})
        for fields in ({"authority": "LICENSED"}, {"pending": ["sensor"]},
                       {"withdraw": ["sensor", "sensor"]}, {"withdraw": [True]},
                       {"withdraw": ["direct"]}, {"live": ["direct"]}, {"weights": []},
                       {"approve": ["sensor"]}, {"case": "missing"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                ntp.request("slge.matrix", {"case": "prior", **fields})
        with patch.object(Path, "read_bytes", return_value=b"{}"), self.assertRaisesRegex(ValueError, "Stale"):
            slge_support.evaluate({"case": "prior"})


if __name__ == "__main__":
    unittest.main()
