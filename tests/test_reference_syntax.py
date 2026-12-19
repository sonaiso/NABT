"""Independent, source-aligned oracles for the opt-in host/slot rules."""

import unittest

from tools.grammar_catalog.document116.clause import is_verb, parse_clause


def read(text, offset=0):
    return parse_clause(text, offset, references=True)


class ReferenceSyntax(unittest.TestCase):
    def test_legacy_and_opt_in_are_isolated(self):
        source = "كتابه في البيت"
        original = parse_clause(source)
        self.assertEqual(original["status"], "DEFER")
        self.assertEqual(read(source)["status"], "OK")
        self.assertEqual(parse_clause(source), original)
        self.assertFalse(is_verb("كتبوا"))
        self.assertTrue(is_verb("كتبوا", references=True))
        with self.assertRaises(ValueError):
            parse_clause(source, references=1)
        with self.assertRaises(ValueError):
            parse_clause(source, relative_object=True)

    def test_genitive_boundaries_and_ta_restoration(self):
        prefix = "سافر زيد. "
        text = "كِتَابِي فِي مَدْرَسَتِهَا"
        c = read(text, len(prefix))
        self.assertEqual(c["status"], "OK")
        for term, raw, suffix, kind in (
            (c["subject"], "كِتَابِ", "ي", "كتاب"),
            (c["phrases"][0]["target"], "مَدْرَسَتِ", "هَا", "مدرسة"),
        ):
            self.assertEqual(term["kinds"], [kind])
            self.assertEqual(term["surface"], raw)
            pronoun = term["possessor"]
            self.assertEqual((pronoun["slot"], pronoun["reference_family"]), ("جر", "genitive_suffix"))
            self.assertEqual(pronoun["surface"], suffix)
            self.assertEqual(term["span"][1], pronoun["span"][0])
            for row in (term, pronoun):
                self.assertEqual((prefix + text)[slice(*row["span"])], row["surface"])
        self.assertEqual(c["phrases"][0]["target"]["restored"], "مَدْرَسَةِ")

    def test_noun_and_preposition_suffixes(self):
        c = read("كتب زيد كتابه بقلمه")
        self.assertEqual(c["status"], "OK")
        self.assertEqual(c["objects"][0]["possessor"]["alternatives"], ["هُ"])
        self.assertEqual(c["phrases"][0]["target"]["possessor"]["alternatives"], ["هِ"])
        for text in ("كتب زيد بِقَلَمِهُ", "كتب زيد بِهُ", "كتب زيد لَهِ"):
            self.assertEqual(read(text)["phrases"][0]["status"], "REJECT", text)
        for word in ("الكتابه", "كتابٌه", "مدرسةها", "كِتَابُي"):
            self.assertEqual(read(word + " في البيت")["status"], "REJECT", word)
        self.assertNotIn("possessor", read("أخ في البيت")["subject"])

    def test_adverb_with_an_attached_pronoun(self):
        c = read("جَلَسَ زَيْدٌ أَمَامَهَا بَعْدَهُ")
        self.assertEqual(c["status"], "OK")
        for pp, category, head, suffix in (
            (c["phrases"][0], "ظرف مكان", "أَمَامَ", "هَا"),
            (c["phrases"][1], "ظرف زمان", "بَعْدَ", "هُ"),
        ):
            self.assertEqual((pp["category"], pp["status"]), (category, "OK"))
            self.assertEqual(pp["head"]["surface"], head)
            self.assertEqual(pp["target"]["surface"], suffix)
            self.assertEqual(pp["target"]["role"], "مضاف إليه")
            self.assertEqual(pp["surface"], head + suffix)
        self.assertEqual(read("زيد أَمَامِي")["phrases"][0]["status"], "OK")
        self.assertEqual(read("زيد أَمَامُهُ")["phrases"][0]["status"], "REJECT")

    def test_fixed_time_and_place_are_distinct_from_conjunction(self):
        for word, category in (
            ("ثَمَّ", "ظرف مكان"), ("هُنَالِكَ", "ظرف مكان"), ("ثَمَّةَ", "ظرف مكان"),
            ("قَبْلُ", "ظرف زمان"), ("بَعْدُ", "ظرف زمان"),
        ):
            pp = read(word + " زيد")["phrases"][0]
            self.assertEqual((pp["category"], pp["target"]["grammar"]), (category, "مبني"))
        self.assertEqual(read("ثُمَّ جَلَسَ زيد")["markers"][0]["operator"], "ثُمَّ")

    def test_actor_spans_exclude_nun_and_separator(self):
        for source, actor, person in (
            ("كَتَبْتُ", "تُ", 1), ("كَتَبْنَا", "نَا", 1), ("أَخَذْنَا القلم", "نَا", 1),
            ("خَرَجْتُمَا", "تُمَا", 2), ("جَلَسْتُنَّ", "تُنَّ", 2), ("جَلَسْتُمْ", "تُمْ", 2),
            ("كَتَبُوا", "و", 3), ("كَتَبْنَ", "نَ", 3), ("يَكْتُبَانِ", "ا", 3),
            ("تَكْتُبِينَ", "ي", 2), ("يَكْتُبُونَ", "و", 3), ("تَكْتُبْنَ", "نَ", 2),
            ("لَمْ يَكْتُبُوا", "و", 3), ("لَنْ تَكْتُبِي", "ي", 2),
        ):
            with self.subTest(source=source):
                c = read(source)
                self.assertEqual(c["status"], "OK")
                term = c["subject"]
                self.assertEqual((term["surface"], term["person"]), (actor, person))
                self.assertEqual(term["reference_family"], "subject_suffix")
                self.assertEqual(source[slice(*term["span"])], actor)
        self.assertEqual(read("خَرَجَا")["subject"]["host_gender"], "m")
        self.assertEqual(read("خَرَجَتَا")["subject"]["host_gender"], "f")

    def test_object_suffixes_and_orthographic_constraints(self):
        for text, actor, patient in (
            ("كَتَبُوهُ", "و", "هُ"), ("ضَرَبَنِي زَيْدٌ", "زَيْدٌ", "نِي"),
            ("حَمَلَنَا زَيْدٌ", "زَيْدٌ", "نَا"), ("كَتَبْتِهِ", "تِ", "هِ"),
            ("لَنْ يَكْتُبُوهُ", "و", "هُ"),
        ):
            c = read(text)
            self.assertEqual(c["status"], "OK", text)
            self.assertEqual(c["subject"]["surface"], actor)
            obj = c["objects"][0]
            self.assertEqual((obj["surface"], obj["reference_family"]), (patient, "object_suffix"))
        for text in ("كَتَبُو", "كَتَبُواهُ", "لَمْ يَكْتُبُونَ", "كَتَبْتِهُ"):
            self.assertEqual(read(text)["status"], "REJECT", text)

    def test_ambiguities_are_retained(self):
        for word in ("كتبنا", "كتبت", "تَكْتُبَانِ"):
            c = read(word)
            self.assertEqual(c["status"], "DEFER", word)
            self.assertGreater(len(c["alternatives"]), 1)
        c = read("كتب زيد بك")
        self.assertEqual(c["phrases"][0]["status"], "DEFER")
        self.assertCountEqual(c["phrases"][0]["target"]["alternatives"], ["كَ", "كِ"])

    def test_nominal_predicate_and_apposition(self):
        c = read("هَذَا قَلَمٌ")
        self.assertEqual(c["action"], "تصنيف")
        self.assertEqual(c["subject"]["reference_family"], "demonstrative")
        self.assertEqual(c["objects"][0]["role"], "خبر")
        self.assertEqual(c["objects"][0]["slot"], "رفع")
        c = read("فهم خالد هذه الخاصية")
        self.assertEqual(c["status"], "OK")
        self.assertEqual(len(c["objects"]), 1)
        self.assertEqual(c["objects"][0]["specifier"]["surface"], "الخاصية")
        self.assertEqual(read("هذا القلم في البيت")["subject"]["specifier"]["slot"], "رفع")
        self.assertEqual(read("هذه القلم في البيت")["status"], "REJECT")

    def test_detached_person_and_resumptive_are_separate(self):
        for text, actor, suffix in (
            ("هُمْ يَكْتُبُونَ", "هُمْ", "و"), ("أَنَا كَتَبْتُ", "أَنَا", "تُ"),
            ("أَنْتِ تَكْتُبِينَ", "أَنْتِ", "ي"),
        ):
            c = read(text)
            self.assertEqual(c["status"], "OK", text)
            self.assertEqual(c["subject"]["surface"], actor)
            self.assertEqual(c["subject"]["resumptive"]["surface"], suffix)
        for text in ("أَنْتِ كَتَبْتَ", "هِيَ يَكْتُبُ", "هُوَ تَكْتُبُ"):
            self.assertNotEqual(read(text)["status"], "OK", text)

    def test_detached_object_and_dual_demonstrative(self):
        c = read("إِيَّاهُ رَأَى زَيْدٌ")
        self.assertEqual(c["status"], "OK")
        self.assertEqual(c["objects"][0]["reference_family"], "independent")
        self.assertEqual(c["objects"][0]["slot"], "نصب")
        self.assertEqual(read("إِيَّاهُ فِي الْبَيْتِ")["status"], "REJECT")
        self.assertEqual(read("هَذَانِ في البيت")["subject"]["grammar"], "معرب")
        self.assertEqual(read("هَذَيْنِ في البيت")["status"], "REJECT")
        self.assertEqual(read("زيد في هذين")["phrases"][0]["status"], "OK")

    def test_outer_operator_licenses_jussive_selection(self):
        c = parse_clause("يَخْرُجْ", references=True, condition_jussive=True)
        self.assertEqual((c["status"], c["verb"]["slot"]), ("OK", "جزم"))
        self.assertEqual(parse_clause("يَخْرُجُ", references=True, condition_jussive=True)["status"], "REJECT")
        self.assertEqual(read("يَخْرُجْ")["status"], "REJECT")

    def test_dual_ta_and_verb_gender(self):
        from tools.grammar_catalog.document116.relative import parse_relative

        main, sub, link = parse_relative("الطالبتان اللتان خرجتا في البيت")
        self.assertEqual(main["subject"]["kinds"], ["طالبة"])
        self.assertEqual(main["subject"]["number"], "dual")
        self.assertEqual(sub["subject"]["host_gender"], "f")
        self.assertEqual(link["status"], "OK")
        self.assertEqual(parse_relative("الطالبتان اللتان خرجا في البيت")[2]["status"], "REJECT")
