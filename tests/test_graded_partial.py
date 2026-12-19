"""Differential checks for the conditional literal A116 mark counter."""
from itertools import product
import json
import unittest

from nabt.alphabet import CARRIERS, HARAKAT, MAX_CELLS, parse_word
from nabt.machine import Machine
from tools.grammar_catalog import graded_partial as partial, graded_segments as sg


class PartialTests(unittest.TestCase):
    def assertExhaustive(self, *fragments):
        """Small direct enumeration using the strict parser and full inspection."""
        token = "".join(fragments)
        options = [(s,) if len(s) == 2 else tuple(s + m for m in HARAKAT) for s in fragments]
        expected = {mode: [] for mode in sg.MODES}
        for sequence in product(*options):
            cells = parse_word("".join(sequence))
            for mode in sg.MODES:
                if sg.inspect(cells, mode)["admitted"]:
                    expected[mode].append(list(cells))
        got = partial.count(token)
        self.assertEqual(got["status"], "COUNTED")
        self.assertEqual(got["source"], token)
        self.assertEqual(got["table_sha256"], Machine().table_sha256)
        self.assertEqual(got["length"], len(fragments))
        self.assertEqual(got["missing"], sum(len(s) == 1 for s in fragments))
        self.assertEqual(got["modes"], list(sg.MODES))
        self.assertEqual(got["authority"], "NONE")
        self.assertFalse(got["reading_selected"])
        self.assertFalse(got["following_word_checked"])
        for mode, paths in expected.items():
            self.assertIs(type(got["counts"][mode]), int)
            self.assertEqual(got["counts"][mode], len(paths), (token, mode))
            self.assertEqual(got["singleton"][mode], paths[0] if len(paths) == 1 else None)

    def test_every_carrier_and_every_fixed_cell_matches_inspection(self):
        for c in CARRIERS:
            self.assertExhaustive(c)
            for m in HARAKAT:
                self.assertExhaustive(c + m)

    def test_missing_marks_and_merging_prefixes_match_inspection(self):
        for parts in (("ك", "ت", "ب"), ("ك", "تَ", "ب"), ("بَ", "ا"),
                      ("تَ", "دْ", "ت"), ("قُ", "و", "ل"), ("سِ", "يْ", "ر"),
                      ("ء", "م", "م"), ("كْ", "ت", "ب"), ("فَ", "كْ", "تْ", "بَ")):
            self.assertExhaustive(*parts)
        self.assertEqual(partial.count("كتب")["counts"],
                         {"ibtida": 48, "wasl": 45, "fasl": 45, "waqf": 48})

    def test_boundary_specific_singleton_is_never_selected(self):
        r = partial.count("تَدْت")
        only = list(parse_word("تَدْتْ"))
        self.assertEqual(r["singleton"], {"ibtida": only, "waqf": only, "wasl": None, "fasl": None})
        self.assertEqual((r["source"], r["missing"], r["reading_selected"]), ("تَدْت", 1, False))
        self.assertFalse(any(partial.count("فَكْتْبَ")["counts"].values()))
        self.assertFalse(any(partial.count("اب")["counts"].values()))

    def test_nonliteral_orthography_is_never_silently_folded(self):
        self.assertEqual(partial.count("بَا")["features"], ["ALIF"])
        for token, features in (("مُحَمَّدٌ", {"SHADDA", "TANWIN"}),
                                ("آدَم", {"MADDA"}), ("تَاة", {"ALIF", "TA_MARBUTA"}),
                                ("أُولَٰئِكَ", {"DAGGER_ALIF", "HAMZA_SEAT"}),
                                ("ا\u0654", {"ALIF", "COMBINING_HAMZA"}),
                                ("أإؤئ", {"HAMZA_SEAT"}), ("ٱلْهُدَى", {"HAMZAT_WASL", "ALIF_MAQSURA"}),
                                ("تـك", {"TATWEEL"}), ("abc", {"UNKNOWN_CARRIER"})):
            r = partial.count(token)
            self.assertEqual((r["status"], r["source"]), ("DEFER", token))
            self.assertEqual(set(r["features"]), features)
            self.assertIsNone(r["counts"])
            self.assertIsNone(r["singleton"])

    def test_malformed_tokens_and_runtime_budget(self):
        for token in ("", None, 1, b"x", "\ud800", "بَ بَ", "بَ،", "بَْ", "َك", "تُّّ", "كّْ"):
            self.assertEqual(partial.count(token)["status"], "REJECT", repr(token))
        self.assertEqual(partial.count("ك" * (MAX_CELLS + 1))["code"], "RESOURCE_LIMIT")
        self.assertEqual(partial.count("كَ" * MAX_CELLS)["length"], MAX_CELLS)

    def test_large_exact_counts_split_by_a_single_visible_mark(self):
        word = "كتب" * 40
        total = partial.count(word)
        split = [partial.count(word[0] + m + word[1:]) for m in HARAKAT]
        for mode in sg.MODES:
            self.assertGreater(total["counts"][mode], 2**128)
            self.assertEqual(total["counts"][mode], sum(p["counts"][mode] for p in split))
            self.assertIsNone(total["singleton"][mode])

    def test_mutation_does_not_pollute_corpus_cache(self):
        p = partial.count("بَا")
        self.assertEqual(json.loads(json.dumps(p)), p)
        p["modes"].clear()
        p["counts"]["wasl"] = 99
        p["singleton"]["wasl"].clear()
        p["features"].clear()
        r = partial.count("بَا")
        self.assertEqual(r["modes"], list(sg.MODES))
        self.assertEqual(r["counts"]["wasl"], 1)
        self.assertEqual(r["singleton"]["wasl"], list(parse_word("بَاْ")))
        self.assertEqual(r["features"], ["ALIF"])
