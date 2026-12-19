"""Independent checks for the quotient, exact transition split and owner boundary."""
from collections import Counter
import json
import unittest
from unittest.mock import patch

from nabt.alphabet import parse_word, render_word
from nabt.codec import pack_cells
from nabt.errors import NabtError
from nabt.machine import MAX_WEIGHT, Machine
from tests import oracle
from tools.grammar_catalog import graded_count as gc


class GradedCountTests(unittest.TestCase):
    def test_full_bounded_grade_domain(self):
        classes, rows, flags = gc.projection()
        self.assertEqual(set(classes), set(range(13)))
        self.assertEqual(sum(map(len, rows)), 45)
        for mode in ("wasl", "waqf"):
            machine = Machine(mode)
            for q in range(97):
                self.assertEqual(flags[classes[q]][int(mode == "wasl")], oracle.final(q, mode))
                grouped = {}
                for a in range(116):
                    dest, cost = oracle.transition(q, a)
                    key = (cost, classes[dest])
                    grouped[key] = grouped.get(key, 0) + 1
                self.assertEqual(rows[classes[q]], tuple((*k, n) for k, n in sorted(grouped.items())))
                for w in range(MAX_WEIGHT + 1):
                    self.assertEqual(gc.cardinality(machine, w, q), machine.count(w, q), (mode, q, w))
            for q, w in ((0, 3), (1, 0), (35, 0), (36, 0), (6, 2), (96, 1)):
                self.assertEqual(gc.cardinality(machine, w, q), oracle.forward_count(w, mode, q))

    def test_dense_export_against_independent_uncompressed_oracle(self):
        from integrations.graded_count import verify
        # All 97 states stay distinct. Compute each bounded-length frontier
        # from letter identities, including the zero-cost case.
        states = range(97)
        edges = [Counter(oracle.transition(q, a) for a in range(116)) for q in states]
        classes, rows, _ = gc.projection()
        records = [classes, list(map(oracle.potential, states)), *rows]
        for mode in ("waqf", "wasl"):
            flags = [int(oracle.final(q, mode)) for q in states]
            records.append([flags[q] for q in gc.REPRESENTATIVES])
            records.extend([[0 if not accepted else 1 if w <= 16 else 2 for w in range(65)]
                            for accepted in flags])
            layer = [flags] + [[0] * 97 for _ in range(16)]
            for f in range(51):
                for w, row in enumerate(layer):
                    by_class = [row[q] for q in gc.REPRESENTATIVES]
                    self.assertEqual([by_class[c] for c in classes], row, (mode, w, f))
                    records.append(by_class)
                if f < 50:
                    layer = [[int(w == 0 and flags[q]) +
                              sum(n * layer[w-cost][t] for (t, cost), n in edges[q].items() if cost <= w)
                              for q in states] for w in range(17)]
        raw = [json.dumps(row) for row in records]
        self.assertEqual(verify.compare(raw)["dp_cells"], 22542)
        for altered in (raw[:-1], raw + ["[]"], raw[:18] + ["[0]"] + raw[19:],
                        raw[:-1] + ["[true]"]):
            with self.assertRaises(ValueError):
                verify.compare(altered)

    def test_class_cannot_replace_labelled_state_or_potential(self):
        classes, _, _ = gc.projection()
        m = Machine()
        self.assertEqual(classes[6], classes[7])
        self.assertEqual(m.transition(6, 100), (96, 1))
        self.assertEqual(m.transition(7, 100), (1, 1))
        self.assertEqual(classes[35], classes[36])
        self.assertNotEqual(m.pot(35), m.pot(36))
        old = m.transition
        with patch.object(m, "transition", side_effect=lambda q, a:
                          (0, 0) if (q, a) == (7, 100) else old(q, a)):
            with self.assertRaises(NabtError):
                gc._derive(m, Machine("wasl"))

    def test_split_replays_exact_payload_and_zero_cost_suffix(self):
        for mode in ("waqf", "wasl"):
            for text in ("كَتَبَ", "كُتِبَ", "كَاْ", "كَتْبْ"):
                cells = parse_word(text)
                for k in range(len(cells) + 1):
                    r = gc.execute({"text": text, "mode": mode, "split": k})
                    ok, _, w = oracle.run(cells, mode)
                    _, q, first = oracle.run(cells[:k], mode)
                    self.assertEqual((r["prefix_state"], r["prefix_weight"]), (q, first))
                    self.assertEqual(r["packed_hex"], pack_cells(cells).hex())
                    self.assertEqual(r["text_utf8_spans"], [[0, 4*k], [4*k, 4*len(cells)]])
                    self.assertFalse(r["grammar_certified"])
                    if ok:
                        self.assertEqual(int(r["suffix_count"]), Machine(mode).count(w-first, q))
                        self.assertEqual(Machine(mode).unrank(w, int(r["rank"])), cells)
                    else:
                        self.assertEqual(r["status"], "UNLICENSED_SHAPE")
                        self.assertIsNone(r["count"])
        madd = gc.execute({"text": "كَاْ", "mode": "waqf", "split": 1})
        self.assertEqual((madd["suffix_weight"], madd["suffix_count"]), (0, "2"))

    def test_bad_input_limit_and_incomplete_source_are_distinct(self):
        base = {"mode": "waqf", "split": 1, "text": "كَ"}
        for bad in (dict(base, split=-1), dict(base, split=True), dict(base, supplied=True),
                    dict(base, split=2), dict(base, text=""), dict(base, mode="x")):
            with self.assertRaises(ValueError):
                gc.execute(bad)
        with self.assertRaises(NabtError) as err:
            gc.execute(dict(base, text="كتب"))
        self.assertEqual(err.exception.status, "DEFER")
        for value in (True, -1, 1.5, 17):
            with self.assertRaises(NabtError):
                gc.cardinality(Machine(), value)
        r = gc.execute(dict(base, text="كَ" * 17))
        self.assertEqual((r["status"], r["reason"], r["count"]), ("DEFER", "RESOURCE_LIMIT", None))
        self.assertEqual(gc.execute(dict(base, text="كَ"*16))["status"], "COUNTED")

    def test_positive_prediction_does_not_license_rejected_extension(self):
        prefix = (84, 11, 11)
        self.assertTrue(Machine().analyse(prefix).licensed)
        with patch.object(gc.graded_observer, "predict", return_value={"predictions": {"waqf": True}}):
            for cells in (prefix + (84,), (16, 99, 21, 91, 71, 17, 107)):
                result = gc.execute({"mode": "waqf", "text": render_word(cells), "split": 3})
                self.assertEqual(result["status"], "UNLICENSED_SHAPE")
                self.assertIsNone(result["count"])
                self.assertFalse(result["neural_selection_permitted"])
                self.assertFalse(result["world_truth_established"])

    def test_replay_failure_defers_even_for_positive_grade(self):
        with patch.object(gc, "cardinality", return_value=1):
            with self.assertRaises(NabtError) as err:
                gc.execute({"mode": "wasl", "text": "كَتَبَ", "split": 1})
        self.assertEqual(err.exception.status, "DEFER")
