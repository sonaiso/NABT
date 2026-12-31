"""Source and retraction oracles for the document owner. NTP is the public boundary."""

import unittest
from hashlib import sha256

from tools.evidence_lifecycle_v1 import ResourceLimit
from tools.grammar_catalog.document116 import analyze

DOC = "كتب زيد بالقلم في البيت. ثم خرج زيد إلى المدرسة صباحًا."
ANA = "أَخَذَ زَيْدٌ الْقَلَمَ. ثُمَّ كَتَبَ زَيْدٌ بِهِ فِي الْبَيْتِ."


def one(text=DOC, **kw):
    return analyze(dict(text=text, **kw))


def premise(text, claim, bounds, ident, sign=True, **kw):
    return dict(
        source_sha256=sha256(text.encode()).hexdigest(),
        id=ident,
        span=bounds,
        claim=claim,
        positive=sign,
        **kw,
    )


def states(r):
    return {x["id"]: x["status"] for x in r["graph"]}


class DocumentComposition(unittest.TestCase):
    def test_link_and_qualifiers(self):
        row = one()
        self.assertEqual(row["status"], "SCOPED_SOURCE_LICENSE")
        self.assertEqual(
            [p["surface"] for c in row["clauses"] for p in c["phrases"]],
            ["بالقلم", "في البيت", "إلى المدرسة", "صباحًا"],
        )
        self.assertEqual(row["links"][0]["relation"], "sequence")
        self.assertEqual(row["links"][0]["cue"]["cells"], [13, 95, 92])
        self.assertEqual(row["compound"]["members"], ["c0.concept", "c1.concept"])
        self.assertEqual(row["compound"]["common_types"][0]["kind"], "زيد")
        self.assertFalse(row["compound"]["identity_of_individuals_inferred"])
        self.assertFalse(row["links"][0]["causal_entailment"])
        self.assertIsNone(row["compound"]["external_occurrence"])
        self.assertIsNone(row["compound"]["external_cause"])

    def test_surface_restoration(self):
        t = "  كَتَبَ زَيْدٌ بِالْقَلَمِ، وَقَرَأَ خَالِدٌ فِي الْمَكْتَبَةِ.\r\nثم جلس خالد في البيت! "
        r = one(t)
        self.assertEqual([c["sentence"] for c in r["clauses"]], [0, 0, 1])
        self.assertEqual("".join(c["boundary"] + c["text"] for c in r["clauses"]) + r["suffix"], t)
        self.assertEqual([edge["relation"] for edge in r["links"]], ["coordination", "sequence"])
        for c in r["clauses"]:
            self.assertEqual(c["text"], t[slice(*c["span"])])
            for p in c["phrases"]:
                self.assertEqual(t.encode()[slice(*p["utf8_span"])].decode(), p["surface"])

    def test_all_members_and_boundaries_are_necessary(self):
        for key in (
            "c0.frame",
            "c1.frame",
            "c1.concept",
            "link1",
            "compound",
            "c0.p0.attachment",
            "c0.p1.attachment",
            "c1.p0.semantic",
            "c1.p1.semantic",
        ):
            with self.subTest(key=key):
                r = one(withdraw=["support." + key])
                self.assertIsNone(r["compound"]["id"])
                self.assertEqual(r["compound"]["status"], "DEFER")
                self.assertIsNone(r["compound"]["label"])

    def test_type_loss_is_local_and_reversible(self):
        before = one()
        after = one(withdraw=["law.property.قلم"])
        self.assertEqual(states(after)["c0.proposition"], "LICENSED")
        self.assertEqual(states(after)["c0.p0.attribute"], "DEFER")
        self.assertEqual(states(after)["c0.concept"], "DEFER")
        self.assertEqual(after["clauses"][1], before["clauses"][1])
        self.assertEqual(one(), before)

    def test_conjunction_does_not_override_local_failures(self):
        r = one("كَتَبَ زَيْدٌ بِالْقَلَمُ فِي الْبَيْتِ. ثم خرج زيد.")
        self.assertEqual([p["status"] for p in r["clauses"][0]["phrases"]], ["REJECT", "LICENSED"])
        self.assertEqual(r["clauses"][1]["status"], "LICENSED")
        self.assertEqual(r["status"], "REJECT")
        self.assertEqual(one("كتب زيد بالمفتاح.")["status"], "REJECT")
        self.assertEqual(one("فتح زيد الباب بالمفتاح.")["status"], "SCOPED_SOURCE_LICENSE")

    def test_between_requires_both_mentions(self):
        t = "جلس زيد بين البيت والمدرسة."
        self.assertEqual(one(t)["compound"]["status"], "LICENSED")
        self.assertEqual(one(t, withdraw=["law.property.مدرسة"])["compound"]["status"], "DEFER")
        self.assertEqual(one("جلس زيد بين البيت.")["status"], "DEFER")

    def test_ambiguous_attachment(self):
        t = "قرأ زيد الكتاب في المكتبة."
        self.assertEqual(one(t)["status"], "DEFER")
        w = premise(t, "attachment", [t.index("في"), len(t) - 1], "location")
        self.assertEqual(one(t, witnesses=[w])["compound"]["status"], "LICENSED")
        self.assertEqual(one(t, witnesses=[w], withdraw=["obs.location"])["status"], "DEFER")

    def test_witnessed_reference(self):
        self.assertEqual(ANA[14:23], "الْقَلَمَ")
        self.assertEqual(ANA[47:49], "هِ")
        w = premise(ANA, "reference", [47, 49], "pen", antecedent=[14, 23])
        self.assertEqual(one(ANA)["status"], "DEFER")
        self.assertEqual(one(ANA, witnesses=[w])["compound"]["status"], "LICENSED")
        lost = one(ANA, witnesses=[w], withdraw=["obs.pen"])
        self.assertEqual(lost["status"], "DEFER")
        self.assertNotIn("antecedent", lost["clauses"][1]["phrases"][0]["target"])
        self.assertEqual(states(lost)["c1.proposition"], "LICENSED")
        self.assertEqual(
            one(ANA, witnesses=[w], withdraw=["support.c0.concept"])["clauses"][1]["status"], "DEFER"
        )
        for patch in (
            dict(antecedent=[14, 22]),
            dict(span=[47, True]),
            dict(source_sha256="wrong"),
            dict(positive=1),
        ):
            with self.assertRaises(ValueError):
                one(ANA, witnesses=[dict(w, **patch)])

    def test_individual_requirements_and_alternatives(self):
        t = "كتب زيد بالقلم."
        ws = [
            premise(t, k, [t.index("القلم"), len(t) - 1], k, entity="example")
            for k in ("binding", "condition", "clearance")
        ]
        ws.append(dict(ws[-1], id="other"))
        before = one(t, witnesses=ws)
        one_left = one(t, witnesses=ws, withdraw=["obs.clearance"])
        neither = one(t, witnesses=ws, withdraw=["obs.clearance", "obs.other"])
        self.assertEqual(states(one_left)["c0.application"], "LICENSED")
        self.assertEqual(states(neither)["c0.application"], "DEFER")
        self.assertEqual(before["compound"], neither["compound"])
        counter = dict(ws[-1], id="counter", positive=False)
        self.assertEqual(states(one(t, witnesses=ws + [counter]))["c0.application"], "CONFLICT")
        with self.assertRaises(ValueError):
            one(t, witnesses=ws + [dict(counter, entity="elsewhere")])

    def test_local_negation_and_question_scope(self):
        r = one("هل كتب زيد بالقلم؟ لم يكتب زيد بالقلم.")
        self.assertEqual([c["mode"] for c in r["clauses"]], ["question", "negation"])
        self.assertEqual(r["compound"]["status"], "LICENSED")
        self.assertFalse(r["world_truth_established"])
        self.assertFalse(r["compound"]["adopted"])

    def test_polarity_requires_scope_review(self):
        for t in (
            "الكتاب في الحقيبة. الكتاب ليس في الحقيبة.",
            "وصل القطار إلى المحطة عند الفجر. لم يصل القطار إلى المحطة عند الفجر.",
            "كتب زيد بالقلم. خرج زيد. لم يكتب زيد بالقلم.",
        ):
            r = one(t)
            self.assertEqual(r["status"], "DEFER", t)
            self.assertEqual(r["links"][-1]["polarity_review"], ["c0"])
        self.assertEqual(
            one("لم يعمل المصعد في الصباح. عمل المصعد في المساء.")["compound"]["status"], "LICENSED"
        )

    def test_uncovered_data_are_retained(self):
        r = one("جلس زيد في البيت. تبلورت الفرضية في التحليل الطيفي. عاد زيد إلى البيت.")
        self.assertEqual(r["status"], "DEFER")
        self.assertEqual(r["clauses"][1]["status"], "DEFER")
        self.assertEqual(len(r["compound"]["members"]), 3)
        self.assertNotEqual(r["clauses"][0]["concept_id"], None)
        self.assertEqual(one("جلس زيد في البيت.")["coverage"]["authority"], "RETRIEVAL_ONLY")

    def test_no_splicing(self):
        t = "كتب زيد بالقلم. خرج زيد من البيت. جلس زيد في المدرسة."
        r = one(t, withdraw=["support.c1.frame"])
        self.assertEqual([s["members"] for s in r["supported_spans"]], [["c0.concept"], ["c2.concept"]])
        self.assertEqual([s["node"] for s in r["pending"]], ["c1.frame"])
        self.assertEqual(one(t)["supported_spans"][0]["links"], ["link1", "link2"])

    def test_native_cells_and_polysemy(self):
        r = one("كَتَبَ زَيْدٌ بِالْقَلَمِ.")
        self.assertEqual(r["clauses"][0]["phrases"][0]["cells"], [6])
        self.assertEqual(r["coverage"]["terms"][-1]["masks"][0], [6])
        self.assertEqual(
            set(r["coverage"]["terms"][-1]["dictionary_alternatives"]), {"mukhtar:pen", "mukhtar:lot"}
        )
        self.assertIn("قلم", {v.get("heading") for v in r["coverage"]["citations"].values()})
        self.assertEqual(len(one("زيد")["coverage"]["terms"][0]["masks"][0]), 4)

    def test_limits_bad_requests_and_mutation(self):
        with self.assertRaises(ResourceLimit):
            one("جلس زيد. " * 65)
        with self.assertRaises(ValueError):
            one("...؟")
        for patch in (
            {"withdraw": ["missing"]},
            {"owner": "invalid"},
            {"adopted": True},
            {"withdraw": [True]},
        ):
            with self.assertRaises(ValueError):
                one(**patch)
        row = one()
        row["profiles"]["قلم"]["cells"].clear()
        self.assertTrue(one()["profiles"]["قلم"]["cells"])

    def test_ambiguous_case_preserved(self):
        r = one("في البيت. ثم دخل زيد.")
        self.assertEqual(r["clauses"][0]["phrases"][0]["status"], "LICENSED")
        self.assertEqual(r["status"], "DEFER")
        self.assertEqual(one("كتب زيد بالقلم. ثم جلس زيد في البيت.")["compound"]["status"], "LICENSED")
        self.assertEqual(one("كتب زيد بالقلم. ثُمِّ جلس زيد في البيت.")["status"], "REJECT")
