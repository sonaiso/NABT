"""Open variables never name an individual, time or place by themselves."""

import unittest

from tools.grammar_catalog.document116.reference_forms import readings
from tools.grammar_catalog.document116.variables import parse_variable


class ReferenceVariables(unittest.TestCase):
    def test_interrogative_frames(self):
        for text, domain, role, slot, actor in (
            ("أين زيد؟", "place", "ظرف مكان", "نصب", "زيد"),
            ("متى خرج زيد؟", "time", "ظرف زمان", "نصب", "زيد"),
            ("مَنْ خَرَجَ؟", "person", "مبتدأ", "رفع", None),
            ("ما قرأ زيد؟", "object", "مفعول به مقدم", "نصب", "زيد"),
            ("ماذا قرأ خالد؟", "object", "مفعول به مقدم", "نصب", "خالد"),
            ("كيف خرج زيد؟", "state", "حال", "نصب", "زيد"),
            ("من في البيت؟", "person", "مبتدأ", "رفع", None),
            ("من زيد؟", "person", "خبر مقدم", "رفع", "زيد"),
        ):
            with self.subTest(text=text):
                c = parse_variable(text, 0, True)
                v = c["variable"]
                self.assertEqual((c["mode"], c["status"]), ("question", "DEFER"))
                self.assertEqual((v["domain"], v["role"], v["slot"]), (domain, role, slot))
                self.assertEqual(v["operator_readings"], readings(v["surface"], "interrogative"))
                self.assertEqual(c["subject"] and c["subject"]["surface"], actor)
                self.assertNotIn("antecedent", v)
                self.assertNotIn("entity", v)

    def test_variable_takes_the_return_of_its_verb(self):
        for source in ("من خرج", "من قرأ الدرس", "مَنْ قَرَأَ الدَّرْسَ"):
            c = parse_variable(source, 4, True)
            self.assertIsNone(c["subject"])
            self.assertEqual(c["variable"]["predicate_role"], "فاعل")
            end = c["verb"]["span"][1]
            self.assertEqual(c["variable"]["return_span"], [end, end])
            if "قرأ" in source:
                self.assertEqual(c["objects"][0]["surface"], "الدرس")

    def test_conditional_and_lexical_alternatives(self):
        for source, domain, alternative in (
            ("مَنْ خَرَجَ", "person", "relative"),
            ("متى خرج زيد", "time", "interrogative"),
            ("أينما خرج زيد", "place", None),
            ("إذا خرج زيد", "time", "time"),
        ):
            c = parse_variable(source, 0, False)
            v = c["variable"]
            self.assertEqual((c["mode"], c["status"]), ("conditional", "DEFER"))
            self.assertEqual((v["domain"], v["family"]), (domain, "conditional"))
            if alternative:
                self.assertIn(alternative, {row["family"] for row in v["alternatives"]})

    def test_do_not_consume_prepositions_or_negation(self):
        for text in ("مِنْ زيد", "مِنَ البيت خرج زيد؟", "من البيت خرج زيد؟", "ما خرج زيد", "ما قرأ زيد"):
            self.assertIsNone(parse_variable(text, 0, False))
        self.assertEqual(parse_variable("ما قرأ زيد", 0, True)["variable"]["alternative_mode"], "negation")

    def test_retain_source_and_boundaries(self):
        prefix = "خرج عمرو.\r\n"
        text = "أَيْنَ   زَيْدٌ"
        c = parse_variable(text, len(prefix), True)
        for row in (c["variable"], c["subject"]):
            a, b = row["span"]
            self.assertEqual((prefix + text)[a:b], row["surface"])
        for invalid in ("أين، زيد", "أين\nزيد", "أين", "أَيْنُ زيد", "ذهب زيد"):
            self.assertIsNone(parse_variable(invalid, 0, True))
        self.assertEqual(parse_variable("أين زيدًا؟", 0, True)["status"], "REJECT")

    def test_conditional_jussive_is_not_a_question(self):
        c = parse_variable("مَنْ يَخْرُجْ", 0, False)
        self.assertEqual(c["verb"]["slot"], "جزم")
        self.assertEqual(c["status"], "DEFER")
        self.assertIsNone(c["subject"])
        c = parse_variable("مَنْ يَخْرُجُ", 0, True)
        self.assertEqual(c["verb"]["slot"], "رفع")
        self.assertEqual(c["status"], "DEFER")
        c = parse_variable("إِذَا يَخْرُجُ زَيْدٌ", 0, False)
        self.assertEqual(c["verb"]["slot"], "رفع")

    def test_quantity_retains_unknown_scope(self):
        c = parse_variable("كم كتابا قرأ زيد؟", 0, True)
        self.assertEqual(c["variable"]["domain"], "numeric")
        self.assertIsNone(c["variable"]["slot"])
        self.assertEqual(c["status"], "DEFER")
        self.assertTrue(c["unassigned"])
