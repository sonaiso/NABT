"""Replay the six families with a second transition specification."""
import json
import unittest

from integrations.graded_count.verify import compare_arabic
from nabt.alphabet import parse_word
from nabt.codec import encode_cells
from tests import oracle
from tools.grammar_catalog import graded_segments as sg


class SegmentTests(unittest.TestCase):
    def test_all_pair_endings_and_fibers(self):
        data = [[oracle.PLACE[c] for c in oracle.CANONICAL],
                [37 if q in range(1, 5) or q in range(67, 96)
                 else q + 32 if q in range(6, 35) else 96 for q in range(97)]]
        for q in range(97):
            row = []
            for a in range(116):
                dest, delta = oracle.transition(q, a)
                row.append(0 if dest == 96 else 3 if a % 4 < 3 else 1 if delta else 2)
            data.append(row)
        for mode in ("waqf", "wasl"):
            for a in range(116):
                row = []
                for b in range(116):
                    accepted, _, w = oracle.run((a, b), mode)
                    row.append([0] if not accepted else [1, 1] if b % 4 != 3 else [2] if w == 1 else [3])
                data.append(row)
            data.extend([[i] if i < 5 or mode == "waqf" else [0] for i in range(1, 7)])
        # Independent oracle: the low n+1 bits are all set iff their
        # remainder modulo 2^(n+1) is 2^(n+1)-1.
        for start in range(0, 2 ** 14, 128):
            data.append([[int((mask + 1) % (2 ** (n + 1)) == 0) for n in range(14)]
                         for mask in range(start, start + 128)])
        raw = list(map(json.dumps, data))
        counts = compare_arabic(raw)
        self.assertEqual(counts["edge_tags"], 11252)
        self.assertEqual(counts["stage_assignments"], 16384)
        with self.assertRaises(ValueError):
            compare_arabic(raw[:-1])
        raw[-129] = "[6]"
        with self.assertRaises(ValueError):
            compare_arabic(raw)
        for a, f in enumerate(sg.fibers()):
            self.assertEqual(int(f["bits7"], 2), a)
            self.assertEqual(sorted(q for qs in f["contexts"].values() for q in qs), list(range(97)))
            self.assertEqual(f["place_group"], oracle.PLACE[f["carrier"]])

    def test_contact_cannot_be_collapsed_to_shape(self):
        ok = sg.inspect(parse_word("بَبْتَ"), "wasl")
        bad = sg.inspect(parse_word("بَبْمَ"), "wasl")
        self.assertEqual([r["shape"] for r in ok["syllables"]], ["CVC", "CV"])
        self.assertEqual(bad["syllables"], [])
        self.assertEqual(bad["steps"][-1]["slot"], "BLOCKED")
        self.assertNotEqual(ok["number"], bad["number"])
        for row in ok["steps"]:
            self.assertEqual(sum(row["next_cell_counts"].values()), 116)

    def test_boundary_is_an_action_and_source_is_retained(self):
        for word, expected in (("كَ", 37), ("كَاْتْ", 32 + oracle.run(parse_word("كَاْتْ"))[1]),
                               ("كَتْبْ", 96)):
            cells = parse_word(word)
            out = sg.inspect(cells, "fasl")
            self.assertEqual(out["boundary"]["separator_exit"], expected)
            self.assertEqual(out["admitted"], expected != 96)
            self.assertEqual(out["number"], str(encode_cells(cells)))
            self.assertEqual(sg.inspect(cells, "ibtida")["boundary"]["entry"], 0)
        self.assertTrue(sg.inspect(parse_word("كَتْبْ"), "waqf")["admitted"])
        self.assertFalse(sg.inspect(parse_word("كَتْبْ"), "wasl")["admitted"])
        for x in (True, -1, 97):
            with self.assertRaises(ValueError):
                sg.separator(x)

    def test_repeated_cell_changes_function_with_context(self):
        cells = parse_word("بُوْ")
        first = sg.inspect(cells, "wasl")
        second = sg.inspect(parse_word("بَوْ"), "wasl")
        self.assertEqual(first["steps"][1]["cell"], second["steps"][1]["cell"])
        self.assertEqual((first["steps"][1]["slot"], second["steps"][1]["slot"]), ("V", "C"))
        self.assertEqual(first["analysis"]["consonant_weight"], 1)
        self.assertEqual(second["analysis"]["consonant_weight"], 2)
