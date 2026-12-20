"""The score is never a source identity, a role or a permission."""
from random import Random
import unittest

from nabt import alphabet
from nabt.errors import NabtError
from tools.grammar_catalog import graded_witness as witness, graded_arabic
from integrations.graded_count import fiber_learning as learn


class WitnessTests(unittest.TestCase):
    def test_ambiguous_reading_and_origin_are_not_folded_out(self):
        xs = [witness.Observation(k, 7, 12, (84, 8, 4), i, -3) for i in (0, 1) for k in (1, 2)]
        packed = list(map(witness.pack, xs))
        self.assertEqual(len(set(packed)), 4)
        self.assertEqual(list(map(witness.unpack, packed)), xs)
        self.assertEqual(set(row[3] for row in packed), {1144809})
        for col in range(6):
            bad = list(packed[0])
            bad[col] = True
            with self.assertRaises((ValueError, NabtError)):
                witness.unpack(tuple(bad))

    def test_permitted_equations_are_not_activations(self):
        census = witness.assignment_census()
        self.assertEqual([e["row"] for e in census], list(range(1, 101)))
        self.assertEqual(sum(e["assignments"] for e in census), 1524)
        self.assertEqual(sum(e["empty_constraints"] for e in census), 14)
        for e in census:
            self.assertEqual(sum(e["counts"].values()), e["assignments"])
            self.assertEqual(e["report"], "NEEDS_USE")
            self.assertEqual(e["insha"], "NEEDS_USE")

    def test_preserves_ambiguous_man(self):
        r = graded_arabic.execute({"text": "مَنْ", "mode": "wasl"})
        window = r["governor_observation"]
        self.assertFalse(window["activated"] or window["meaning_selected"] or r["root_licensed"])
        self.assertEqual([c["row_id"] for c in window["candidates"]], [72, 87])
        guide = next(o for o in r["roles"]["alternatives"] if o["witness"]["kind"] == "governor_guide")
        forged = dict(guide, witness=dict(guide["witness"], label="other"))
        with self.assertRaises(ValueError):
            witness.governor_windows({"alternatives": [forged]})

    def test_proposal_masks_retain_all_canonical_cells(self):
        self.assertEqual(learn.C, "".join(alphabet.CARRIERS))
        self.assertEqual(learn.V, "".join(alphabet.HARAKAT))
        for c in learn.C:
            choices = learn.mask(c)
            self.assertEqual(learn.decode(learn.encode(choices)), choices)
            for j, mark in enumerate(learn.V):
                self.assertEqual(learn.mask(c + mark), (alphabet.cell_id(c, j),))
        self.assertEqual(learn.mask("كَُ"), ())
        self.assertNotEqual(learn.vectors("كَتَبَ"), learn.vectors("كُتِبَ"))

    def test_ranking_against_full_search_and_undo(self):
        rng = Random(116)
        for n in range(1, 12):
            f = [(i,) for i in range(n)]
            h, s, d = [[rng.randrange(-5, 6) for _ in range(m)] for m in (n, n, 23)]
            pairs = [(-1, -1)] + [(a, b) for a in range(n) for b in range(n) if a != b]
            def value(pr):
                a, b = pr
                return d[0] if a < 0 else h[a] + s[b] + d[learn.relation(a, b)]
            winner = learn.best(f, h, s, d)
            self.assertEqual(winner, max(pairs, key=value))
            before = (h[:], s[:], d[:])
            learn.bump(f, winner, 1, h, s, d)
            learn.bump(f, winner, -1, h, s, d)
            self.assertEqual(before, (h, s, d))

    def test_no_explicit_subject_is_a_separate_target(self):
        self.assertEqual(learn.gold([("x", -1, "root", "VERB", {})]), {(-1, -1)})
        self.assertEqual(learn.gold([("x", -1, "root", "VERB", {}),
                                     ("y", 0, "nsubj", "NOUN", {}),
                                     ("z", 0, "nsubj:pass", "NOUN", {})]), {(0, 1), (0, 2)})


class SharedAnswerTests(unittest.TestCase):
    def test_disagreement_cannot_be_withdrawn_into_unanimity(self):
        project = witness.project_readings
        inventory = ("a", "b")
        observations = {"a": ("verb", (("table", "context"), ("other",))),
                        "b": ("imperative-noun", (("commentary",),))}
        full = ("table", "context", "commentary", "other")
        self.assertEqual(project(inventory, observations, full)["status"], "DIVERGENT")
        after = project(inventory, observations, ("other",))
        self.assertEqual((after["status"], after["answer"], after["unresolved"]),
                         ("OPEN", None, ["b"]))
        common = {k: ("request", paths) for k, (_, paths) in observations.items()}
        self.assertEqual(project(inventory, common, ("other", "commentary"))["answer"], "request")
        self.assertIsNone(project(inventory + ("c",), common, full)["answer"])
        self.assertIsNone(project(inventory, common, ("table", "commentary"))["answer"])
        self.assertEqual(project((), {}, ())["status"], "EMPTY")

    def test_projection_inputs_and_partial_support(self):
        project = witness.project_readings
        for row in [("v", ((),)), ("v", (("w", "w"),)), ("", (("w",),)),
                    ("v", (("w",), (False,))), (True, (("w",),))]:
            with self.assertRaises(ValueError):
                project(("a",), {"a": row}, ("w",))
        with self.assertRaises(ValueError):
            project(("a", "a"), {}, ())
        with self.assertRaises(ValueError):
            project(("a",), {"b": ("x", ())}, ())
        self.assertEqual(project(("a",), {"a": ("v", ())}, ())["status"], "OPEN")

    def test_projection_exhaustive_two_readings(self):
        from itertools import product
        # Direct oracle over all masks and all pairs of alternative truth tables.
        sources = ("x", "y")
        family = [(), (("x",),), (("y",),), (("x", "y"),), (("x",), ("y",))]
        tables = [{}, {1, 3}, {2, 3}, {3}, {1, 2, 3}]
        for i, j, same, mask in product(range(5), range(5), (True, False), range(4)):
            live = tuple(s for b, s in enumerate(sources) if mask & (1 << b))
            seen = {"p": ("v", family[i]), "q": ("v" if same else "z", family[j])}
            p = witness.project_readings(("p", "q"), seen, live)
            complete = mask in tables[i] and mask in tables[j]
            self.assertEqual(p["answer"], "v" if complete and same else None)
            self.assertEqual(p["authority"], "NONE")
            self.assertEqual(p["status"] == "DIVERGENT", complete and not same)
