"""Authored contract cases; external UD annotations are evaluated separately."""
from copy import deepcopy
from hashlib import sha256
import unittest

from nabt.cognitive_fde import language_analysis as language
from nabt.errors import NabtError


def request(text, **kwargs):
    return {"schema": language.REQUEST_SCHEMA, "text": text, **kwargs}


class FDELanguageAnalysisTests(unittest.TestCase):
    def test_unseen_nominal_constructions_have_exact_source_assertions(self):
        cases = [
            ("رائد هو يقظ.", [("يقظ", ["رائد"], True)]),
            ("ليس رائد هو متعب.", [("متعب", ["رائد"], False)]),
            ("رائد هو يقظ و صبور.", [("يقظ", ["رائد"], True), ("صبور", ["رائد"], True)]),
            ("فرد ندى. ندى حاضرة.", [("حاضرة", ["ندى"], True)]),
            ("علاقة يراقب. رائد يراقب مرصد.", [("يراقب", ["رائد", "مرصد"], True)]),
            ("مفهوم رائد. فرد رائد. إنَّ رائدًا يقظٌ.", [("يقظ", ["رائد"], True)]),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                report = language.analyze(request(text))
                self.assertEqual(report["status"], "READING_PROPOSED")
                got = [(r["content"]["predicate"], r["content"]["args"], r["content"]["positive"])
                       for r in report["propositions"]]
                self.assertEqual(got, expected)
                self.assertEqual(len(report["review_candidate_ids"]), len(expected))
                self.assertTrue(all(r["world_support"]["name"] == "N" for r in report["propositions"]))
                self.assertFalse(report["truth_boundaries"]["fde_ledger_modified"])

    def test_conditionals_definitions_and_questions_are_not_assertions(self):
        cases = [
            ("إذا ?س هو يقظ فإن ?س هو حاضر.", "conditional", 1),
            ("كلُّ راصدٍ يقظٌ.", "conditional", 1),
            ("تعريف راصد هو شخص و مراقب.", "conditional", 3),
            ("هل رائد هو يقظ؟", "question", 1),
        ]
        for text, kind, count in cases:
            with self.subTest(text=text):
                report = language.analyze(request(text))
                self.assertEqual(report["status"], "READING_PROPOSED")
                self.assertEqual([p["kind"] for p in report["propositions"]], [kind] * count)
                self.assertEqual(report["review_candidate_ids"], [])
                self.assertTrue(all(p["world_support"]["name"] == "N" for p in report["propositions"]))
        conditional = language.analyze(request(cases[0][0]))["propositions"][0]["content"]
        self.assertEqual(conditional["body"], [{"predicate": "يقظ", "args": ["?س"], "positive": True}])
        self.assertEqual(conditional["head"], {"predicate": "حاضر", "args": ["?س"], "positive": True})

    def test_nonassertive_content_remains_an_alternative(self):
        for text, mood in [("ليت رائد هو يقظ.", "WISH"), ("لعل رائد هو يقظ.", "HOPE")]:
            with self.subTest(text=text):
                report = language.analyze(request(text))
                self.assertEqual(report["propositions"], [])
                self.assertEqual(report["review_candidate_ids"], [])
                self.assertEqual(report["alternatives"][0]["mood"], mood)
                self.assertEqual(report["alternatives"][0]["atoms"][0]["predicate"], "يقظ")

    def test_existing_morphology_keeps_unknown_axes_and_marked_marker_evidence(self):
        bare = language.analyze(request("من دار"))["morphology"]["report"]
        marked = language.analyze(request("مِنْ دارٍ"))["morphology"]["report"]
        self.assertEqual(bare["occurrences"][0]["axes"]["kind"]["candidates"], ["noun", "particle", "verb"])
        self.assertEqual(marked["occurrences"][0]["axes"]["kind"]["candidates"], ["particle"])
        self.assertEqual(marked["occurrences"][1]["axes"]["kind"]["candidates"], ["noun"])
        self.assertIsNone(marked["occurrences"][1]["actual_role"])
        self.assertEqual(marked["facts"], [])
        self.assertEqual(marked["recognition_basis"]["content_word_answer_entries_used"], 0)
        self.assertTrue(marked["attachments"])
        self.assertEqual(marked["status"], "DEFER")

    def test_ambiguity_is_correlated_and_never_a_missing_fact(self):
        cases = [
            ("إن رائد يقظ.", {"emphasis", "condition"}),
            ("رائد يقظ.", {"nominal_candidate", "predicate_before_subject_or_unresolved_roles"}),
            ("رائد هو يقظ أو رائد هو متعب.", {"disjunct"}),
        ]
        for text, forms in cases:
            with self.subTest(text=text):
                report = language.analyze(request(text))
                self.assertEqual(report["status"], "DEFER")
                self.assertEqual({a["form"] for a in report["alternatives"]}, forms)
                self.assertEqual(len(report["alternatives"]), 2)
                self.assertEqual(report["review_candidate_ids"], [])
                self.assertTrue(report["pending_obligations"])

    def test_incomplete_document_cannot_smuggle_a_valid_prefix(self):
        report = language.analyze(request("رائد هو يقظ. إن رائد حاضر."))
        self.assertEqual(report["status"], "DEFER")
        self.assertEqual(len(report["propositions"]), 1)
        self.assertFalse(report["propositions"][0]["reading_eligible_for_review"])
        self.assertEqual(report["review_candidate_ids"], [])
        self.assertEqual(report["owner_report"]["document"]["facts"][0]["atom"]["predicate"], "يقظ")

    def test_byte_partition_preserves_marks_whitespace_and_compatibility_forms(self):
        for text in [" \tرَائِدٌ هو يَقِظٌ.\r\n", "أ هو ظاهر.", "ا\u0654 هو ظاهر.",
                     "رائد هو كاتـب.", "ﻻ رائد حاضر.", "رائد\u200f هو يقظ."]:
            with self.subTest(text=repr(text)):
                report = language.analyze(request(text))
                raw = text.encode()
                self.assertEqual(report["source"]["raw_text"].encode(), raw)
                self.assertEqual(report["source"]["sha256"], sha256(raw).hexdigest())
                segments = report["source_partition"]["segments"]
                self.assertEqual(b"".join(s["surface"].encode() for s in segments), raw)
                for segment in segments:
                    span = segment["span"]
                    self.assertEqual(raw[span["start"]:span["end"]], segment["surface"].encode())
                for proposition in report["propositions"]:
                    span = proposition["span"]
                    self.assertEqual(raw[span["start"]:span["end"]].decode(), proposition["surface"])

    def test_occurrence_source_scope_and_reading_remain_in_identity(self):
        base = request("رائد هو يقظ.", source_id="one", scope="first")
        reports = [language.analyze(p) for p in [base, {**base, "source_id": "two"},
                   {**base, "scope": "second"}, {**base, "text": "رائد هو يقظ. رائد هو يقظ."}]]
        ids = [p["identity"]["proposition_id"] for r in reports for p in r["propositions"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in reports:
            for p in r["propositions"]:
                self.assertIn(r["source"]["sha256"], p["identity"]["source"])
                self.assertTrue(p["identity"]["occurrence"].startswith("utf8:"))

    def test_external_request_is_required_for_replay(self):
        original = request("رائد هو يقظ.")
        report = language.analyze(original)
        self.assertTrue(language.verify(report, expected_request=original)["valid"])
        for field in ("content", "identity", "span"):
            changed = deepcopy(report)
            changed["propositions"][0][field] = {}
            self.assertFalse(language.verify(changed, expected_request=original)["valid"])
        changed = deepcopy(report)
        changed["request"]["text"] = "رائد هو متعب."
        self.assertFalse(language.verify(changed, expected_request=original)["valid"])
        self.assertFalse(language.verify(report, expected_request=request("رائد هو متعب."))["valid"])

    def test_no_caller_analysis_or_proof_status_grants_admission(self):
        for key, value in [("accepted", True), ("propositions", []), ("owner", "other"),
                           ("proof_status", "PROVED"), ("world_truth", True)]:
            with self.subTest(key=key), self.assertRaises(NabtError):
                language.analyze({**request("رائد هو يقظ."), key: value})
        for text in (True, None, 10):
            with self.subTest(text=text), self.assertRaises(NabtError):
                language.analyze(request(text))
        with self.assertRaises(NabtError) as error:
            language.analyze(request("س" * language.MAX_TEXT_BYTES))
        self.assertEqual(error.exception.code, "RESOURCE_LIMIT")
        self.assertEqual(error.exception.status, "DEFER")

    def test_unsupported_scope_and_controls_do_not_become_truth(self):
        for text in ("كان رائد يقظًا.", "لم يكتب رائد.", "رائد هو يقظ؟", "رائد\u200f هو يقظ."):
            with self.subTest(text=text):
                report = language.analyze(request(text))
                self.assertEqual(report["status"], "DEFER")
                self.assertFalse(report["review_candidate_ids"])
                self.assertFalse(report["truth_boundaries"]["world_truth_established"])


if __name__ == "__main__":
    unittest.main()
