"""Independent expected readings and counterexamples for the conditional Fiber116 frames."""

from itertools import combinations, product
import unittest

from tools.grammar_catalog.fiber116_algebra import compute
from tools.grammar_catalog.fiber116_styles import analyze


TURN = "قَالَ زَيْدٌ لِخَالِدٍ يَوْمَ الْخَمِيسِ «{}»"


class FiberStyleTests(unittest.TestCase):
    def test_force_and_scope(self):
        cases = [
            ("زَيْدٌ حَكِيمٌ", "خبر اسمي", "ASSERT"),
            ("إِنَّ سَالِمًا حَاضِرٌ", "توكيد", "ASSERT"),
            ("لَيْتَ زَيْدًا حَاضِرٌ", "تمنٍّ", "WISH"),
            ("لَعَلَّ سَالِمًا نَاجِحٌ", "ترجٍّ", "HOPE"),
            ("كَأَنَّ عَادِلًا طَبِيبٌ", "تشبيه", "ASSERT"),
            ("كَانَ زَيْدٌ عَالِمًا", "خبر ماضٍ", "ASSERT"),
            ("صَارَ عَادِلٌ مُجْتَهِدًا", "صيرورة", "ASSERT"),
            ("لَيْسَ حَامِدٌ مُسَافِرًا", "نفي اسمي", "ASSERT"),
            ("كَتَبَ سَامِرٌ كِتَابًا", "خبر فعلي", "ASSERT"),
            ("سَوْفَ يَفْتَحُ بَاسِلٌ الْبَابَ", "استقبال", "ASSERT"),
            ("لَنْ يَقْرَأَ سَالِمٌ كِتَابًا", "نفي فعلي", "ASSERT"),
            ("لَمْ يَكْتُبْ سَالِمٌ كِتَابًا", "نفي فعلي", "ASSERT"),
            ("لَا يُغْلِقُ عَادِلٌ الْبَابَ", "نفي فعلي", "ASSERT"),
            ("هَلْ يَكْتُبُ عَادِلٌ كِتَابًا؟", "استفهام", "QUESTION"),
            ("زَيْدٌ حَاضِرٌ؟", "استفهام", "QUESTION"),
            ("اُكْتُبْ كِتَابًا", "أمر", "COMMAND"),
            ("لَا تَكْتُبْ", "نهي", "PROHIBITION"),
            ("يَا زَيْدُ", "نداء", "VOCATIVE"),
            ("إِنْ تَجْتَهِدْ تَنْجَحْ", "شرط", "ASSERT"),
            ("مَنْ يَدْرُسْ يَنْجَحْ", "شرط", "ASSERT"),
            ("إِنَّمَا زَيْدٌ حَكِيمٌ", "قصر بإنما", "ASSERT"),
            ("مَا زَيْدٌ إِلَّا حَكِيمٌ", "قصر بالنفي والاستثناء", "ASSERT"),
            ("زَيْدٌ طَالِبُ الْعِلْمِ", "إضافة", "ASSERT"),
            ("زَيْدٌ فِي الْمَسْجِدِ", "خبر شبه جملة", "ASSERT"),
            ("الطَّالِبُ الْمُجْتَهِدُ نَاجِحٌ", "تقييد بالوصف", "ASSERT"),
        ]
        for text, kind, force in cases:
            with self.subTest(text=text):
                plan = analyze(text)
                self.assertEqual(plan["kind"], kind)
                self.assertEqual(plan["readings"][0]["force"], force)
                self.assertIsNone(plan["readings"][0]["world_truth"])
                self.assertIsNone(plan["readings"][0]["speaker_intent"])
                self.assertEqual(compute(plan, [])["status"], "LICENSED")
                for witness in ("rule", "text"):
                    self.assertEqual(compute(plan, [witness])["status"], "DEFER")
                self.assertEqual(compute(analyze(text), [])["status"], "LICENSED")

    def test_polar_question_does_not_cancel_negation(self):
        q = analyze("هَلْ لَمْ يَكْتُبْ عَادِلٌ كِتَابًا؟")["readings"][0]
        self.assertEqual((q["force"], q["polarity"], q["tense"]), ("QUESTION", "negative", "past"))
        self.assertEqual(q["governor"]["row"], 59)
        self.assertEqual(q["question_governor"]["row"], 86)
        conditional = analyze("إِنْ تَدْرُسْ تَنْجَحْ")["readings"][0]
        self.assertIsNone(conditional["converse"])
        self.assertIsNone(conditional["occurrence"])

    def test_full_anchor_and_retraction(self):
        for pronoun, verb, role, expected in [("أَنَا", "كَتَبْتُ", "speaker", "زَيْدٌ"),
                                              ("أَنْتَ", "كَتَبْتَ", "addressee", "خَالِدٌ")]:
            body = f"{pronoun} {verb} كِتَابًا أَمْسِ"
            absent = analyze(body)
            self.assertEqual(compute(absent, [])["status"], "DEFER")
            self.assertIsNone(absent["readings"][0]["candidate_name"])
            plan = analyze(TURN.format(body))
            row = plan["readings"][0]
            self.assertEqual(row["initial_reference"]["bound_entity_id"], role)
            span = row["initial_reference"]["span"]
            self.assertEqual(TURN.format(body).encode()[span["start"]:span["end"]], pronoun.encode())
            self.assertEqual(row["candidate_name"], expected)
            self.assertEqual(row["candidate_weekday"], "الْأَرْبِعَاءِ")
            self.assertEqual(compute(plan, [])["minimum_for_current_verdict"]["size"], 5)
            for k in range(6):
                for cut in combinations(["rule", "text", "time", "context", role], k):
                    x = compute(plan, list(cut))
                    self.assertEqual(x["status"], "DEFER" if cut else "LICENSED")
                    reached = set(sum(x["stages"], []))
                    self.assertEqual("anchored" in reached, set(cut).isdisjoint({"text", "rule", role, "context"}))
                    self.assertEqual("dated" in reached, set(cut).isdisjoint({"text", "rule", "time", "context"}))
            self.assertEqual(analyze(TURN.format(body)), plan)

    def test_distinct_speakers_and_calendar_rollover(self):
        msg = TURN.format("أَنَا سَأَكْتُبُ كِتَابًا غَدًا").replace("الْخَمِيسِ", "الْجُمُعَةِ")
        a = analyze(msg)["readings"][0]
        b = analyze(msg.replace("زَيْدٌ", "سَالِمٌ"))["readings"][0]
        self.assertEqual(a["candidate_weekday"], "السَّبْتِ")
        self.assertNotEqual(a["candidate_name"], b["candidate_name"])
        self.assertNotEqual(a["initial_reference"]["context_sha256"], b["initial_reference"]["context_sha256"])

    def test_open_senses_and_attachment(self):
        for text, n, missing in (("زَيْدٌ كَاتِبٌ", 3, "sense"),
                                 ("هَلْ كَانَ زَيْدٌ كَاتِبًا؟", 3, "sense"),
                                 ("زَيْدٌ طَالِبٌ مُجْتَهِدٌ", 2, "attachment")):
            plan = analyze(text)
            self.assertEqual(len(plan["readings"]), n)
            x = compute(plan, [])
            self.assertEqual(x["absent"], [missing])
            self.assertEqual(x["status"], "DEFER")
            self.assertIn("style", set(sum(x["stages"], [])))

    def test_unknown_or_unsupported(self):
        for text in ["", "زيد حكيم", "زَيْدٌ حَكِيمٌ مزيد", "زَيْدٌ حَكِيمٌ. لَا", "إِنَّ زَيْدٌ حَكِيمٌ",
                     "كَانَ زَيْدًا حَكِيمٌ", "لَنْ يَكْتُبْ زَيْدٌ كِتَابًا", "هَلْ لَيْتَ زَيْدًا حَاضِرٌ؟",
                     "لَا تَكْتُبُ", "اُكْتُبْ؟", "زَيْدٌ فِي الْبَيْتُ", "يَا زَيْدٌ",
                     "إِنْ تَجْتَهِدُ تَنْجَحْ", "أَنَا كَتَبْتَ كِتَابًا أَمْسِ", "أَنْتَ كَتَبْتَ كِتَابًا غَدًا",
                     TURN.format("أَنَا كَتَبْتُ كِتَابًا أَمْسِ") + " غَدًا", "هَلْ زَيْدٌ حَكِيمٌ؟.",
                     "زَيْدٌ  حَكِيمٌ", "زَيْدٌ حَكِيمٌ\n", None, 42]:
            self.assertIsNone(analyze(text), text)

    def test_nominal_governor_cases(self):
        for head, a, b in product(["إِنَّ", "كَانَ"], ["زَيْدٌ", "زَيْدًا", "زَيْدٍ"],
                                  ["حَكِيمٌ", "حَكِيمًا", "حَكِيمٍ"]):
            approved = (a, b) == (("زَيْدًا", "حَكِيمٌ") if head == "إِنَّ" else ("زَيْدٌ", "حَكِيمًا"))
            self.assertEqual(analyze(f"{head} {a} {b}") is not None, approved)
