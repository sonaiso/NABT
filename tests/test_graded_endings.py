"""Check the streaming audit against uncompressed exact spelling records."""
from collections import Counter, defaultdict
from itertools import product
import json
import unittest
from unittest.mock import patch

from nabt import alphabet, derivation
from nabt.errors import NabtError
from tests import oracle
from tools.grammar_catalog import graded_endings as endings


class GradedEndingsTests(unittest.TestCase):
    def test_all_templates_and_endings_on_a_small_alphabet(self):
        catalog = derivation.pattern_catalog()
        # VII/VIII intersections, forbidden adjacency, weak and doubled roots.
        letters = "بتنموي"
        table = defaultdict(list)
        by_pattern, pairs = Counter(), Counter()
        for p in catalog["patterns"]:
            for root in product(letters, repeat=p["arity"]):
                if p["root_domain"] == "sound_triliteral_distinct":
                    if set(root) & set("وءي") or root[1] == root[2]:
                        continue
                pairs[p["id"]] += 1
                stem = "".join(t if isinstance(t, str) else root[t] for t in p["tokens"])
                for e in [""] + p["endings"]:
                    table[stem + e].append((p["id"], "".join(root), e))
                    by_pattern[p["id"]] += 1
        with patch.object(derivation, "pattern_catalog", return_value={**catalog, "radicals": letters}):
            report = endings.audit()
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertEqual(report["authority"], "NONE")
        self.assertFalse(report["complete_arabic"] or report["root_licensed"])
        self.assertEqual(report["patterns"], len(catalog["patterns"]))
        self.assertEqual(report["pairs"], sum(pairs.values()))
        self.assertEqual(report["by_pattern"], {
            name: {"pairs": pairs[name], "tuples": count} for name, count in by_pattern.items()})
        for field in ("expected_tuples", "tuples", "recovered"):
            self.assertEqual(report[field], sum(by_pattern.values()))
        self.assertEqual(report["distinct_surfaces"], len(table))
        self.assertEqual(report["excess_readings"], sum(by_pattern.values()) - len(table))
        self.assertEqual(report["multiplicity_histogram"], Counter(str(len(v)) for v in table.values()))
        self.assertEqual(report["ambiguous_surfaces"], sum(len(v) > 1 for v in table.values()))
        self.assertEqual(report["cross_root_surfaces"],
                         sum(len({r for _, r, _ in v}) > 1 for v in table.values()))
        marked, deferred, modes = defaultdict(Counter), Counter(), Counter()
        count = strict_pairs = 0
        for surface, choices in table.items():
            e = choices[0][2]
            marked[e]["tuples"] += len(choices)
            marked[e]["distinct_surfaces"] += 1
            marked[e]["ambiguous_surfaces"] += int(len(choices) > 1)
            try:
                cells = alphabet.parse_word(surface)
            except NabtError as exc:
                self.assertEqual(exc.status, "DEFER")
                deferred[exc.code] += 1
                continue
            count += 1
            strict_pairs += len(choices)
            waqf, q, _ = oracle.run(cells)
            wasl = oracle.final(q, "wasl")
            modes["waqf"] += waqf
            modes["ibtida"] += waqf and oracle.transition(0, cells[0])[0] != oracle.DEAD
            modes["wasl"] += wasl
            modes["fasl"] += wasl and (1 <= q <= 4 or 6 <= q <= 34 or 67 <= q <= 95)
        self.assertEqual(report["by_ending"], marked)
        strict = report["strict_a116"]
        self.assertEqual(strict["tuples"], strict_pairs)
        self.assertEqual(strict["distinct_surfaces"], count)
        self.assertEqual(strict["deferred_distinct"], deferred)
        self.assertEqual(strict["by_mode"], {
            mode: {"admitted_distinct": n, "blocked_distinct": count - n} for mode, n in modes.items()})
        self.assertLess(modes["wasl"], modes["waqf"])
        self.assertTrue(any(e["ending"] for e in report["examples"]))
        for example in report["examples"]:
            actual = [(v["pattern"], v["root"], example["ending"]) for v in example["readings"]]
            self.assertEqual(actual, table[example["surface"]])
            run = derivation.read_derivation(example["surface"])["occurrences"][0]
            self.assertEqual(run["status"], "DEFER")
            self.assertCountEqual(actual, [(c["pattern_id"], c["root"], c["boundary"])
                                           for c in run["candidates"]])
            for name, root, e in actual:
                generated = derivation.generate_derivation(root, name, ending=e)
                self.assertEqual(generated["surface"], example["surface"])

    def test_fail_closed_on_domain_loss_and_overlapping_boundary(self):
        with patch.object(derivation, "_root_ok", return_value=False):
            with self.assertRaises(NabtError) as caught:
                endings.audit()
        self.assertEqual(caught.exception.status, "DEFER")
        catalog = derivation.pattern_catalog()
        catalog["patterns"][0]["tokens"].append("َ")
        with patch.object(derivation, "pattern_catalog", return_value=catalog):
            with self.assertRaisesRegex(NabtError, "Stem can end in a boundary mark"):
                endings.audit()
