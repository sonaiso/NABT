"""Compare the partitioned audit with a single unpartitioned spelling table."""
from collections import Counter, defaultdict
from itertools import product
import json
import unittest
from unittest.mock import patch

from nabt import derivation
from nabt.errors import NabtError
from tools.grammar_catalog import graded_generation as generation


class GradedGenerationTests(unittest.TestCase):
    def test_every_installed_template_on_a_reduced_alphabet(self):
        catalog = derivation.pattern_catalog()
        # Include both fixed radicals involved in VII/VIII collisions, and
        # letters excluded from the sound domain. Keep the full audit offline.
        letters = "بتنوءي"
        stems = defaultdict(list)
        counts = Counter()
        with_endings = 0
        for pattern in catalog["patterns"]:
            for root in product(letters, repeat=pattern["arity"]):
                if pattern["root_domain"] == "sound_triliteral_distinct":
                    if root[1] == root[2] or set(root) & set("وءي"):
                        continue
                stem = "".join(t if isinstance(t, str) else root[t] for t in pattern["tokens"])
                stems[stem].append({"pattern": pattern["id"], "root": "".join(root)})
                counts[pattern["id"]] += 1
                with_endings += len({""} | set(pattern["endings"]))
        with patch.object(derivation, "pattern_catalog", return_value={**catalog, "radicals": letters}):
            report = generation.audit()
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        self.assertEqual(report["table_sha256"], catalog["table_sha256"])
        self.assertEqual(report["authority"], "NONE")
        self.assertFalse(report["root_licensed"] or report["complete_arabic"])
        self.assertEqual(report["patterns"], len(catalog["patterns"]))
        self.assertEqual(report["pairs"], sum(counts.values()))
        self.assertEqual(report["recovered"], report["pairs"])
        self.assertEqual(report["calculated_triples_including_empty_ending"], with_endings)
        self.assertEqual(report["distinct_stems"], len(stems))
        self.assertEqual(report["excess_readings"], report["pairs"] - len(stems))
        self.assertEqual(report["max_multiplicity"], max(map(len, stems.values())))
        self.assertEqual(report["multiplicity_histogram"], Counter(str(len(v)) for v in stems.values()))
        shared = [v for v in stems.values() if len(v) > 1]
        self.assertEqual(report["ambiguous_stems"], len(shared))
        by_pattern = Counter(c["pattern"] for choices in shared for c in choices)
        self.assertEqual(report["by_pattern"], {
            name: {"pairs": n, "ambiguous_stems": by_pattern[name]} for name, n in counts.items()})
        classes = Counter((tuple(c["pattern"] for c in choices), len({c["root"] for c in choices}) > 1)
                          for choices in shared)
        self.assertEqual(classes, {(tuple(c["patterns"]), c["different_roots"]): c["stems"]
                                   for c in report["collision_classes"]})
        self.assertEqual(report["cross_root_stems"], sum(n for (_, diff), n in classes.items() if diff))
        self.assertGreater(report["cross_root_stems"], 0)
        self.assertEqual(len(report["examples"]), min(len(classes), 16))
        for example in report["examples"]:
            self.assertEqual(example["readings"], stems[example["stem"]])
            self.assertGreater(len(example["readings"]), 1)

    def test_inverse_failure_stops_the_audit(self):
        with patch.object(derivation, "_recover", return_value=None):
            with self.assertRaises(NabtError) as caught:
                generation.audit()
        error = caught.exception
        self.assertEqual((error.code, error.status), ("DERIVATION_ROUND_TRIP_FAILED", "DEFER"))
        replay = derivation.generate_derivation(error.details["root"], error.details["pattern"])
        self.assertEqual(replay["stem"], error.details["stem"])
