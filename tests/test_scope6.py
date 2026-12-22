"""Regression test suite for the advisory single-condition parser."""

import json
import unittest
from fractions import Fraction

from tools.grammar_catalog.scope6 import parse, invert, decide, _compare

RULE = "يسمح بمرور القارب إذا لم يتجاوز ارتفاعه ٦ أمتار"
TARGET = RULE + "، ويبلغ ارتفاع القارب ٧ أمتار."


class QuantityTests(unittest.TestCase):
    def test_sensor_not_owner(self):
        for t, state in [
            (
                "يمر الصندوق إن لم يتجاوز وزنه ٣ كيلوغرامات، وسجل الميزان ٤ كيلوغرامات للصندوق.",
                "BLOCKED",
            ),
            (
                "يمر الصندوق إن لم يتجاوز وزنه ٣ كيلوغرامات، وسجل الميزان ٢ كيلوغرامات للباب.",
                "DEFER",
            ),
            (
                "يقبل القياس إذا لم يختلف طول الباب عن ٢ متر، وطول الباب ٢ متر.",
                "SUFFICIENT",
            ),
            ("يقبل القياس إذا اختلف طول الباب عن ٢ متر، وطول الباب ٢ متر.", "BLOCKED"),
            (
                "يعتمد المزاد إذا كان ثمن الصندوق لا يقل عن ٢٠ دينارا، وسعر الصندوق ٢٠ دينارا.",
                "SUFFICIENT",
            ),
            (
                "يعتمد المزاد إذا كان ثمن الصندوق لا يقل عن ٢٠ دينارا، وسعر الباب ٢٠ دينارا.",
                "DEFER",
            ),
            (
                "يشترط أن يساوي عمق المسبح ٦ أمتار بالضبط، وعمق المسبح ٦ أمتار.",
                "SUFFICIENT",
            ),
        ]:
            self.assertEqual(parse(t)["state"], state, t)

    def test_target(self):
        r = parse(TARGET)
        self.assertEqual(
            (r["op"], r["observation_op"], r["state"]), ("LE", "EQ", "BLOCKED")
        )
        self.assertTrue(r["advisory"])
        self.assertEqual(r["cue"], [40, 86])
        self.assertEqual(
            r["trace"][0]["phrase"]["surface"], "لم يتجاوز ارتفاعه ٦ أمتار"
        )
        self.assertEqual(r["evidence"]["surface"], "ويبلغ ارتفاع القارب ٧ أمتار")
        self.assertEqual(r["observed"]["value"], "7")
        self.assertEqual(json.loads(json.dumps(r)), r)

    def test_core(self):
        for op in ("LE", "GE", "GT", "LT", "EQ", "NE"):
            self.assertEqual(invert(invert(op)), op)
            self.assertEqual(decide(op, 3, None), "INCOMPLETE")
            for a in range(-5, 6):
                for b in range(-5, 6):
                    self.assertEqual(
                        {decide(op, a, b), decide(invert(op), a, b)},
                        {"SUFFICIENT", "BLOCKED"},
                    )
        self.assertIsNone(invert("other"))
        for args in [("EQ", True, 1), ("GE", 1, False), ("?", 2, 2), ("LE", 1.5, None)]:
            self.assertEqual(decide(*args), "DEFER")

    def test_intervals(self):
        import operator

        for op in ("LE", "GE", "GT", "LT", "EQ", "NE"):
            for obs in ("LE", "GE", "GT", "LT", "EQ", "NE"):
                for n in (-1, 0, 1):
                    actual = _compare(op, Fraction(0), obs, Fraction(n, 3))
                    states = {
                        decide(op, 0, p)
                        for p in range(-6, 7)
                        if getattr(operator, obs.lower())(p, 2 * n)
                    }
                    self.assertEqual(
                        actual, states.pop() if len(states) == 1 else "INCOMPLETE"
                    )

    def test_rule_negation(self):
        for pred, op, state in (
            ("لم يتجاوز", "LE", "BLOCKED"),
            ("لا يتجاوز", "LE", "BLOCKED"),
            ("يتجاوز", "GT", "SUFFICIENT"),
            ("لا يقل", "GE", "SUFFICIENT"),
            ("لم يقل", "GE", "SUFFICIENT"),
            ("لم يزد", "LE", "BLOCKED"),
            ("لم يساوِ", "NE", "SUFFICIENT"),
            ("لا يساوي", "NE", "SUFFICIENT"),
            ("يساوي", "EQ", "BLOCKED"),
            ("يقل", "LT", "BLOCKED"),
        ):
            case = TARGET.replace("لم يتجاوز", pred)
            if "يقل" in pred:
                case = case.replace("ارتفاعه", "ارتفاعه عن")
            if "يزد" in pred:
                case = case.replace("ارتفاعه", "ارتفاعه على")
            r = parse(case)
            self.assertEqual((r["op"], r["state"]), (op, state), case)

    def test_surface(self):
        for case in (
            TARGET.replace("لم يتجاوز", "لَمْ يَتَجَاوَزْ"),
            TARGET.replace("لم يتجاوز", "لم  يتجـاوز"),
            TARGET.replace("لم يتجاوز", "لم\nيتجاوز"),
        ):
            r = parse(case)
            self.assertEqual(r["state"], "BLOCKED")
            self.assertEqual(
                case.encode()[slice(*r["cue"])].decode(),
                case.split("إذا ")[1].split("،")[0],
            )

    def test_equal_and_decimal(self):
        for a, b, state in [
            ("٦", "۶", "SUFFICIENT"),
            ("+٦٫٥", "+6.501", "BLOCKED"),
            ("−٣٫٢", "-3.20", "SUFFICIENT"),
            ("0.0000000000000000001", "0.0000000000000000002", "BLOCKED"),
        ]:
            case = TARGET.replace("٦", a).replace("٧", b)
            self.assertEqual(parse(case)["state"], state)

    def test_fact_scope(self):
        for fact, op, state in (
            ("لم يتجاوز ارتفاعه ٦ أمتار", "LE", "SUFFICIENT"),
            ("لم يتجاوز ارتفاعه ٧ أمتار", "LE", "INCOMPLETE"),
            ("لم يقل ارتفاعه عن ٧ أمتار", "GE", "BLOCKED"),
            ("يتجاوز ارتفاعه ٦ أمتار", "GT", "BLOCKED"),
            ("لا يساوي ارتفاعه ٧ أمتار", "NE", "INCOMPLETE"),
            ("لا يزيد ارتفاعه على ٥ أمتار", "LE", "SUFFICIENT"),
        ):
            r = parse(RULE + "، و" + fact)
            self.assertEqual(
                (r["op"], r["observation_op"], r["state"]), ("LE", op, state)
            )

    def test_alternatives(self):
        for a, b, state in (
            ("٦", "٧", "INCOMPLETE"),
            ("٧", "٦", "INCOMPLETE"),
            ("٥", "٦", "SUFFICIENT"),
            ("٧", "٨", "BLOCKED"),
            ("٦٫٠٠", "٦٫٠١", "INCOMPLETE"),
            ("۶", "۶", "SUFFICIENT"),
        ):
            case = RULE + f"، وارتفاع القارب إما {a} أمتار وإما {b} أمتار."
            r = parse(case)
            self.assertEqual(r["state"], state, case)
            self.assertEqual(r["reason"], "alternatives")
            self.assertEqual(r["observation_op"], "EQ")
            self.assertIsNone(r["observed"])
            self.assertEqual(len(r["alternatives"]), 2)
            for arm, value in zip(r["alternatives"], [a, b]):
                self.assertEqual(
                    case.encode()[slice(*arm["utf8_span"])].decode(), f"{value} أمتار"
                )
                self.assertEqual(
                    arm["state"], parse(TARGET.replace("٧", value))["state"]
                )
            self.assertEqual(r["trace"][2]["phrase"]["surface"], f"وإما {b} أمتار")
            self.assertEqual(json.loads(json.dumps(r)), r)

    def test_uncertain_or_unrelated_alternatives(self):
        for obs in (
            "ارتفاع الجسر إما ٦ أمتار وإما ٧ أمتار",
            "الجسر ارتفاعه إما ٦ أمتار وإما ٧ أمتار",
            "ارتفاع القارب الآخر إما ٦ أمتار وإما ٧ أمتار",
            "عرض القارب إما ٦ أمتار وإما ٧ أمتار",
            "ارتفاع القارب إما ٦ أمتار وإما عرض القارب ٧ أمتار",
            "ارتفاع القارب إما ٦ أمتار وإما ٧ سم",
            "ارتفاع القارب إما ٦ أمتار وإما ٧ أمتار إلا في الصيف",
            "ارتفاع القارب إما ٦ أمتار وإما ٧ أمتار وإما ٨ أمتار",
            "ارتفاع القارب ٦ أمتار وارتفاعه ٧ أمتار",
            "ارتفاع القارب إما ٦ أمتار",
            "ارتفاع القارب إما ٦ أمتار وإما ليس ٧ أمتار",
            "ارتفاع القارب ليس إما ٦ أمتار وإما ٧ أمتار",
            "ارتفاع القارب إما ٦ أمتار وإما ارتفاع الجسر ٧ أمتار",
        ):
            self.assertEqual(parse(RULE + "، و" + obs)["state"], "DEFER", obs)

    def test_negated_equality(self):
        for pred in (
            "لم يكن ارتفاعه مساويًا لـ",
            "ليس ارتفاع القارب مساويًا لـ",
            "لم يكن ارتفاعه يساوي",
        ):
            r = parse(TARGET.replace("لم يتجاوز ارتفاعه", pred))
            self.assertEqual((r["op"], r["state"]), ("NE", "SUFFICIENT"), pred)
        for pred in (
            "لا يساوي",
            "لم يساوِ",
            "ليس مساويًا لـ",
            "غير مساوٍ لـ",
            "لم يكن مساويًا لـ",
            "≠",
        ):
            for n, expected in [("٦", "BLOCKED"), ("٧", "SUFFICIENT")]:
                case = TARGET.replace(
                    "لم يتجاوز ارتفاعه", "كان ارتفاعه " + pred
                ).replace("٧", n)
                r = parse(case)
                self.assertEqual((r["op"], r["state"]), ("NE", expected), case)
        for rule, obs in [("يساوي", "لا يساوي"), ("لا يساوي", "لا يساوي")]:
            case = (
                TARGET.replace("لم يتجاوز", rule).replace("يبلغ", obs).replace("٧", "٦")
            )
            r = parse(case)
            self.assertEqual(r["observation_op"], "NE")
            self.assertEqual(r["state"], "BLOCKED" if rule == "يساوي" else "SUFFICIENT")

    def test_reject_unsupported_negation(self):
        for case in (
            TARGET.replace("إذا", "حين"),
            TARGET.replace("لم يتجاوز", "بلا تجاوز"),
            TARGET.replace("لم يتجاوز", "لم يتخط"),
            TARGET.replace("لم يتجاوز", "ليس صحيحًا أن يتجاوز"),
            TARGET.replace("لم يتجاوز", "لم لا يساوي"),
            TARGET.replace("لم يتجاوز", "لم يكن غير مساوٍ"),
            TARGET.replace("يبلغ", "ليس صحيحًا أنه يبلغ"),
        ):
            r = parse(case)
            self.assertEqual((r["kind"], r["state"]), ("quantity", "DEFER"), case)

    def test_unknown(self):
        for fact in (
            "",
            "ارتفاعه غير معلوم",
            "لم يعرف ارتفاعه",
            "لم يُقَس ارتفاعه",
            "لا نعلم إن كان ارتفاعه ٧ أمتار",
            "لم يثبت أن ارتفاعه ٧ أمتار",
        ):
            case = RULE + ("، و" + fact if fact else "")
            self.assertEqual(parse(case)["state"], "INCOMPLETE", case)

    def test_abstentions(self):
        for case in (
            TARGET.replace("لم", "لم لا"),
            TARGET.replace("لم", "ليس لم"),
            TARGET.replace("القارب ٧", "الجسر ٧"),
            TARGET.replace("٧", "− ٧"),
            TARGET.replace("٧", "--٧"),
            TARGET.replace("٧ أمتار", "٧ سم"),
            TARGET.replace("٧ أمتار", "٧ لترات"),
            TARGET.replace("ارتفاع القارب", "عرض القارب"),
            TARGET + " إلا للطوارئ",
            TARGET + " وارتفاعه ٣ أمتار",
            TARGET.replace("ويبلغ", "ولم لا يبلغ"),
            TARGET.replace("٧", "حوالي ٧"),
            TARGET.replace("٧", "٧/٢"),
            TARGET.replace("٧", "٧٬٠٠٠"),
            TARGET.replace("٧", "٧ إلى ٨"),
        ):
            self.assertEqual(parse(case)["state"], "DEFER", case)

    def test_lexical_boundaries(self):
        for case in (
            "فيلم يتجاوز ٦ ساعات.",
            "لم يتجاوز ارتفاعه ٦ أمتار",
            "إذا حضر القارب، وارتفاعه ٧ أمتار.",
            "نص عام",
            "يبلغ ارتفاعه ٦ أمتار.",
        ):
            self.assertEqual(parse(case)["kind"], "other")
        r = parse("يسمح بعرض فيلم إذا تجاوز طوله ٦ ساعات، ويبلغ طوله ٧ ساعات.")
        self.assertEqual(r["op"], "GT")
        self.assertEqual(r["state"], "SUFFICIENT")
        self.assertIsNone(r["trace"][0]["negator"])


if __name__ == "__main__":
    unittest.main()
