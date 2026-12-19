"""Independent enumeration of surface fibers, never lexical attestation."""
from collections import Counter
from itertools import product
import json
import unittest
from unittest.mock import patch

from nabt.alphabet import parse_word
from nabt.codec import decode_number
from nabt.errors import NabtError
from nabt.machine import Machine
from tests import oracle
from tools.grammar_catalog.graded_census import census


class GradedCensusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counts = census()

    def test_surface_domains_and_disjoint_weak_doubled_intersection(self):
        c = self.counts
        self.assertEqual(c["cells"], {"carriers": 29, "marks": 4, "raw": 116,
                                     "moving": 87, "still": 29, "initial": 84})
        self.assertFalse(c["complete_arabic"])
        self.assertEqual(c["authority"], "NONE")
        self.assertEqual(json.loads(json.dumps(c)), c)
        names = {(True, True): "weak_doubled", (True, False): "weak_only",
                 (False, True): "doubled_only", (False, False): "neither"}
        parts = {k: Counter() for k in names.values()}
        for left, right in product(oracle.CANONICAL, repeat=2):
            row = parts[names[bool({left, right} & oracle.WEAK), left == right]]
            row["carrier_pairs"] += 1
            for first, last in product(range(4), repeat=2):
                row["raw"] += 1
                cells = (oracle.cell(left, first), oracle.cell(right, last))
                for mode in ("wasl", "waqf"):
                    row[mode] += int(oracle.run(cells, mode)[0])
        self.assertEqual(c["carrier_pairs"]["disjoint"], parts)
        self.assertEqual(parts["weak_doubled"]["carrier_pairs"], 3)
        self.assertEqual(sum(row["raw"] for row in parts.values()), 29**2 * 4**2)

    def test_complete_single_syllable_domains_and_rank_recovery(self):
        by_mode = {"wasl": Counter(), "waqf": Counter()}
        silent = [oracle.cell(l, 3) for l in oracle.CANONICAL]
        for first in range(116):
            if not oracle.run((first,))[0]:
                continue
            for mode in by_mode:
                by_mode[mode]["CV"] += 1
            for second in silent:
                pair = (first, second)
                ok, _, weight = oracle.run(pair)
                if not ok:
                    continue
                shape = "CVV" if weight == 1 else "CVC"
                for mode in by_mode:
                    by_mode[mode][shape] += int(oracle.run(pair, mode)[0])
                # A two-consonant coda follows a short or a long vowel.
                for last in silent:
                    triple = pair + (last,)
                    for mode in by_mode:
                        by_mode[mode][shape + "C"] += int(oracle.run(triple, mode)[0])
                    if shape == "CVV":
                        for fourth in silent:
                            for mode in by_mode:
                                by_mode[mode]["CVVCC"] += int(oracle.run(triple + (fourth,), mode)[0])
        rows = self.counts["families"]
        self.assertEqual(set(rows), set(by_mode["waqf"]))
        for name, row in rows.items():
            for mode in by_mode:
                self.assertEqual(row[mode], by_mode[mode][name], (name, mode))
            self.assertEqual(row["candidates"], row["dead"] + row["rerouted_to_CVV"] + row["waqf"])
            sample = row["example"]
            cells = tuple(sample["cells"])
            self.assertEqual(decode_number(int(sample["number"])), cells)
            self.assertEqual(Machine().unrank(sample["weight"], int(sample["rank_waqf"])), cells)
            self.assertEqual(oracle.run(cells)[2], name.count("C"))
        self.assertEqual([rows[s]["wasl"] for s in ("CVCC", "CVVCC")], [0, 0])

    def test_madd_and_coda_cannot_duplicate_the_same_cell(self):
        ext = self.counts["still_extension"]
        self.assertEqual(ext, {"raw": 116 * 29, "invalid_onset": 32 * 29,
                               "dead_after_onset": 56, "CVV": 84, "CVC": 2296})
        self.assertEqual(oracle.run(parse_word("كُوْ"))[2], 1)
        self.assertEqual(oracle.run(parse_word("كَوْ"))[2], 2)
        self.assertFalse(oracle.run(parse_word("كُاْ"))[0])
        for quota in self.counts["quota_2c2v"].values():
            self.assertEqual(len(quota), 6)
            self.assertEqual({key: n for key, n in quota.items() if n},
                             {"CVCV": 84**2, "CVVC": 84 * 28})

    def test_exhaustive_raw_triples_via_letter_oracle(self):
        # Deliberately expand every sequence instead of grouping paths by exit.
        atoms = range(116)
        target = [[oracle.transition(q, a)[0] for a in atoms] for q in range(97)]
        wasl = [oracle.final(q, "wasl") for q in range(97)]
        waqf = [oracle.final(q, "waqf") for q in range(97)]
        n = opened = paused = moving = moving_opened = moving_paused = 0
        for a, b, c in product(atoms, repeat=3):
            q = target[target[target[0][a]][b]][c]
            n += 1
            opened += wasl[q]
            paused += waqf[q]
            if a % 4 != 3 and b % 4 != 3 and c % 4 != 3:
                moving += 1
                moving_opened += wasl[q]
                moving_paused += waqf[q]
        self.assertEqual(self.counts["bands"]["3c"],
                         {"raw": n, "moving_only": moving, "wasl": opened, "waqf": paused,
                          "moving_wasl": moving_opened, "moving_waqf": moving_paused})
        self.assertEqual((n, moving, moving_opened), (116**3, 87**3, 84**3))

    def test_no_mutable_cache_or_law_drift(self):
        data = census()
        data["families"]["CV"]["waqf"] = 0
        self.assertEqual(census(), self.counts)
        real = Machine.transition
        with patch.object(Machine, "transition", lambda m, q, a:
                          (4, 0) if (q, a) == (1, 7) else real(m, q, a)):
            with self.assertRaises(NabtError) as error:
                census()
        self.assertEqual(error.exception.status, "DEFER")
