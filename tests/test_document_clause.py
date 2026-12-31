"""Independent sentence and occurrence oracles for the bounded clause owner."""

import unittest

from tools.grammar_catalog.document116.clause import is_verb, parse_clause


class Clause(unittest.TestCase):
    def test_three_independent_restrictions(self):
        c = parse_clause("كتب زيد الدرس بالقلم في المدرسة على الورقة.")
        self.assertEqual(c["status"], "OK")
        self.assertEqual(c["action"], "كتابة")
        self.assertEqual(c["subject"]["surface"], "زيد")
        self.assertEqual([o["surface"] for o in c["objects"]], ["الدرس"])
        self.assertTrue(c["assumptions"])
        self.assertEqual(
            [(p["operator"], p["cells"], p["target"]["surface"]) for p in c["phrases"]],
            [("بِ", [6], "القلم"), ("فِي", [78, 111], "المدرسة"), ("عَلَى", [68, 88, 111], "الورقة")],
        )
        self.assertEqual([p["status"] for p in c["phrases"]], ["OK"] * 3)

    def test_positions_and_repeated_complements(self):
        prefix = "وصلت سلمى. "
        source = prefix + "فِي الْبَيْتِ كَتَبَ زَيْدٌ بِالْقَلَمِ وَبِالْحِبْرِ."
        c = parse_clause(source[len(prefix) :], len(prefix))
        self.assertEqual(c["status"], "OK")
        self.assertEqual([p["surface"] for p in c["phrases"]], ["فِي الْبَيْتِ", "بِالْقَلَمِ", "وَبِالْحِبْرِ"])
        rows = [c["subject"], c["verb"], *c["phrases"]]
        for p in c["phrases"]:
            self.assertEqual(p["status"], "OK")
            rows.append(p["target"])
            if "conjunction" in p:
                rows.append(p["conjunction"])
        for row in rows:
            self.assertEqual(source[slice(*row["span"])], row["surface"])

    def test_no_blind_prefix_cut(self):
        for word in ("بَقِيَ", "بَلَغَ", "كَتَبَ", "وَضَعَ", "فَهِمَ", "سَافَرَ"):
            self.assertTrue(is_verb(word))
            row = parse_clause(word + " زَيْدٌ فِي الْبَيْتِ.")
            self.assertEqual(row["verb"]["surface"], word)
            self.assertEqual(len(row["phrases"]), 1)
        self.assertEqual(parse_clause("سافر زيد إلى المدرسة")["status"], "OK")

    def test_passive_and_mood(self):
        c = parse_clause("فُتِحَ الْبَابُ بِالْمِفْتَاحِ.")
        self.assertEqual((c["voice"], c["subject"]["role"]), ("passive", "نائب فاعل"))
        self.assertFalse(c["objects"])
        for s, mode in (
            ("لَا يَكْتُبُ زَيْدٌ بِالْقَلَمِ.", "negation"),
            ("لَا تَكْتُبْ بِالْقَلَمِ.", "prohibition"),
            ("اُكْتُبْ بِالْقَلَمِ.", "command"),
            ("سَيَكْتُبُ زَيْدٌ بِالْقَلَمِ.", "future"),
            ("أَلَمْ يَخْرُجِ الْوَلَدُ مِنَ الْبَيْتِ؟", "question"),
        ):
            with self.subTest(s=s):
                c = parse_clause(s)
                self.assertEqual((c["status"], c["mode"]), ("OK", mode))
        self.assertEqual(c["polarity"], "negative")
        self.assertEqual(c["verb"]["slot"], "جزم")
        self.assertEqual([m["operator"] for m in c["markers"]], ["أَ", "لَمْ"])
        for s in ("لَمْ يَكْتُبُ زَيْدٌ.", "لَنْ يَكْتُبْ زَيْدٌ.", "جَلَسَ زَيْدٌ الْكِتَابَ.", "يَكْتُبَ زَيْدٌ."):
            self.assertEqual(parse_clause(s)["status"], "REJECT", s)

    def test_nominal_and_negative(self):
        for s in ("الكتاب ليس في الحقيبة", "ليس الكتاب في الحقيبة", "ليس في الحقيبة الكتاب"):
            c = parse_clause(s)
            self.assertEqual((c["status"], c["mode"], c["voice"]), ("OK", "negation", "nominal"))
            self.assertEqual(c["subject"]["kinds"], ["كتاب"])
        c = parse_clause("فِي الْبَيْتِ كِتَابٌ.")
        self.assertEqual(c["subject"]["role"], "مبتدأ")
        self.assertEqual(c["status"], "OK")
        c = parse_clause("فِي الْبَيْتِ.")
        self.assertEqual(c["status"], "DEFER")
        self.assertEqual(c["phrases"][0]["status"], "OK")

    def test_pp_failure_is_local(self):
        c = parse_clause("كَتَبَ زَيْدٌ بِالْقَلَمُ فِي الْبَيْتِ.")
        self.assertEqual(c["status"], "OK")
        self.assertEqual([p["status"] for p in c["phrases"]], ["REJECT", "OK"])
        self.assertEqual(parse_clause("قرأ زيد في")["phrases"][0]["status"], "DEFER")
        self.assertEqual(parse_clause("كتب زيد في المدرسةَ")["phrases"][0]["status"], "REJECT")

    def test_attachment_and_lexical_alternatives(self):
        c = parse_clause("قَرَأَ زَيْدٌ الْكِتَابَ فِي الْمَكْتَبَةِ.")
        self.assertTrue(c["phrases"][0]["ambiguous"])
        self.assertEqual(c["phrases"][0]["status"], "OK")
        self.assertEqual(parse_clause("كتب زيد بك")["phrases"][0]["status"], "DEFER")
        for s in ("كبر زيد في المدينة", "كتبت بالقلم", "كتب الكتاب في المدرسة"):
            self.assertEqual(parse_clause(s)["status"], "DEFER", s)
        self.assertEqual(parse_clause("كَبِرَ زَيْدٌ.")["action"], "كبر السن")
        self.assertEqual(parse_clause("كَبُرَ الْبَيْتُ.")["action"], "عظم الحجم")

    def test_pronouns_and_inflection(self):
        c = parse_clause("ثُمَّ قَرَأَ الْكِتَابَ")
        self.assertTrue(c["subject"]["implicit"])
        self.assertEqual(c["subject"]["span"], [c["verb"]["span"][1]] * 2)
        self.assertEqual(c["subject"]["pronoun_form"], "هو")
        c = parse_clause("لَمْ يَكْتُبْنَ بِهِ.")
        self.assertEqual((c["verb"]["grammar"], c["verb"]["slot"]), ("مبني", "جزم"))
        self.assertEqual((c["subject"]["surface"], c["subject"]["pronoun_form"]), ("نَ", "هن"))
        self.assertTrue(c["phrases"][0]["target"]["pronoun"])
        self.assertEqual(parse_clause("كتب زيد بِالْقَلَمَيْنِ")["phrases"][0]["status"], "OK")
        self.assertEqual(parse_clause("كتب زيد بِالْقَلَمَانِ")["phrases"][0]["status"], "REJECT")

    def test_adverb_and_joining(self):
        c = parse_clause("ذهب زيد من البيت إلى المدرسة صباحًا")
        self.assertEqual([p["category"] for p in c["phrases"]], ["جار ومجرور", "جار ومجرور", "ظرف زمان"])
        c = parse_clause("جلس زيد بين البيت والمدرسة خلال النهار.")
        self.assertEqual(c["phrases"][0]["co_targets"][0]["surface"], "المدرسة")
        self.assertEqual(c["phrases"][1]["category"], "ظرف زمان")
        self.assertEqual(parse_clause("جلس زيد بين البيت.")["phrases"][0]["status"], "DEFER")
        c = parse_clause("بحثت سلمى في الأرشيف وفي الفهرس")
        self.assertEqual(c["status"], "OK")
        self.assertEqual([p["target"]["kinds"] for p in c["phrases"]], [["أرشيف"], ["فهرس"]])

    def test_source_boundaries(self):
        for extra in ("1", "١", "T", "★", "غريب"):
            c = parse_clause("جلس زيد " + extra + " في البيت")
            self.assertNotEqual(c["status"], "OK")
            self.assertEqual(c["phrases"][0]["surface"], "في البيت")
        self.assertEqual(parse_clause("كتب زَُيد بالقلم")["status"], "REJECT")
        self.assertNotEqual(parse_clause("خرج زيد. دخل خالد")["status"], "OK")
        with self.assertRaises(ValueError):
            parse_clause("جلس زيد", True)

    def test_connected_vowels_and_missing_agreement(self):
        for bad in ("لَمْ يَخْرُجِ زَيْدٌ مِنَ الْبَيْتِ.", "تَكْتُبُ زَيْدٌ فِي الْبَيْتِ.", "يَكْتُبُ نَحْنُ بِالْقَلَمِ."):
            self.assertNotEqual(parse_clause(bad)["status"], "OK", bad)
        c = parse_clause("جَاءَ زَيْدٌ مَعَ خَالِدٍ.")
        self.assertEqual(c["status"], "OK")
        self.assertEqual(c["phrases"][0]["category"], "مصاحبة")
        self.assertEqual(c["phrases"][0]["head"]["role"], "ظرف منصوب وهو مضاف")
        self.assertEqual(c["phrases"][0]["target"]["role"], "مضاف إليه")
        c = parse_clause("سافر زيد إلى المدرسة")
        self.assertEqual(c["verb"]["tense"], "past")

    def test_source_noise_retained(self):
        s = "كتب زيد 42 test ★ بالقلم في المدرسة"
        c = parse_clause(s, 5)
        self.assertEqual(c["status"], "DEFER")
        self.assertEqual([p["target"]["kinds"] for p in c["phrases"]], [["قلم"], ["مدرسة"]])
        self.assertEqual([t["surface"].strip() for t in c["unassigned"]], ["42", "test", "★"])
        for t in c["unassigned"]:
            self.assertEqual((" " * 5 + s)[slice(*t["span"])], t["surface"])
