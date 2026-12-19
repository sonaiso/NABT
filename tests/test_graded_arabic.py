"""Tests of the joint owner, including first missing premise and witness loss."""
import json
import unittest
from unittest.mock import patch

from nabt.errors import NabtError
from tools.grammar_catalog import graded_arabic as owner, graded_contacts, graded_surface


def observe(text, mode="wasl"):
    return owner.execute({"text": text, "mode": mode})


class ProgressiveArabicTests(unittest.TestCase):
    def test_prefix_is_recomputed_under_withdrawal_and_contradiction(self):
        facts = {k for _, keys in owner.STAGES for k in keys}
        self.assertEqual(len(facts), sum(len(keys) for _, keys in owner.STAGES))
        for pos, (stage, keys) in enumerate(owner.STAGES):
            for key in keys:
                for state in (owner._ledger(facts - {key}), owner._ledger(facts, {key})):
                    self.assertEqual([r["passed"] for r in state.values()],
                                     [i < pos for i in range(len(state))])
                    self.assertEqual(state["training"]["blocked_by"], stage)
                self.assertTrue(owner._ledger(facts)["training"]["passed"])

    def test_boundary_and_exact_source_identity(self):
        active = observe("كَتَبَ")
        for mode in ("ibtida", "wasl", "fasl", "waqf"):
            r = observe("كَتَبَ", mode)
            self.assertEqual(r, json.loads(json.dumps(r, allow_nan=False)))
            self.assertEqual(r["status"], "SEGMENTED")
            self.assertEqual([s["shape"] for s in r["syllables"]],
                             ["CV", "CVC"] if mode == "waqf" else ["CV"] * 3)
            self.assertEqual(r["path"]["boundary"]["requested"], mode)
            self.assertNotIn(116, r["projection"]["cells"])
            self.assertFalse(r["path"]["boundary"]["following_word_checked"])
            self.assertEqual(r["stages"]["root"]["blocked_by"], "cell_roles")
            self.assertEqual(r["stages"]["cell_roles"]["missing"], ["all_cell_functions_adjudicated"])
            self.assertEqual(r["stages"]["occurrence"]["observed"], ["source_projection", "legal_path"])
            self.assertFalse(any(r[k] for k in ("complete_arabic", "root_licensed",
                                               "world_truth_established", "neural_selection_permitted")))
        passive = observe("كُتِبَ")
        self.assertEqual([s["shape"] for s in active["syllables"]],
                         [s["shape"] for s in passive["syllables"]])
        self.assertNotEqual(active["path"]["number"], passive["path"]["number"])
        self.assertNotEqual(active["projection"]["source_sha256"], passive["projection"]["source_sha256"])

    def test_shadda_overlaps_and_silent_alif_stays_in_source(self):
        r = observe("مُحَمَّدٌ")
        self.assertTrue(2 in r["syllables"][1]["witness_indices"] and 2 in r["syllables"][2]["witness_indices"])
        alt = observe("فَاكْتُبُوهُ")
        self.assertEqual(alt["status"], "UNLICENSED_SHAPE")
        self.assertEqual(alt["stages"]["occurrence"]["opposed"], ["legal_path"])
        self.assertIsNone(alt["contact_review"])
        second, = alt["alternatives"]
        self.assertEqual(second["status"], "HYPOTHESIS")
        silent = second["projection"]["witnesses"][1]
        self.assertEqual(silent["raw"], "ا")
        self.assertEqual(silent["cell_start"], silent["cell_end"])
        self.assertTrue(all(1 not in s["witness_indices"] for s in second["syllables"]))

    def test_written_short_forms_and_builtins_precede_root_license(self):
        for text in "يَدٌ خَدٌّ دَمٌ أَخٌ عَمٌّ أَبٌ أُمٌّ".split():
            result = observe(text)
            self.assertIn("short_written_noun", [a["role"] for a in result["roles"]["alternatives"]])
            self.assertFalse(result["root_licensed"])
        for text in "هَذَا أُولَئِكَ الَّذِي مَنْ مَا لَا لَوْلَا أَيْنَ مَتَى غَاقِ صَهْ".split():
            result = observe(text)
            self.assertTrue(result["roles"]["alternatives"])
            self.assertFalse(result["root_licensed"])
        self.assertGreater(len({h["role"] for h in observe("لَا")["roles"]["alternatives"]}), 1)

    def test_caller_cannot_supply_evidence_or_overrun_owner(self):
        for extra in ("facts", "stages", "clearance", "root", "proposed_cells", "alternatives"):
            with self.assertRaises(ValueError):
                owner.execute({"text": "مَنْ", "mode": "wasl", extra: True})
        with self.assertRaises(NabtError) as failure:
            observe("ب" * 257)
        self.assertEqual(failure.exception.status, "DEFER")
        self.assertEqual(observe("بَ" * 65)["status"], "DEFER")
        for text in ("", "كَتَبَ زَيْدٌ", False, "\ud800"):
            with self.assertRaises(ValueError):
                observe(text)
        self.assertEqual(observe("كتب")["status"], "DEFER")

    def test_exact_lexical_counterexample_remains_blocked(self):
        r = observe("نَجْشٌ")
        self.assertEqual(r["path"]["analysis"]["cells"], [96, 19, 49, 99])
        self.assertEqual(r["status"], "UNLICENSED_SHAPE")
        hypothesis = r["contact_review"]
        self.assertEqual((hypothesis["cut"], hypothesis["entry"], hypothesis["exit"]), (2, 76, 96))
        self.assertEqual(hypothesis["shapes"], ["CVC", "CVC"])
        self.assertFalse(hypothesis["word_licensed"])
        self.assertEqual(hypothesis["references"][0]["utf8_span"], [79069, 79081])
        self.assertEqual(observe("نَجْشٌ", "waqf")["status"], "SEGMENTED")
        self.assertIsNone(observe("نَجْشُ")["contact_review"])
        raw = graded_surface.project("نَجْشٌ")
        with patch.object(graded_contacts.sources, "checked", side_effect=OSError):
            self.assertEqual(graded_contacts.review(raw, "wasl")["status"], "DEFER")
        self.assertIsNone(graded_contacts.review(dict(raw, source="نَجْشُ"), "wasl"))

    def test_all_lane_occurrences_accounted_for(self):
        data = graded_contacts.audit()
        self.assertEqual((data["rows"], data["occurrences"], data["distinct_spellings"]), (1656, 4083, 3960))
        for mode, report in data["modes"].items():
            self.assertEqual(sum(report["counts"].values()), data["occurrences"])
            self.assertEqual(report["counts"]["PASS_AUTHORED_MADDA_PROJECTION"], 23)
            self.assertEqual(len(report["failures"]), 4 if mode == "wasl" else 0)
            for problem in report["failures"]:
                self.assertIn(problem["reference"], problem["contact"]["references"])
                self.assertEqual(problem["contact"]["authority"], "NONE")
