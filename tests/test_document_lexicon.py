"""Independent surface probes and complete index checks for document116."""

import unicodedata
import unittest

from nabt.alphabet import ALPHABET_ID, parse_word
from nabt.codec import decode_number
from nabt.errors import NabtError
from tools.grammar_catalog.document116.lexicon import (
    LAW_ID,
    PROFILES,
    SCOPE,
    cells,
    from_cells,
    lookup,
)


class DocumentLexicon(unittest.TestCase):
    def test_native_numbers(self):
        expected = {
            "بِ": [6],
            "مِنْ": [94, 99],
            "مَنْ": [92, 99],
            "إِلَى": [114, 88, 111],
            "فِي": [78, 111],
            "ثُمَّ": [13, 95, 92],
            "أَوْ": [112, 107],
        }
        for text, ids in expected.items():
            with self.subTest(text=text):
                self.assertEqual(cells(text), ids)
                self.assertEqual(cells(unicodedata.normalize("NFD", text)), ids)
        self.assertEqual(tuple(cells("ثُمَّ")), parse_word("ثُمْمَ"))
        self.assertEqual(tuple(cells("قَلَم")), parse_word("قَلَمْ"))
        self.assertEqual(tuple(cells("فِي")), parse_word("فِيْ"))

    def test_round_trips_and_source_scope(self):
        self.assertGreaterEqual(len(PROFILES), 130)
        self.assertGreaterEqual(len({p["property"] for p in PROFILES.values()}), 130)
        self.assertEqual(len({p["source"] for p in PROFILES.values()}), len(PROFILES))
        for key, p in PROFILES.items():
            with self.subTest(key=key):
                self.assertEqual(p["alphabet"], ALPHABET_ID)
                self.assertEqual(p["law"], LAW_ID)
                self.assertEqual(p["scope"], SCOPE)
                for field in (
                    "genus",
                    "property",
                    "attribute",
                    "potential",
                    "condition",
                    "clearance",
                    "cap",
                ):
                    self.assertTrue(p[field].strip())
                self.assertEqual(cells(p["lemma"]), p["cells"])
                self.assertEqual(list(decode_number(p["number"])), p["cells"])
                self.assertIn(key, from_cells(p["cells"]))
                self.assertIn(key, lookup(p["lemma"]))
                self.assertIn(key, lookup(unicodedata.normalize("NFD", p["lemma"])))
                self.assertIn(key, lookup(key.partition("#")[0]))
                self.assertNotIn("occurrence", p)
                self.assertNotIn("licensed", p)

    def test_ambiguity(self):
        self.assertEqual(lookup("العلم"), ["علم", "علم#راية"])
        self.assertEqual(lookup("الْعَلَمِ"), ["علم#راية"])
        self.assertEqual(lookup("الْعِلْمُ"), ["علم"])
        self.assertEqual(lookup("عُمَان"), ["عمان#بلد"])
        self.assertEqual(lookup("عَمَّان"), ["عمان"])
        self.assertEqual(lookup("الجُمَل"), ["جمل#تراكيب"])
        self.assertEqual(lookup("الجَمَل"), ["جمل"])
        # Even all marks and all cells do not disambiguate the two senses.
        for values in (lookup("الْعَيْنُ"), from_cells(cells("عَيْن"))):
            self.assertEqual(values, ["عين", "عين#نبع"])

    def test_citation_and_inflection(self):
        for text in ("الْقَلَمِ", "ٱلْقَلَمُ", "القلم", "قَلَمٌ", "قلم", "قَلَمًا", "قَلَماً"):
            self.assertEqual(lookup(text), ["قلم"])
        self.assertEqual(lookup("الطَّالِبُ"), ["طالب"])
        self.assertEqual(lookup("السَّبُّورَةِ"), ["سبورة"])
        self.assertEqual(lookup("مَدْرَسَةً"), ["مدرسة"])
        self.assertEqual(lookup("مَاءً"), ["ماء"])
        self.assertEqual(lookup("إِرْبِدَ"), ["إربد"])
        self.assertEqual(lookup("الآنَ"), ["آن"])
        self.assertEqual(lookup("الْأَرْشِيفِ"), ["أرشيف"])

    def test_counterexamples(self):
        for text in (
            "الْقَلَمٌ",
            "الْقُلَمِ",
            "إلقلم",
            "قَلَّمَ",
            "قلم؟",
            "كتاب قلم",
            "الْأَرْشِيْفٌُ",
            "ماءًا",
            "مَدْرَسَةًا",
            "قََلَم",
            "مدرسه",
            "احمد",
            "زَيْدٌٌ",
            "القَلَمِّ",
            "الزَّيد",
            "كِتَاُب",
            "لاوجودله",
            "",
        ):
            with self.subTest(text=text):
                self.assertEqual(lookup(text), [])
        for text in ("قلم", "لًْ", "فِيّْ", "اََ", "َ", "في البيت", ""):
            with self.assertRaises(ValueError):
                cells(text)
        for seq in ([True], [116], [-1], ["6"]):
            with self.assertRaises(ValueError):
                from_cells(seq)
        with self.assertRaises(NabtError) as error:
            lookup("س" * 200)
        self.assertEqual(error.exception.code, "RESOURCE_LIMIT")

    def test_examples_across_disciplines(self):
        oracle = {
            "الْمِفْتَاحِ": "open",
            "مِسْطَرَةٍ": "measure",
            "الْقِطَارِ": "travel",
            "الْمُخْتَبَرِ": "contain",
            "زَيْدٌ": "act",
            "الطَّالِبَةُ": "learn",
            "الْحِبْرِ": "write",
            "الْفِهْرِسِ": "contain",
            "صَبَاحًا": "time",
            "الْمِجْهَرِ": "observe",
            "الْحَارِسُ": "guard",
        }
        for text, cap in oracle.items():
            with self.subTest(text=text):
                self.assertEqual([PROFILES[k]["cap"] for k in lookup(text)], [cap])
