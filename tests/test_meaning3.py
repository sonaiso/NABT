import unittest
from tools.grammar_catalog.paired4 import bind, verify, triad, meaning


class Tests(unittest.TestCase):
    def test_equal(self):
        for op in meaning.OPS:
            self.assertEqual(
                meaning.compare(op, 3, 3),
                "SUFFICIENT" if op in ("EQ", "LE", "GE") else "BLOCKED",
            )
        self.assertEqual(meaning.compare("GE", 0, None), "INCOMPLETE")
        self.assertEqual(meaning.compare("EQ", 1, True), "DEFER")

    def test_premises(self):
        from itertools import product

        for a in product([None, True, False], repeat=6):
            self.assertEqual(
                meaning.analogy(*a),
                "BLOCKED"
                if False in a
                else "INCOMPLETE"
                if None in a
                else "SUFFICIENT",
            )

    def test_binding(self):
        for text, label in [
            ("يلزم وزن لا يقل عن ٢ كغ، والوزن ٢٠٠٠ غرام.", "SUFFICIENT"),
            ("يلزم وزن يزيد على ٢ كغ، والوزن ٢٠٠٠ غرام.", "BLOCKED"),
            ("يجب أن تتجاوز الحرارة ٣ درجات، وبلغت ٢ درجة.", "BLOCKED"),
            ("يلزم طول لا يتجاوز ٣ امتار، والطول ٣١٠ سم.", "BLOCKED"),
            ("يلزم طول يساوي ٢٫٥ متر، والطول ٢٥٠ سم.", "SUFFICIENT"),
            ("يلزم طول يساوي ٢ متر، والطول ٢ ثانية.", "DEFER"),
            ("يلزم طول يساوي ٢ متر، والطول مجهول.", "INCOMPLETE"),
            ("يلزم طول يساوي ٢ متر، والطول ٢ أو ٣ متر.", "DEFER"),
            (
                "يلحق اللوح بالباب لعلة امتصاص الماء، وثبت امتصاص الباب للماء.",
                "INCOMPLETE",
            ),
            (
                "يلحق اللوح بالباب لعلة امتصاص الماء، ولم نعرف هل يمتص اللوح الماء.",
                "INCOMPLETE",
            ),
            ("يلحق اللوح بالباب لعلة امتصاص الماء، واللوح لا يمتص الماء.", "BLOCKED"),
            (
                "يلحق اللوح بالباب لعلة امتصاص الماء، وثبت امتصاص اللوح الماء.",
                "SUFFICIENT",
            ),
        ]:
            card = bind(text, triad.segment(text))
            self.assertEqual(card["state"], label, text)
            self.assertTrue(verify(text, card))
            short = text.split("،")[0] + "."
            self.assertFalse(verify(short, card))
            self.assertEqual(bind(short, triad.segment(short))["state"], "DEFER")
            self.assertEqual(bind(text, triad.segment(text)), card)
            self.assertFalse(verify(text, dict(card, relation="reused")))


if __name__ == "__main__":
    unittest.main()
