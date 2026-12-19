"""Differential checks against the full boundary and projection owners."""
import json
import unittest
from unittest.mock import patch

from nabt.machine import Machine, STATE_COUNT
from tools.grammar_catalog import graded_segments as segments, graded_surface as surface
from tools.grammar_catalog.graded_word_check import check


class GradedWordCheckTests(unittest.TestCase):
    def test_shared_edge_table_and_endpoint_refinement(self):
        # Prerequisites for sharing a single analysis between boundaries.
        wasl, waqf = Machine("wasl"), Machine("waqf")
        for state in range(STATE_COUNT):
            self.assertTrue(not wasl.final(state) or waqf.final(state))
            for cell in range(116):
                self.assertEqual(wasl.transition(state, cell), waqf.transition(state, cell))

    def assertReading(self, mode, proposal, row):
        self.assertEqual(row["code"], proposal["code"])
        self.assertEqual(row["cells"], proposal["cells"])
        self.assertEqual(row["owner_status"], proposal.get("owner", {}).get("status"))
        self.assertEqual(row["first_owner_status"], proposal.get("first_owner", {}).get("status"))
        self.assertEqual(row["pending"], proposal["pending"])
        self.assertFalse(row["native_verified"])
        self.assertEqual(row["authority"], "NONE")
        if proposal["status"] != "PROJECTED":
            self.assertEqual(row["status"], proposal["status"])
            self.assertEqual(row["failure"], proposal["code"])
            self.assertIsNone(row["blocking_step"])
            self.assertEqual(row["shapes"], [])
            return
        path = segments.inspect(proposal["cells"], mode)
        self.assertEqual(row["blocking_step"], path["analysis"]["blocking_step"])
        self.assertEqual(row["shapes"], [p["shape"] for p in path["syllables"]])
        if path["admitted"]:
            self.assertIsNone(row["failure"])
            installed = proposal["code"] == "INSTALLED_PROPOSAL"
            self.assertEqual(row["status"], "SEGMENTED" if installed else "HYPOTHESIS")
        else:
            self.assertEqual(row["status"], "UNLICENSED_SHAPE")
            self.assertEqual(row["failure"], path["analysis"]["failure_code"] or "SEPARATOR_REJECTED")

    def test_full_replay_every_boundary_and_all_candidates(self):
        for token in ("بَ", "بَا", "مِنْ", "خَدٌّ", "أُمٌّ", "عَذْبْ", "قَالْ", "ضَالٌّ",
                      "فَاكْتُبُوهُ", "وَاسْتَشْهِدُوا", "آمَنُوا", "الْأُخْرَى",
                      "لِلشَّهَادَةِ", "بِالْعَدْلِ", "مُسَمًّى", "بْتُوا", "اللَّهِ",
                      "الَّذِي", "هَذَا", "أُولَئِكَ", "كِتَابٌ", "مَدْرَسَةٌ", "آ",
                      "بْ", "و", "كتب", "وَاسْتَشْهدُوا", "مَنْ أَنْتَ", "تَِ", "ٌ",
                      "بَ" * 65, "ب" * 257, "", None, True, "\ud800"):
            with self.subTest(token=repr(token)):
                result = check(token)
                self.assertEqual(tuple(result), segments.MODES)
                self.assertEqual(json.loads(json.dumps(result)), result)
                for mode, outcomes in result.items():
                    primary = surface.project(token, "waqf" if mode == "waqf" else "wasl")
                    self.assertReading(mode, primary, outcomes["primary"])
                    pairs = zip(surface.alternatives(primary), outcomes["conditional"], strict=True)
                    for conditional, row in pairs:
                        self.assertReading(mode, conditional, row)

    def test_preserve_primary_across_conditional_success_and_failure(self):
        primary = check("فَاكْتُبُوهُ")["wasl"]
        self.assertEqual(primary["primary"]["failure"], "LAW_TRANSITION_REJECTED")
        self.assertEqual(primary["conditional"][0]["status"], "HYPOTHESIS")
        self.assertNotEqual(primary["primary"]["cells"], primary["conditional"][0]["cells"])
        for token, expected in (("كَتَبُوا", "HYPOTHESIS"), ("بْتُوا", "UNLICENSED_SHAPE")):
            outcomes = check(token)["wasl"]
            self.assertEqual(outcomes["primary"]["status"], "DEFER")
            self.assertEqual(outcomes["primary"]["failure"], "PLURAL_ALIF_REQUIRED")
            self.assertIsNone(outcomes["primary"]["cells"])
            candidate, = outcomes["conditional"]
            self.assertEqual(candidate["status"], expected)
            self.assertIn("PLURAL_WAW_MORPHOLOGY_REQUIRED", candidate["pending"])

    def test_ending_and_path_failures_stay_separate(self):
        modes = check("عَذْبْ")
        self.assertEqual(modes["ibtida"]["primary"]["shapes"], ["CVCC"])
        self.assertEqual(modes["waqf"]["primary"]["shapes"], ["CVCC"])
        for mode in ("wasl", "fasl"):
            primary = modes[mode]["primary"]
            self.assertEqual(primary["failure"], "INCOMPLETE_FINAL_STATE")
            self.assertIsNone(primary["blocking_step"])
        invalid = check("بْ")["waqf"]["primary"]
        self.assertEqual(invalid["blocking_step"], 0)
        self.assertEqual(invalid["failure"], "LAW_TRANSITION_REJECTED")
        self.assertEqual(check("كتب")["wasl"]["primary"]["failure"], "MISSING_VOCALIZATION")
        self.assertEqual(check("بَُ")["wasl"]["primary"]["failure"], "CONFLICTING_MARKS")
        self.assertEqual(check("تَ" * 65)["wasl"]["primary"]["failure"], "RESOURCE_LIMIT")

    def test_equal_cells_cannot_replace_native_replay(self):
        with patch.object(surface, "verify_native", side_effect=AssertionError("native call")):
            plain = check("هَذَا")["wasl"]["primary"]
            marked = check("هَٰذَا")["wasl"]["primary"]
        self.assertEqual(plain["cells"], marked["cells"])
        self.assertEqual((plain["status"], plain["owner_status"]), ("HYPOTHESIS", "DEFER"))
        self.assertEqual((marked["status"], marked["owner_status"]), ("SEGMENTED", "ACQUIRED"))
        self.assertIn("INDEPENDENT_PROJECTION_WITNESS", plain["pending"])
        self.assertIn("NATIVE_REPLAY", marked["pending"])
        self.assertFalse(plain["native_verified"] or marked["native_verified"])

    def test_exactly_two_owner_endings_and_distinct_results(self):
        with patch.object(surface, "alternatives", wraps=surface.alternatives) as replays:
            modes = check("كتب")
        self.assertEqual([call.args[0]["mode"] for call in replays.call_args_list], ["wasl", "waqf"])
        modes["wasl"]["primary"]["pending"].clear()
        self.assertIn("MISSING_VOCALIZATION", modes["ibtida"]["primary"]["pending"])
        modes = check("عَلِمَ")
        modes["ibtida"]["primary"]["cells"].clear()
        self.assertTrue(modes["wasl"]["primary"]["cells"])
