"""Source-bound reference examples, counterexamples and real NTP replay."""

from copy import deepcopy
from hashlib import sha256
import unittest

from tools.grammar_catalog import gateway, ntp
from tools.grammar_catalog.document116 import analyze
from tools.grammar_catalog.document116.lexicon import PROFILES

MODE = "licensed-v1"
PEN = "كتب زيد بالقلم. كتب خالد به."
YES = "SCOPED_SOURCE_LICENSE"


def span(text, surface):
    start = text.rindex(surface)
    return [start, start + len(surface)]


def observation(text, surface, claim, ident, positive=True, **fields):
    return dict(id=ident, claim=claim, positive=positive, source_sha256=sha256(text.encode()).hexdigest(),
                span=span(text, surface) if isinstance(surface, str) else surface, **fields)


def point(text, surface, previous, target="noun", ident="w"):
    return observation(text, surface, "reference", ident, antecedent=span(text, previous), target=target)


def anchor(text, surface, target, **kw):
    return observation(text, surface, "anchor", "ctx", target=target, entity="a", **kw)


def application(text, surface, entity):
    return [observation(text, surface, claim, entity+claim, entity=entity)
            for claim in ("binding", "condition", "clearance")]


def doc(text, *ws, gone=()):
    return analyze(dict(text=text, reference_mode=MODE, witnesses=list(ws), withdraw=list(gone)))


class ReferenceTests(unittest.TestCase):
    def test_v1_requests_do_not_silently_change_meaning(self):
        old = analyze({"text": "جلس زيد هنا."})
        self.assertNotIn("references", old)
        self.assertEqual(old["status"], YES)
        self.assertEqual(doc(old["text"])["status"], "DEFER")
        for bad in [None, True, "forced", {}, []]:
            with self.assertRaises(ValueError):
                analyze({"text": PEN, "reference_mode": bad})

    def test_prefix_retraction_and_independent_syntax(self):
        w = point(PEN, "ه", "القلم")
        before = doc(PEN, w)
        self.assertEqual(before["status"], YES)
        ref = before["references"][0]
        self.assertEqual(ref["selected"]["kind"], "قلم")
        self.assertEqual(ref["slot"], "جر")
        self.assertEqual(before["clauses"][1]["application_status"], "DEFER")
        self.assertEqual(doc(PEN)["status"], "DEFER")
        for lost in ["obs.w", "support.c1.p0.reference.r0.0-1", "law.property.قلم", "support.c0.concept"]:
            after = doc(PEN, w, gone=[lost])
            self.assertIsNone(after["compound"]["id"])
            self.assertIsNone(after["references"][0]["selected"])
            self.assertEqual(after["clauses"][1]["proposition_status"], "LICENSED")
        self.assertEqual(before, doc(PEN, w))

    def test_ambiguous_nearer_candidate_does_not_win(self):
        t = "خرج زيد. خرج خالد. هو في البيت."
        a, b = point(t, "هو", "زيد"), point(t, "هو", "خالد", ident="b")
        self.assertEqual(len(doc(t)["references"][0]["candidates"]), 2)
        self.assertEqual(doc(t, a, b)["status"], "CONFLICT")
        for choice, lost, expected in [(a, "b", "زيد"), (b, "w", "خالد")]:
            out = doc(t, a, b, gone=["obs."+lost])
            self.assertEqual(out["references"][0]["selected"]["kind"], expected)
            self.assertEqual(out["compound"], doc(t, choice)["compound"])

    def test_signed_alternatives_are_local(self):
        t = "خرج زيد. خرج خالد. هو في البيت."
        a, b = point(t, "هو", "زيد"), point(t, "هو", "خالد", ident="b")
        against = dict(b, positive=False)
        self.assertEqual(doc(t, a, against)["status"], YES)
        self.assertEqual(doc(t, b, dict(against, id="v"))["status"], "CONFLICT")
        self.assertEqual(doc(t, a, dict(a, id="alt"), gone=["obs.w"])["status"], YES)
        self.assertEqual(doc(t, a, dict(a, id="alt"), gone=["obs.w", "obs.alt"])["status"], "DEFER")

    def test_agreement_does_not_infer_gender_or_number(self):
        for t, pronoun, who, expected in [
            ("خرج زيد. هي في البيت.", "هي", "زيد", "REJECT"),
            ("خرجتْ مريم. هي في البيت.", "هي", "مريم", YES),
            ("خرج زيد. هما في البيت.", "هما", "زيد", "REJECT"),
            ("وصل الطالبان. هما في البيت.", "هما", "الطالبان", YES),
            ("وصل الطالبان. هما خرجتا.", "هما", "الطالبان", "REJECT"),
            ("السكين في البيت. هي في المطبخ.", "هي", "السكين", "DEFER"),
        ]:
            with self.subTest(t=t):
                self.assertEqual(doc(t, point(t, pronoun, who))["status"], expected)

    def test_implicit_and_detached_object(self):
        for t, mention, antecedent in [
            ("خرج زيد. ثم جلس في البيت.", [15, 15], "زيد"),
            ("قرأ زيد الكتاب. إياه قرأ خالد.", "إياه", "الكتاب"),
            ("قرأ زيد الكتاب. قرأه خالد.", "ه", "الكتاب"),
            ("فتح زيد كتابه.", "ه", "زيد"),
            ("خرج زيد. كتابه في البيت.", "ه", "زيد"),
            ("ذهب زيد إلى المدرسة. جلس خالد فيها.", "ها", "المدرسة"),
        ]:
            with self.subTest(t=t):
                r = doc(t, point(t, mention, antecedent))
                self.assertEqual(r["status"], YES)
                self.assertEqual(r["references"][0]["selected"]["antecedent"], span(t, antecedent))

    def test_anchored_participants_and_resumption(self):
        for t, surface, target in [
            ("أنا في البيت.", "أنا", "speaker"),
            ("أَنْتِ في المدرسة.", "أَنْتِ", "addressee"),
            ("كَتَبْتُ بِالْقَلَمِ.", "تُ", "speaker"),
            ("تكتبين الرسالة.", "ي", "addressee"),
            ("أنا كتبتُ الدرس.", "أنا", "speaker"),
        ]:
            with self.subTest(t=t):
                w = anchor(t, surface, target)
                self.assertEqual(doc(t)["status"], "DEFER")
                self.assertEqual(doc(t, w)["status"], YES)
                self.assertTrue(all(not r["selected"] for r in doc(t, w, gone=["obs.ctx"])["references"]))
        t = "وصل الزوار. هم يكتبون."
        r = doc(t, point(t, "هم", "الزوار"))
        self.assertEqual([x["surface"] for x in r["references"]], ["هم", "و"])
        self.assertEqual(r["status"], YES)
        with self.assertRaises(ValueError):
            doc("أنا في البيت.", anchor("أنا في البيت.", "أنا", "addressee"))

    def test_event_and_proposition_are_different(self):
        t = "قرأ زيد الكتاب. فهم خالد ذلك."
        event = doc(t, point(t, "ذلك", "قرأ", "event"))
        prop = doc(t, point(t, "ذلك", "قرأ زيد الكتاب", "proposition"))
        self.assertEqual([event["status"], prop["status"]], [YES, YES])
        self.assertEqual(event["references"][0]["selected"]["value"], "قراءة")
        self.assertEqual(prop["references"][0]["selected"]["value"], "قرأ زيد الكتاب")
        self.assertNotEqual(event["compound"]["id"], prop["compound"]["id"])
        self.assertIsNone(prop["compound"]["external_occurrence"])
        with self.assertRaises(ValueError):
            doc(t, point(t, "ذلك", "قرأ", "proposition"))

    def test_genus_property_attribute_and_capability(self):
        for label, target, kind, field in [
            ("هذا الجنس", "genus", "جنس", "genus"),
            ("هذه الخاصية", "property", "خاصية", "property"),
            ("هذه الصفة", "attribute", "صفة", "attribute"),
            ("هذه القابلية", "capability", "قابلية", "potential"),
        ]:
            t = "كتب زيد بالقلم. شرح خالد " + label + "."
            with self.subTest(t=t):
                w = point(t, label.split()[0], "القلم", target)
                r = doc(t, w)
                self.assertEqual(r["status"], YES)
                self.assertEqual(r["references"][0]["selected"]["value"], PROFILES["قلم"][field])
                self.assertEqual(r["clauses"][1]["objects"][0]["sense"], kind)
                self.assertNotEqual(r["profiles"][kind]["cap"], "write")
                self.assertEqual(doc(t, w, gone=["law."+field+".قلم"])["status"], "DEFER")
        t = "كتب زيد بالقلم. شرح خالد هذه الخاصية."
        self.assertEqual(doc(t, point(t, "هذه", "القلم", "attribute"))["status"], "REJECT")
        with self.assertRaises(ValueError):
            doc(PEN, point(PEN, "ه", "القلم", "property"))

    def test_nominal_and_pp_projections(self):
        for marker, noun, target in [("هذا", "جنس", "genus"), ("هذه", "خاصية", "property"),
                                     ("هذه", "صفة", "attribute"), ("هذه", "قابلية", "capability")]:
            for frame in [f"{marker} {noun}", f"بحث خالد في {marker} ال{noun}"]:
                t = "كتب زيد بالقلم. " + frame + "."
                with self.subTest(t=t):
                    r = doc(t, point(t, marker, "القلم", target))
                    self.assertEqual(r["status"], YES)
                    self.assertEqual(r["references"][0]["selected"]["kind"], noun)
                    if frame.startswith("بحث"):
                        self.assertEqual(r["clauses"][1]["phrases"][0]["reading"], "موضوع البحث")
        t = "كتب زيد بالقلم. بحث خالد فيها."
        r = doc(t, point(t, "ها", "القلم", "attribute"), *application(t, "ها", "p"))
        self.assertEqual(r["status"], YES)
        self.assertEqual(r["clauses"][1]["application_status"], "DEFER")

    def test_scoped_reference_cannot_skip_an_unlicensed_frame(self):
        for t in ["هل خرج زيد؟ هو في البيت.", "لم يخرج زيد. هو في البيت.",
                  "خرج زيد. عبارات بلا تحليل. هو في البيت.", "خرج زيد أو خرج خالد. هو في البيت."]:
            with self.subTest(t=t):
                r = doc(t, point(t, "هو", "زيد"))
                self.assertIsNone(r["references"][-1]["selected"])

    def test_time_and_place(self):
        for mark, delta in [("أمس", -1), ("اليوم", 0), ("غدًا", 1), ("الآن", None)]:
            t = "سافر زيد "+mark+"."
            r = doc(t, anchor(t, mark, "time"))
            self.assertEqual(r["status"], YES)
            self.assertEqual(r["references"][0]["selected"]["day_offset"], delta)
        t = "ذهب زيد إلى المدرسة. جلس خالد هناك."
        self.assertEqual(doc(t, point(t, "هناك", "المدرسة", "place"))["status"], YES)
        with self.assertRaises(ValueError):
            doc(t, point(t, "هناك", "زيد", "place"))
        with self.assertRaises(ValueError):
            doc(t, anchor(t, "هناك", "time"))
        for surface, adverb in [("ه", "بعده"), ("بعدُ", "بعدُ")]:
            t = "خرج زيد. جلس خالد "+adverb+"."
            self.assertEqual(doc(t, point(t, surface, "خرج", "event"))["status"], YES)

    def test_relative_head_return_and_role_are_independent(self):
        for t, who in [
            ("الطالب الذي كتب الدرس في البيت.", "الطالب"),
            ("الطالبة التي كتبت الدرس في البيت.", "الطالبة"),
            ("الطالبة التي كَتَبَتِ الدَّرْسَ في البيت.", "الطالبة"),
            ("الكتاب الذي قرأه زيد في البيت.", "الكتاب"),
            ("القلم الذي كتب زيد به في البيت.", "القلم"),
        ]:
            with self.subTest(t=t):
                r = doc(t)
                self.assertEqual(r["status"], YES)
                self.assertEqual([x["selected"]["antecedent"] for x in r["references"]], [span(t, who)] * 2)
                after = doc(t, gone=["support.c0.relative.reference.t0.structural"])
                self.assertEqual(after["status"], "DEFER")
                self.assertTrue(all(not x["selected"] for x in after["references"]))
        bad = doc("الحجر الذي كتب زيد به في البيت.")
        self.assertEqual(bad["references"][-1]["status"], "LICENSED")
        self.assertNotEqual(bad["status"], YES)
        self.assertEqual(doc("الطالب الذي كتب زيد الدرس في البيت.")["status"], "DEFER")

    def test_individual_and_capability_witnesses(self):
        w = point(PEN, "ه", "القلم")
        ws = [w, *application(PEN, "ه", "b")]
        r = doc(PEN, *ws)
        self.assertEqual(r["clauses"][1]["application_status"], "LICENSED")
        lost = doc(PEN, *ws, gone=["obs.bclearance"])
        self.assertEqual(lost["clauses"][1]["application_status"], "DEFER")
        self.assertEqual(lost["compound"], r["compound"])
        mismatch = doc(PEN, *ws, *application(PEN, "القلم", "a"))
        self.assertEqual(mismatch["clauses"][1]["application_status"], "REJECT")
        t = "كتب زيد بهذا."
        r = doc(t, anchor(t, "هذا", "deictic", kind="قلم"), *application(t, "هذا", "b"))
        self.assertEqual(r["clauses"][0]["application_status"], "REJECT")

    def test_nested_readiness_is_not_concept_identity(self):
        t = "القلم الذي كتب زيد به في البيت."
        bound = application(t, "ه", "p")
        before = doc(t, *bound)
        after = doc(t, *bound, gone=["obs.pcondition"])
        self.assertEqual(before["clauses"][0]["relative"]["clause"]["application_status"], "LICENSED")
        self.assertEqual(after["clauses"][0]["relative"]["clause"]["application_status"], "DEFER")
        self.assertEqual(before["compound"], after["compound"])

    def test_open_slots_are_not_identified_by_guess(self):
        for t, domain in [("من خرج؟", "person"), ("أين زيد؟", "place"), ("متى خرج زيد؟", "time"),
                          ("إذا خرج زيد", "time"), ("ما قرأ زيد؟", "object")]:
            with self.subTest(t=t):
                r = doc(t)
                self.assertEqual(r["status"], "DEFER")
                self.assertEqual(r["references"][0]["domain"], domain)
                self.assertIsNone(r["references"][0]["selected"])

    def test_witnesses_are_exactly_bound(self):
        w = point(PEN, "ه", "القلم")
        for bad in [dict(span=[True, 27]), dict(antecedent=[8, 14]), dict(source_sha256=""),
                    dict(target=True), dict(positive=1), dict(selected=True)]:
            with self.assertRaises(ValueError):
                doc(PEN, dict(w, **bad))
        t = "خَرَجَ زَيْدٌ.\r\nهُوَ فِي الْبَيْتِ."
        row = doc(t, point(t, "هُوَ", "زَيْدٌ"))["references"][0]
        self.assertEqual(t.encode()[slice(*row["utf8_span"])].decode(), "هُوَ")

    def test_verified_gateway_and_forged_projection(self):
        request = ntp.request("document.compose", dict(text=PEN, reference_mode=MODE, witnesses=[point(PEN,"ه","القلم")]))
        receipt = gateway.run(request)
        self.assertTrue(gateway.accept_output(receipt, expected_request=request)["valid"])
        bad = deepcopy(receipt)
        result = bad["execution"]["owner_result"]["owner_result"]
        self.assertEqual(result["status"], YES)
        result["references"][0]["selected"]["value"] = "مفتاح"
        self.assertFalse(gateway.accept_output(bad, expected_request=request)["valid"])
