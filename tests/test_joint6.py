"""Scope must win over arbitrarily confident neural rankings."""

import unittest

from tools.grammar_catalog import counsel6 as c

RULE = "يسمح بمرور القارب إذا لم يتجاوز ارتفاعه ٦ أمتار"


class Joint(unittest.TestCase):
    def test_polarity(self):
        for op, expected in [
            ("لم يتجاوز", ["SUFFICIENT", "SUFFICIENT", "BLOCKED"]),
            ("تجاوز", ["BLOCKED", "BLOCKED", "SUFFICIENT"]),
        ]:
            for val, label in zip("٥٦٧", expected):
                t = (
                    RULE.replace("لم يتجاوز", op)
                    + "، ويبلغ ارتفاع القارب "
                    + val
                    + " أمتار."
                )
                f = c.language.triad.segment(t)
                r, topic, pending = c.resolve(t, f)
                self.assertEqual(r["state"], label)
                self.assertTrue(c.language.verify(t, r))
                self.assertFalse(
                    c.language.verify(t.replace(val + " أمتار.", "٨ أمتار."), r)
                )
                self.assertEqual(topic["surface"], op + " ارتفاعه ٦ أمتار")
                self.assertFalse(pending)

    def test_state_is_not_a_probability(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("needs numpy")
        t = RULE + "، ويبلغ ارتفاع القارب ٧ أمتار."
        card, cue, p = c.resolve(t, c.language.triad.segment(t))
        obj = dict(
            meaning=card,
            linked=cue,
            pending=p,
            kind_features=[0],
            signals=[[1, 0, 0]] * 7,
        )
        params = dict(
            weights=[100.0] * 7,
            bias=[0.0] * 3,
            scale=[1.0] * 7,
            temperature=0.5,
            role_mean=[0.0],
            role_scale=[1.0],
            role_weight=[0.0],
            role_bias=0.0,
        )
        a = c.merge(obj, None, None, params, np)
        self.assertEqual(a["probabilistic_state"], "SUFFICIENT")
        self.assertEqual(a["predicted_state"], "BLOCKED")
        self.assertFalse(a["licensed"])
        self.assertEqual(a["authority"], "NONE")
        self.assertIsNone(c.merge(None, None, None, params, np)["probabilities"])
        obj["signals"][0][0] = float("nan")
        with self.assertRaises(ValueError):
            c.merge(obj, None, None, params, np)

    def test_knowledge_and_withdrawal(self):
        for fact, outcome in [
            ("لا نعلم إن كان ارتفاعه ٧ أمتار", "INCOMPLETE"),
            ("ارتفاع القارب إما ٦ أمتار وإما ٧ أمتار", "INCOMPLETE"),
            ("لم يتجاوز ارتفاع القارب ٥ أمتار", "SUFFICIENT"),
            ("ارتفاع الجسر ٥ أمتار", "DEFER"),
        ]:
            text = RULE + "، و" + fact + "."
            card = c.language.bind(text, c.language.triad.segment(text))
            self.assertEqual(card["state"], outcome, text)
            self.assertFalse(c.language.verify(RULE + ".", card))
            self.assertEqual(
                card, c.language.bind(text, c.language.triad.segment(text))
            )

    def test_independent_cues(self):
        t = "تخصص المنصة ركنا للأفلام التي تقل مدتها عن ١٨ دقيقة، ويستغرق عرض فيلم سمر ١٧ دقيقة."
        self.assertEqual(
            c.language.bind(t, c.language.triad.segment(t))["state"], "SUFFICIENT"
        )
        t = "يمنح التصريح إذا لم يتجاوز سعره ٦ ريالات، وسعره ٧ ريالات."
        self.assertEqual(
            c.language.bind(t, c.language.triad.segment(t))["state"], "BLOCKED"
        )


if __name__ == "__main__":
    unittest.main()
