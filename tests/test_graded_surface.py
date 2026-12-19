"""Source alignment, conditional proposals and independent owner replay."""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from nabt.alphabet import parse_word
from nabt.machine import Machine
from tools.grammar_catalog import graded_surface as surface


class SurfaceTests(unittest.TestCase):
    def assertProjection(self, text, mode, expected):
        p = surface.project(text, mode)
        self.assertAlignment(p, text, expected)
        return p

    def assertAlignment(self, p, text, expected):
        self.assertEqual(p["status"], "PROJECTED")
        self.assertEqual((p["authority"], p["native_verified"]), ("NONE", False))
        self.assertEqual(p["strict_text"], expected)
        self.assertEqual(p["cells"], list(parse_word(expected)))
        raw = text.encode()
        self.assertEqual(p["source_sha256"], sha256(raw).hexdigest())
        self.assertEqual(p["source"], text)
        start = offset = 0
        for witness in p["witnesses"]:
            self.assertEqual((witness["byte_start"], witness["cell_start"]), (start, offset))
            end, stop = witness["byte_end"], witness["cell_end"]
            self.assertEqual(witness["raw"].encode(), raw[start:end])
            self.assertGreater(end, start)
            self.assertGreaterEqual(stop, offset)
            start, offset = end, stop
        self.assertEqual((start, offset), (len(raw), len(p["cells"])))

    def assertAlternative(self, text, mode, expected):
        primary = surface.project(text, mode)
        alternative, = surface.alternatives(primary)
        self.assertEqual(primary, surface.project(text, mode))
        self.assertEqual(alternative["owner"], primary["owner"])
        self.assertEqual(alternative.get("first_owner"), primary.get("first_owner"))
        self.assertFalse(alternative["semantic_rank_promoted"])
        self.assertIn("INDEPENDENT_PROJECTION_WITNESS", alternative["pending"])
        self.assertAlignment(alternative, text, expected)
        self.assertEqual(surface.alternatives(alternative), [])
        return alternative

    def test_connected_onset_requires_independent_evidence(self):
        for word, wasl, waqf in (("فَاكْتُبُوهُ", "فَكْتُبُوْهُ", "فَكْتُبُوْهْ"),
                                 ("وَامْرَأَتَانِ", "وَمْرَءَتَاْنِ", "وَمْرَءَتَاْنْ")):
            for mode, expected in (("wasl", wasl), ("waqf", waqf)):
                primary = surface.project(word, mode)
                self.assertFalse(Machine(mode).analyse(primary["cells"]).licensed)
                alt = self.assertAlternative(word, mode, expected)
                self.assertTrue(Machine(mode).analyse(alt["cells"]).licensed)
                self.assertEqual(alt["code"], "CONDITIONAL_HAMZAT_WASL")
                self.assertIn("HAMZAT_WASL_REQUIRED", alt["pending"])
                self.assertIn("LEXICAL_OR_IMPERATIVE_EVIDENCE_REQUIRED", alt["pending"])
                alif = alt["witnesses"][1]
                self.assertEqual((alif["raw"], alif["cell_start"], alif["cell_end"]), ("ا", 1, 1))

    def test_multiple_independent_conditions(self):
        alt = self.assertAlternative("وَاسْتَشْهِدُوا", "wasl", "وَسْتَشْهِدُوْ")
        self.assertTrue({"HAMZAT_WASL_REQUIRED", "PLURAL_ALIF_REQUIRED",
                         "PLURAL_WAW_MORPHOLOGY_REQUIRED"}.issubset(alt["pending"]))
        silent = [i for i, w in enumerate(alt["witnesses"]) if w["cell_start"] == w["cell_end"]]
        self.assertEqual(silent, [1, len(alt["witnesses"]) - 1])
        self.assertAlternative("وَاتَّقُوا", "waqf", "وَتْتَقُوْ")
        self.assertAlternative("آمَنُوا", "wasl", "ءَاْمَنُوْ")
        self.assertAlternative("مُسَمًّى", "wasl", "مُسَمْمَنْ")
        self.assertAlternative("مُسَمًّى", "waqf", "مُسَمْمَاْ")

    def test_conditional_article_never_overrules_native_owner(self):
        for word, expected in (("الشُّهَدَاءِ", "ءَشْشُهَدَاْءِ"),
                               ("الْأُخْرَى", "ءَلْءُخْرَاْ")):
            alt = self.assertAlternative(word, "wasl", expected)
            self.assertIn("ARTICLE_READING_NOT_LICENSED", alt["pending"])
            self.assertIn("DEFINITE_ARTICLE_AND_NOUN_EVIDENCE_REQUIRED", alt["pending"])
            self.assertEqual(alt["owner"]["status"], "DEFER")
        self.assertAlternative("بِالْعَدْلِ", "wasl", "بِلْعَدْلِ")
        self.assertAlternative("لِلشَّهَادَةِ", "waqf", "لِشْشَهَاْدَهْ")
        alt = self.assertAlternative("اللَّهِ", "wasl", "ءَلْلَاْهِ")
        self.assertIn("DIVINE_NAME_LEXICON_REQUIRED", alt["pending"])
        self.assertIn("OMITTED_ALIF_REQUIRED", alt["pending"])
        self.assertAlternative("وَاللَّهُ", "waqf", "وَلْلَاْهْ")

    def test_alternatives_do_not_fill_unrelated_gaps_or_trust_mutation(self):
        for word in ("وَاجِبٌ", "كَاكْتُبُوهُ", "فَاْكْتُبُوهُ", "فَاكْتبوه", "وَأْدٌ",
                     "وَاسْتَشْهدُوا", "كتبوا", "ألشُّهَدَاءِ", "الشُهَدَاءِ",
                     "الْشُّهَدَاءِ", "الْبَابٌ", "البَّابُ", "لِلشَهَادَةِ", "الله"):
            self.assertEqual(surface.alternatives(surface.project(word)), [], word)
        p = surface.project("فَاكْتُبُوهُ")
        p["owner"]["pieces"][1]["byte_end"] += 1
        self.assertEqual(surface.alternatives(p), [])

    def test_aligned_shadda_tanwin_hamza_and_madd(self):
        for text, predicted, paused in (
            ("مُحَمَّدٌ", "مُحَمْمَدُنْ", "مُحَمْمَدْ"),
            ("كِتَابٌ", "كِتَاْبُنْ", "كِتَاْبْ"),
            ("يَدٌ", "يَدُنْ", "يَدْ"), ("أُمٌّ", "ءُمْمُنْ", "ءُمْمْ"),
            ("خَدٌّ", "خَدْدُنْ", "خَدْدْ"), ("أَخٌ", "ءَخُنْ", "ءَخْ"),
            ("أَبٌ", "ءَبُنْ", "ءَبْ"), ("شَيْئًا", "شَيْءَنْ", "شَيْءَاْ"),
            ("إِلَى", "ءِلَاْ", "ءِلَاْ"), ("مُؤْمِنٌ", "مُءْمِنُنْ", "مُءْمِنْ"),
            ("مَدْرَسَةٌ", "مَدْرَسَتُنْ", "مَدْرَسَهْ"),
        ):
            with self.subTest(text=text):
                a = self.assertProjection(text, "wasl", predicted)
                self.assertEqual(a["code"], "INSTALLED_PROPOSAL")
                self.assertEqual(a["owner"]["status"], "ACQUIRED")
                self.assertProjection(text, "waqf", paused)

    def test_equal_cells_keep_different_sources(self):
        for x, y in (("خَدٌّ", "خَدٌّ"), ("أَخٌ", "ءَخٌ"), ("هَذَا", "هَٰذَا"),
                     ("أُولَئِكَ", "أُولَٰئِكَ"), ("الَّذِي", "الَّذِي")):
            a, b = surface.project(x), surface.project(y)
            self.assertEqual(a["status"], "PROJECTED")
            self.assertEqual(a["cells"], b["cells"])
            self.assertNotEqual(a["source_sha256"], b["source_sha256"])
            self.assertNotEqual(a["witnesses"], b["witnesses"])

    def test_lexical_hypotheses_do_not_change_owner(self):
        for word, strict in (("أُولَئِكَ", "ءُلَاْءِكَ"), ("أُولَٰئِكَ", "ءُلَاْءِكَ"),
                             ("هَذَا", "هَاْذَاْ"), ("الَّذِي", "ءَلْلَذِيْ"),
                             ("الَّذِينَ", "ءَلْلَذِيْنَ"), ("آدَمُ", "ءَاْدَمُ")):
            r = self.assertProjection(word, "wasl", strict)
            self.assertEqual(r["owner"]["status"], "DEFER")
            self.assertIn("INDEPENDENT_PROJECTION_WITNESS", r["pending"])
        letter = surface.project("أُولَئِكَ")["witnesses"][1]
        self.assertEqual((letter["raw"], letter["cell_start"], letter["cell_end"]), ("و", 1, 1))
        self.assertProjection("أُولَئِكَ", "waqf", "ءُلَاْءِكْ")

    def test_errors_deferrals_and_resource_bound(self):
        for text in ("", "َب", "كَِ", "كّْ", "كَ تَ", "كَ\n", "كَ،", "\ud800", 7, True):
            self.assertEqual(surface.project(text)["status"], "REJECT", repr(text))
        for text in ("كتب", "آذ", "هذا", "أولئك", "الولدُ", "كٌتَ", "كتبوا", "ٱ", "كَ" * 65):
            r = surface.project(text)
            self.assertEqual((r["status"], r["cells"]), ("DEFER", None), text)
            self.assertTrue(r["pending"])
        self.assertEqual(surface.project("كَ" * 65)["code"], "RESOURCE_LIMIT")
        self.assertEqual(surface.project("كَ", mode="pause")["code"], "INVALID_MODE")

    def test_native_unavailability_and_disagreement_cannot_authorize(self):
        with patch.object(surface.aligned, "_native", side_effect=FileNotFoundError), \
                patch.object(surface.article, "acquire", side_effect=AssertionError):
            self.assertFalse(surface.verify_native("الْوَلَدُ")["verified"])
        with patch.object(surface.aligned, "_native", return_value={"status": "ACQUIRED"}):
            r = surface.verify_native("يَدٌ")
            self.assertFalse(r["verified"])
            self.assertEqual(r["owner_reply"]["status"], "VERIFICATION_FAILED")

    def test_verse_counts_keep_separate_evidence_levels(self):
        path = Path(__file__).resolve().parents[1] / "tools/grammar_catalog/data/ayat_al_dayn/source.txt"
        raw = path.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),
                         "ab7f79ca76a47f5595ecda2cf167b9d07706af62059d9db67166c9424ad3aa1e")
        for mode in ("wasl", "waqf"):
            words = raw.decode().split()
            grouped = Counter()
            conditional = Counter()
            machine = Machine(mode)
            for word in words:
                r = surface.project(word, mode)
                alternatives = surface.alternatives(r)
                self.assertEqual(len(alternatives), int(
                    r["status"] == "DEFER" or not machine.analyse(r["cells"]).licensed))
                for candidate in alternatives:
                    self.assertTrue(machine.analyse(candidate["cells"]).licensed)
                    self.assertEqual(candidate["authority"], "NONE")
                    conditional[candidate["code"]] += 1
                if r["status"] == "PROJECTED":
                    grouped[r["code"], machine.analyse(r["cells"]).licensed] += 1
                else:
                    grouped[r["status"]] += 1
            self.assertEqual(grouped, {("INSTALLED_PROPOSAL", True): 103,
                                       ("INSTALLED_PROPOSAL", False): 2,
                                       ("AUTHORED_LEXICAL_PROJECTION", True): 3, "DEFER": 21})
            self.assertEqual(conditional, {
                "CONDITIONAL_DIVINE_NAME": 6, "CONDITIONAL_PLURAL_ALIF": 5,
                "CONDITIONAL_HAMZAT_WASL": 2, "CONDITIONAL_PREFIXED_ARTICLE": 2,
                "CONDITIONAL_HAMZAT_WASL_PLURAL_ALIF": 2, "CONDITIONAL_SUN_ARTICLE": 2,
                "CONDITIONAL_MADDA_PLURAL_ALIF": 1, "CONDITIONAL_MAQSURA_TANWIN": 1,
                "CONDITIONAL_MOON_ARTICLE": 1, "CONDITIONAL_CONTRACTED_SUN_ARTICLE": 1})

    @unittest.skipUnless(os.getenv("NABT_GRADED_ARABIC_NATIVE") == "1", "requires native acquisition owners")
    def test_native_replays_and_unlicensed_lexical_projections(self):
        for text in ("مُحَمَّدٌ", "كِتَابٌ", "الْحَقُّ"):
            for mode in ("wasl", "waqf"):
                r = surface.verify_native(text, mode)
                self.assertEqual((r["status"], r["verified"]), ("VERIFIED_PROJECTION", True), r)
                self.assertEqual(r["authority"], "NONE")
        for text in ("هَذَا", "أُولَئِكَ", "الَّذِي"):
            r = surface.verify_native(text)
            self.assertTrue(r["owner_reply"]["verified"])
            self.assertEqual((r["status"], r["verified"]), ("DEFER", False), r)
