"""The observer is tested independently of admission, including its errors."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nabt.alphabet import MAX_CELLS, parse_word
from nabt.errors import NabtError
from nabt.machine import Machine
from tests import oracle
from tools.lexical_training import graded_observer as observer
from tools.lexical_training import train_graded_observer as training


class GradedObserverTests(unittest.TestCase):
    def test_fixed_protocol_reproduces_files_and_frozen_predictions(self):
        model, report = training.train()
        self.assertEqual(model, observer.MODEL.read_bytes())
        self.assertEqual(report, training.REPORT.read_bytes())
        self.assertEqual(training.ntl.digest_bytes(model), observer.MODEL_SHA256)
        data = json.loads(report)
        history = data["ntl_v2_preservation"]
        self.assertEqual(history["before"], history["after"])
        self.assertEqual((history["before"]["count"], history["before"]["correct"]), (23, 23))
        self.assertTrue(all(v for head in data["nonzero_from_zero_initialization"].values()
                            for v in head.values()))

    def test_frozen_transfer_sources_keep_the_full_denominator(self):
        from integrations.graded_count import transfer
        raw = transfer.replay()
        self.assertEqual(raw, transfer.REPORT.read_bytes())
        report = json.loads(raw)
        for sample in (report["q2_282"], report["authored_test"]):
            self.assertEqual(sample["train_overlap"], [])
            self.assertEqual(sample["synthetic_holdout_overlap"], [])
            self.assertEqual(sample["total"], sample["strict_unreadable"] + sample["scored"]["n"])
        source = report["q2_282"]
        self.assertEqual((source["total"], source["strict_unreadable"]), (129, 107))
        self.assertEqual(source["scored"]["joint_correct"], 14)
        self.assertEqual(source["scored"]["always_accept_both_correct"], 22)

    def test_disjoint_design_and_independent_oracle(self):
        train, holdout = training.partition()
        self.assertFalse(set(train).intersection(holdout))
        self.assertEqual({len(w) for w in train}, {3, 4, 5})
        self.assertEqual({len(w) for w in holdout}, {6, 7, 8})
        groups = [{oracle.CANONICAL[c // 4] for w in words for c in w} for words in (train, holdout)]
        self.assertEqual(groups[0] & groups[1], set("اوي"))
        report = json.loads(training.REPORT.read_bytes())["holdout"]
        self.assertEqual(report["count"], len(holdout))
        actual = []
        for word in holdout:
            expected = tuple(oracle.run(word, mode)[0] for mode in observer.MODES)
            result = observer.predict(word)
            self.assertEqual((result["authority"], result["status"]), ("NONE", "PROPOSED"))
            actual.append((expected, tuple(result["predictions"][m] for m in observer.MODES)))
        metrics = report["metrics"]["ordered"]
        self.assertEqual(sum(a == b for a, b in actual), metrics["both_correct"])
        for j, mode in enumerate(observer.MODES):
            self.assertEqual(sum(not a[j] and b[j] for a, b in actual), metrics[mode]["false_positive"])
            self.assertEqual(sum(a[j] and not b[j] for a, b in actual), metrics[mode]["false_negative"])

    def test_opposite_errors_cannot_grant_or_cancel_a_license(self):
        over = (16, 99, 21, 91, 71, 17, 107)
        under = (16, 99, 21, 37, 90, 68)
        with patch.object(Machine, "analyse", side_effect=AssertionError("label at inference")):
            self.assertTrue(observer.predict(over)["predictions"]["waqf"])
            self.assertFalse(observer.predict(under)["predictions"]["wasl"])
        self.assertFalse(Machine("waqf").analyse(over).licensed)
        self.assertTrue(Machine("wasl").analyse(under).licensed)
        self.assertEqual(observer.predict(parse_word("كَتْبْ"))["predictions"],
                         {"wasl": False, "waqf": True})

    def test_order_is_not_reduced_to_marks_or_last_cell(self):
        x, y = parse_word("كَتْبْ"), parse_word("تْكَبْ")
        self.assertEqual(observer.features(x)[0], observer.features(y)[0])
        self.assertNotEqual(observer.features(x)[1], observer.features(y)[1])

    def test_missing_or_modified_checkpoint_cannot_score(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "head.json"
            raw = observer.MODEL.read_bytes()
            with patch.object(observer, "MODEL", path):
                for contents in (None, raw + b" ", b"{}"):
                    if contents is not None:
                        path.write_bytes(contents)
                    out = observer.predict((4, 5, 6))
                    self.assertEqual(out["status"], "MODEL_UNAVAILABLE")
                    self.assertIsNone(out["predictions"])
                    self.assertEqual(out["authority"], "NONE")

    def test_empty_short_and_out_of_contract(self):
        self.assertEqual(observer.predict(())["status"], "OUTSIDE_TRAINING_SCOPE")
        self.assertFalse(observer.predict((5,))["length_in_experiment"])
        for values in [(True,), (116,), (-1,), (1,) * (MAX_CELLS + 1)]:
            with self.assertRaises(NabtError):
                observer.predict(values)
