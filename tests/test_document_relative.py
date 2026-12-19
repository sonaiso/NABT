"""Independent examples for the bounded PP-predicate relative construction."""

import unittest

from tools.grammar_catalog.document116.relative import parse_relative


class RelativeClause(unittest.TestCase):
    def test_inner_implicit_subject_and_outer_predicate(self):
        prefix = "سَافَرَ خَالِدٌ. "
        for text, head, relative, verb, patient in (
            ("الطَّالِبُ الَّذِي كَتَبَ الدَّرْسَ فِي الْبَيْتِ.", "الطَّالِبُ", "الَّذِي", "كَتَبَ", "الدَّرْسَ"),
            ("الطالب الذي كتب الدرس في البيت.", "الطالب", "الذي", "كتب", "الدرس"),
        ):
            with self.subTest(text=text):
                source = prefix + text
                main, sub, link = parse_relative(text, len(prefix))
                self.assertEqual((main["status"], sub["status"], link["status"]), ("OK",) * 3)
                self.assertEqual(main["subject"]["surface"], head)
                self.assertEqual(main["phrases"][0]["target"]["kinds"], ["بيت"])
                self.assertEqual(source[slice(*link["span"])], relative)
                self.assertEqual(source[slice(*link["head_span"])], head)
                self.assertEqual(source[slice(*link["subordinate_span"])], verb + " " + patient)
                self.assertEqual(sub["objects"][0]["surface"], patient)
                self.assertEqual(link["return_span"], [source.index(verb) + len(verb)] * 2)
                self.assertTrue(sub["subject"]["implicit"])
                for term in (main["subject"], main["phrases"][0], sub["objects"][0], sub["verb"]):
                    self.assertEqual(source[slice(*term["span"])], term["surface"])

    def test_resumptive_object_is_only_the_suffix(self):
        for text, expected in (
            ("الكتاب الذي قرأه زيد في البيت", "ه"),
            ("الرسالة التي قرأها زيد في البيت", "ها"),
            ("الْكِتَابُ الَّذِي قَرَأَهُ زَيْدٌ فِي الْبَيْتِ", "هُ"),
        ):
            with self.subTest(text=text):
                _, sub, link = parse_relative(text)
                self.assertEqual(link["status"], "OK")
                self.assertEqual(link["return_span"], sub["objects"][0]["span"])
                self.assertEqual(text[slice(*link["return_span"])], expected)
                self.assertEqual(sub["subject"]["kinds"], ["زيد"])

    def test_inner_pp_and_outer_pp_remain_distinct(self):
        for text, phrase, suffix in (
            ("القلم الذي كتب زيد به في البيت", "به", "ه"),
            ("الورقة التي كتب زيد فيها في البيت", "فيها", "ها"),
            ("الكرسي الذي جلس زيد أمامه في البيت", "أمامه", "ه"),
        ):
            with self.subTest(text=text):
                main, sub, link = parse_relative(text)
                self.assertEqual(link["status"], "OK")
                self.assertEqual([p["surface"] for p in main["phrases"]], ["في البيت"])
                self.assertEqual([p["surface"] for p in sub["phrases"]], [phrase])
                self.assertEqual(link["return_span"], sub["phrases"][0]["target"]["span"])
                self.assertEqual(text[slice(*link["return_span"])], suffix)
                self.assertEqual(text[slice(*link["subordinate_span"])].split()[-1], phrase)

    def test_dual_is_inflected(self):
        _, _, link = parse_relative("الطالبان اللذان خرجا في البيت")
        self.assertEqual(link["status"], "OK")
        self.assertEqual((link["grammar"], link["slot"]), ("معرب", "رفع"))

    def test_agreement_and_incompatible_case(self):
        for text in (
            "الطالبة الذي خرج في البيت",
            "الطالب الذي خرجتْ في البيت",
            "الرسالة التي قرأه زيد في البيت",
            "الطالبان الذي خرج في البيت",
            "الطالبان اللذين خرجا في البيت",
            "الطالبان اللذان خرجتا في البيت",
            "القلم الذي كتب زيد بها في البيت",
            "الطالبُ الَّذُي خرج في البيت",
            "الطالبَ الذي خرج في البيت",
        ):
            with self.subTest(text=text):
                main, _, link = parse_relative(text)
                self.assertEqual(link["status"], "REJECT")
                self.assertEqual(main["status"], "REJECT")
                self.assertIsNone(link["return_span"])

    def test_missing_and_multiple_return_candidates(self):
        for text, count in (
            ("الطالب الذي كتب زيد الدرس في البيت", 0),
            ("الطالب الذي خرج هذا في البيت", 0),
            ("الطالب الذي كَتَبَهُ في البيت", 2),
            ("الطالب الذي جَلَسَ أمامه في البيت", 2),
        ):
            with self.subTest(text=text):
                main, _, link = parse_relative(text)
                self.assertEqual(link["status"], "DEFER")
                self.assertEqual(main["status"], "DEFER")
                self.assertIsNone(link["return_span"])
                self.assertEqual(len(link["return_candidates"]), count)

    def test_open_boundaries_and_definiteness(self):
        for text in (
            "الطالب الذي خرج، في البيت", "الطالب الذي. خرج في البيت",
            "الطالب. الذي خرج في البيت", "الطالب الذي خرج", "الطالب في البيت",
            "الطالب الذي خرج في البيت في المدرسة", "طالب الذي خرج في البيت",
            "الطريق الذي قطعه زيد في البيت",
        ):
            with self.subTest(text=text):
                parsed = parse_relative(text)
                self.assertTrue(parsed is None or parsed[2]["status"] != "OK")

    def test_outer_host_cannot_consume_the_hidden_span(self):
        self.assertIsNone(parse_relative("في الذي كتب زيد بالقلم في البيت"))

    def test_boolean_offset_is_not_a_position(self):
        with self.assertRaises(ValueError):
            parse_relative("الطالب الذي خرج في البيت", offset=True)
