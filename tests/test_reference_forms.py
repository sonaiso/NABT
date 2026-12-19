"""Independent form, mark, cell and retraction probes for reference analysis."""

import unittest
from unicodedata import normalize

from nabt.codec import decode_number
from tools.grammar_catalog.document116.proof import DEFER, LICENSED, Graph
from tools.grammar_catalog.document116.reference_forms import _inventory, derive, readings


class ReferenceForms(unittest.TestCase):
    def test_detached_case_and_person(self):
        for nominative, accusative, person, gender, number in (
            ("أَنَا", "إِيَّايَ", 1, None, "sg"),
            ("نحن", "إيانا", 1, None, "pl"),
            ("أنتِ", "إياكِ", 2, "f", "sg"),
            ("أنتما", "إياكما", 2, None, "dual"),
            ("هو", "إياه", 3, "m", "sg"),
            ("هي", "إياها", 3, "f", "sg"),
            ("هما", "إياهما", 3, None, "dual"),
            ("هن", "إياهن", 3, "f", "pl"),
        ):
            for raw, slot in ((nominative, "رفع"), (accusative, "نصب")):
                with self.subTest(raw=raw):
                    row, = readings(raw, "independent")
                    self.assertEqual((row["person"], row["gender"], row["number"]), (person, gender, number))
                    self.assertEqual((row["slot"], row["grammar"]), (slot, "مبني"))

    def test_surface_is_not_a_host_rule(self):
        for family, slot in (("subject_suffix", "رفع"), ("object_suffix", "نصب"), ("genitive_suffix", "جر")):
            row, = readings("نا", family)
            self.assertEqual((row["person"], row["number"], row["slot"]), (1, "pl", slot))
        self.assertEqual(readings("ني", "genitive_suffix"), [])
        self.assertEqual(readings("ي", "object_suffix"), [])
        self.assertEqual(readings("كتبوا", "subject_suffix"), [])
        self.assertEqual(readings("وا", "subject_suffix"), [])
        self.assertEqual(readings("كتابه", "genitive_suffix"), [])
        self.assertEqual({r["person"] for r in readings("و", "subject_suffix")}, {2, 3})

    def test_marks_retain_or_resolve_alternatives(self):
        for raw, family in (("ك", "genitive_suffix"), ("أنت", "independent"), ("إياك", "independent")):
            self.assertEqual({r["gender"] for r in readings(raw, family)}, {"m", "f"})
            self.assertEqual([r["gender"] for r in readings(raw + "ِ", family)], ["f"])
        self.assertEqual({r["form"] for r in readings("ه", "object_suffix")}, {"هُ", "هِ"})
        self.assertEqual({r["form"] for r in readings("ت", "subject_suffix")}, {"تَ", "تُ", "تِ"})
        self.assertEqual(readings("تْ", "subject_suffix"), [])

    def test_lookup_is_exact_up_to_marks_and_declared_projection(self):
        for raw in ("انتم", "أنتٌ", "هِوَ", "هُُوَ", "هَُوَ", "هوّ", "ه و", "هو،", "إيّاهِ", "أنتَِ", ""):
            self.assertEqual(readings(raw, "independent"), [])
        self.assertEqual(readings("ٱلَّذِي", "relative"), readings("الذي", "relative"))
        self.assertEqual(readings("إِيَّاكِ", "independent"), readings(normalize("NFD", "إِيَّاكِ"), "independent"))
        self.assertEqual(readings("مِنْ", "relative"), [])
        self.assertEqual(readings("ثُمَّ", "place"), [])

    def test_duals_are_inflected_and_obliques_keep_both_slots(self):
        for family, direct, oblique in (
            ("demonstrative", "هذان", "هذين"),
            ("demonstrative", "هاتان", "هاتين"),
            ("relative", "اللذان", "اللذين"),
            ("relative", "اللتان", "اللتين"),
        ):
            row, = readings(direct, family)
            self.assertEqual((row["grammar"], row["slot"], row["number"]), ("معرب", "رفع", "dual"))
            self.assertEqual({r["slot"] for r in readings(oblique, family)}, {"نصب", "جر"})
        row, = readings("الذين", "relative")
        self.assertEqual((row["number"], row["grammar"]), ("pl", "مبني"))

    def test_adverbs_and_shared_operators(self):
        for raw, family, grammar in (
            ("هناك", "place", "مبني"), ("حيث", "place", "مبني"),
            ("أمسِ", "time", "مبني"), ("الآن", "time", "مبني"),
            ("اليومَ", "time", "معرب"), ("غدًا", "time", "معرب"),
        ):
            row, = readings(raw, family)
            self.assertEqual((row["slot"], row["grammar"]), ("نصب", grammar))
        self.assertEqual(readings("اليومِ", "time"), [])
        for family in ("relative", "conditional", "interrogative"):
            self.assertEqual(readings("مَنْ", family)[0]["family"], family)
        self.assertEqual(readings("أين", "time"), [])

    def test_native_digits_and_occurrence_identity(self):
        g = Graph({})
        for index, (raw, family, expected) in enumerate((
            ("هِ", "genitive_suffix", [102]),
            ("هو", "independent", [101, 104]),
            ("هذه", "demonstrative", [100, 34, 102]),
            ("أنتم", "independent", [112, 99, 9, 95]),
            ("اللذان", "relative", [0, 91, 88, 32, 3, 98]),
            ("إِيَّاهُمَا", "independent", [114, 111, 108, 3, 101, 92, 3]),
        )):
            row, = readings(raw, family)
            data = derive(g, f"r{index}", row)
            self.assertEqual(data["cells"], expected)
            self.assertEqual(tuple(expected), decode_number(int(data["number"])))
        again = derive(g, "r6", row)
        self.assertEqual(data["number"], again["number"])
        self.assertNotEqual(data["node"], again["node"])
        g.close()

    def test_each_join_is_adjacent_and_each_stage_round_trips(self):
        for rows in _inventory().values():
            for row in rows:
                with self.subTest(form=row["form"]):
                    g = Graph({})
                    trace = derive(g, "x", row)
                    spans = {}
                    for stage in trace["stages"]:
                        node = stage["node"]
                        lo, hi = spans[node] = stage["cell_span"]
                        self.assertEqual(tuple(trace["cells"][lo:hi]), decode_number(int(stage["number"])))
                        children = g.nodes[node]["requires"]
                        if hi - lo == 1:
                            self.assertEqual(children, [])
                        else:
                            left, right = (spans[child] for child in children)
                            self.assertEqual((left[0], left[1], right[1]), (lo, right[0], hi))
                        self.assertEqual(stage["unit"], f"{hi - lo}c" if hi - lo <= 4 else "blocks")
                    self.assertEqual(spans[trace["stages"][-1]["node"]], [0, len(trace["cells"])])
                    self.assertEqual(g.status(trace["node"]), LICENSED)
                    g.close()

    def test_missing_support_anywhere_blocks_the_lift(self):
        row, = readings("إياكم", "independent")
        g = Graph({})
        trace = derive(g, "a", row)
        for stage in g.close():
            after = Graph({"withdraw": stage["positive"]})
            derive(after, "a", row)
            other = derive(after, "b", row)
            self.assertEqual(after.status(trace["node"]), DEFER)
            self.assertEqual(after.status(other["node"]), LICENSED)
            after.close()

    def test_malformed_profiles_cannot_be_lifted(self):
        row, = readings("أنا", "independent")
        for changed in ({}, dict(row, person=True), dict(row, person=1.0), dict(row, slot="جر"), dict(row, form="هو")):
            with self.assertRaises(ValueError):
                derive(Graph({}), "x", changed)
        row["person"] = 2
        self.assertEqual(readings("أنا", "independent")[0]["person"], 1)
