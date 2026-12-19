"""A written match preserves competing readings and licenses none of them."""
from collections import Counter
from hashlib import sha256
from importlib.resources import files
import json
import unittest
from unittest.mock import patch

from nabt import word_reader
from nabt.alphabet import parse_word
from nabt.errors import NabtError
from tools.grammar_catalog import graded_roles as roles


class GradedRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = roles.inventory(include_rows=True)

    def read(self, text):
        result = roles.lookup(text)
        self.assertEqual(result["surface"], text)
        self.assertEqual(result["source_sha256"], sha256(text.encode()).hexdigest())
        self.assertEqual(result["status"], "DEFER")
        self.assertEqual(result["authority"], "NONE")
        for field in ("root_licensed", "semantic_selection", "role_licensed", "complete"):
            self.assertIs(result[field], False)
        self.assertEqual(result, json.loads(json.dumps(result)))
        for hit in result["alternatives"]:
            row = self.report["rows"][hit["row"]]
            self.assertEqual(row, {k: v for k, v in hit.items() if k != "match"})
            self.assertTrue(hit["requirements"])
        return result

    def labels(self, text):
        return {r["role"] for r in self.read(text)["alternatives"]}

    def test_word_owner_and_script_ambiguities_are_preserved(self):
        man = self.read("مَنْ")
        self.assertEqual(man["word_owner"], word_reader.read_words("مَنْ"))
        self.assertEqual(len(man["word_owner"]["occurrences"][0]["alternatives"]), 3)
        self.assertTrue({"relative_lexeme", "interrogative", "conditional_jussive"} <= self.labels("مَنْ"))
        self.assertNotIn("preposition", self.labels("مَنْ"))
        self.assertEqual(self.labels("مِنْ"), {"particle_min_preposition", "preposition"})
        self.assertEqual(self.labels("من"), self.labels("مِنْ") | self.labels("مَنْ"))
        self.assertIn("missing_marks", self.read("مَن")["pending"])
        self.assertEqual(self.read("ضَرَبْتُ")["word_owner"]["status"], "READ")

    def test_roles_never_granted_by_particles_or_attachment(self):
        self.assertTrue({"conjunction", "oath", "accompaniment_waw"} <= self.labels("وَ"))
        self.assertTrue({"preposition", "purpose", "imperative_lam"} <= self.labels("لِ"))
        self.assertEqual(self.labels("تْ"), {"feminine_past_ta"})
        self.assertIn("attached_subject_pronoun", self.labels("تُ"))
        self.assertNotIn("feminine_past_ta", self.labels("تُ"))
        na = self.read("نَا")
        self.assertEqual({r["role"] for r in na["alternatives"]},
                         {"attached_" + k + "_pronoun" for k in ("subject", "object", "genitive")})
        for row in na["alternatives"]:
            self.assertIn("independent_interpreted_source", row["requirements"])
            self.assertIn("after_stem", row["features"]["positions"])
        self.assertEqual(self.labels("نَاْ"), self.labels("نَا"))
        self.assertEqual(self.labels("كَ"), {"preposition", "attached_object_pronoun", "attached_genitive_pronoun"})
        self.assertFalse(self.read("بَتُ")["alternatives"])  # never cut the final ت

    def test_rule_specific_conditions_and_ambiguity(self):
        self.assertTrue({"negative_genus", "negative_poetic", "prohibition",
                         "negative_conjunction"} <= self.labels("لَا"))
        self.assertTrue({"masdariyya", "negative_hijazi", "relative_lexeme",
                         "interrogative", "conditional_jussive"} <= self.labels("مَا"))
        self.assertEqual(self.labels("مَاْ"), self.labels("مَا"))
        self.assertEqual(self.labels("لَوْلَا"), {"conditional", "prevention_by_existence", "exhortation"})
        self.assertIn("time_adverb", self.labels("إِذْ"))
        self.assertIn("place_adverb", self.labels("عِنْدَ"))
        self.assertIn("verb_noun", self.labels("صَهْ"))
        self.assertIn("sound_noun", self.labels("غَاقِ"))

    def test_built_words_and_duals_keep_installed_paradigm(self):
        for text, role, inflection in (("هَذَا", "demonstrative", "built"),
                                       ("أُولَئِكَ", "demonstrative", "built"),
                                       ("الَّذِي", "relative", "built"),
                                       ("هَذَانِ", "demonstrative", "inflected"),
                                       ("اللَّتَيْنِ", "relative", "inflected")):
            with self.subTest(text=text):
                rows = [r for r in self.read(text)["alternatives"]
                        if r["witness"]["kind"] == "discourse_paradigm"]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["role"], role + "_lexeme")
                self.assertEqual(rows[0]["features"]["construction"], inflection)
        other_order = self.read("الَّذِي")
        self.assertEqual(other_order["alternatives"][0]["match"], "SAME_MARK_SETS")
        self.assertFalse(self.read("هُذَا")["alternatives"])

    def test_two_written_carriers_have_seven_dictionary_spans_and_no_root(self):
        expected = {"يد": "يَدٌ", "خد": "خَدٌّ", "دم": "دَمٌ", "أخ": "أَخٌ",
                    "عم": "عَمٌّ", "أب": "أَبٌ", "أم": "أُمٌّ"}
        self.assertEqual(list(expected), self.report["short_spellings"])
        raw = files("nabt").joinpath("data/source_evidence/mukhtar_sihah.txt").read_bytes()
        for spelling, text in expected.items():
            with self.subTest(spelling=spelling):
                result = self.read(text)
                self.assertEqual(result["written_carriers"], 2)
                self.assertIn("short_written_noun", self.labels(spelling))
                row, = result["alternatives"]
                self.assertEqual(row["features"], {"spelling": spelling, "written_carriers": 2})
                w = row["witness"]
                self.assertIn(("ال" + spelling).encode(), raw[w["start_byte"]:w["end_byte"]])
        self.assertEqual(self.labels("أَمْ"), {"conjunction"})
        self.assertEqual(self.labels("أُمٌّ"), {"short_written_noun"})
        self.assertTrue({"conjunction", "short_written_noun"} <= self.labels("أم"))

    def test_replay_all_passages_and_cell_examples(self):
        report = self.report
        self.assertEqual(report, json.loads(json.dumps(report)))
        self.assertEqual(len(report["cells"]), 116)
        self.assertEqual(report["covered_cells"] + report["uncovered_cells"], 116)
        self.assertLess(report["installed_cells"], report["covered_cells"])
        self.assertGreater(report["uncovered_cells"], 0)
        self.assertFalse(report["complete"])
        kinds = Counter(r["witness"]["kind"] for r in report["rows"])
        self.assertEqual(kinds, report["counts"])
        self.assertEqual(kinds["discourse_paradigm"], 19)
        self.assertEqual(kinds["governor_guide"], 95)
        books = {name: files("nabt").joinpath("data/source_evidence", name + ".txt").read_bytes()
                 for name in roles._BOOKS}
        for r in report["rows"]:
            w = r["witness"].get("rule", r["witness"])
            if w["kind"] == "passage":
                book = books[w["source"]]
                self.assertEqual(sha256(book).hexdigest(), w["source_sha256"])
                excerpt = book[w["start_byte"]:w["end_byte"]]
                self.assertEqual(sha256(excerpt).hexdigest(), w["span_sha256"])
                lo, hi = w["lines"]
                self.assertEqual(excerpt, b"".join(book.splitlines(keepends=True)[lo-1:hi]))
        for idx, item in report["cells"].items():
            self.assertEqual(parse_word(item["surface"]), (int(idx),))
            self.assertEqual(int(idx) in report["uncovered_ids"], not item["roles"])
            self.assertEqual(len(item["examples"]), min(report["example_limit_per_cell"], item["occurrences"]))
            for example in item["examples"]:
                row = report["rows"][example["row"]]
                self.assertEqual(row["role"], example["role"])
                form = row["template"]
                _, _, start, end = word_reader._clusters(form)[example["position"]]
                self.assertEqual(form[start:end], item["surface"])

    def test_unsupported_forms_conflicts_and_source_drift(self):
        gap = self.read("عَعْ")
        self.assertFalse(gap["alternatives"])
        self.assertIn("no_compatible_installed_template", gap["pending"])
        for text in ("", True, "تَُ", "ُ", "مَنْ مَا", "x"):
            with self.subTest(text=text), self.assertRaises(NabtError):
                roles.lookup(text)
        for pin in ("_AFFIX_PIN", "_DISCOURSE_PIN"):
            with patch.object(roles, pin, "0"*64), self.assertRaises(NabtError) as failure:
                roles.lookup("مَنْ")
            self.assertEqual(failure.exception.status, "DEFER")
        with patch.dict(roles._BOOKS, qatr="0"*64), self.assertRaises(NabtError):
            roles.inventory()
