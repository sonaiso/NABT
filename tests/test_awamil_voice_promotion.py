"""Fixed numeric promotion, independent authored gold, and source-owner authority."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools.grammar_catalog import awamil_occurrence as owner, source_evidence_view, text_reading
from tools.lexical_training import awamil_voice as voice, awamil_voice_promotion as promotion

CANDIDATE = promotion.DIRECTORY / "voice_weights.json"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
if os.environ.get("NABT_REQUIRE_VOICE_PROMOTION") == "1" and not HAS_NUMPY:
    raise RuntimeError("The voice promotion gate requires numpy")


@unittest.skipUnless(HAS_NUMPY, "optional numpy training dependency")
class FixedPromotion(unittest.TestCase):
    def test_recompute_first_evaluation_and_retained_cases(self):
        actual = promotion.verify(CANDIDATE)
        first = json.loads((promotion.DIRECTORY / "first_evaluation.json").read_bytes())
        self.assertTrue(actual["accepted"], actual["reasons"])
        # BLAS implementations may differ below the predeclared tolerance;
        # all checkpoint-derived observations must still match the first run.
        self.assertLessEqual(actual["training_reproduction_max_abs_error"], promotion.TOLERANCE)
        self.assertEqual({k: v for k, v in actual.items() if k != "training_reproduction_max_abs_error"},
                         {k: v for k, v in first.items() if k != "training_reproduction_max_abs_error"})
        self.assertEqual((actual["parameter_count"], actual["changed_values"]), (18, 15))
        self.assertEqual(actual["sets"]["frozen_authored_transfer"]["candidate"]["joint"], 24)
        self.assertEqual(len(actual["outside_frame"]), 8)
        self.assertTrue(all(r["passed"] for r in actual["outside_frame"]))
        self.assertFalse(actual["deployment_admitted_by_this_report"])
        self.assertFalse(actual["general_fde_neural_admission"])

    def test_parent_and_degraded_parameters_cannot_self_authorize(self):
        good = json.loads(CANDIDATE.read_bytes())
        parent = promotion.inputs()[1]
        for label in ("parent", "zero"):
            bad = deepcopy(good)
            for key in ("voice", "scope", "patient"):
                bad[key] = deepcopy(parent[key]) if label == "parent" else (
                    [[0.0] * 4 for _ in range(2)] if key == "patient" else [0.0] * len(parent[key]))
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "candidate.json"
                path.write_text(promotion.wire(bad))
                result = promotion.verify(path)
                self.assertFalse(result["accepted"])
                self.assertIn("TRAINING_UPDATE_NOT_REPRODUCED", result["reasons"])
                bad["accepted"] = True
                path.write_text(promotion.wire(bad))
                with self.assertRaisesRegex(ValueError, "metadata"):
                    promotion.verify(path)


class ProposalAuthority(unittest.TestCase):
    text = "كَسَرَ الطَّالِبُ الْقَلَمَ"

    def read(self):
        source = {"id": "input", "sha256": sha256(self.text.encode()).hexdigest()}
        return text_reading.awamil_reading(self.text, source, [], [])

    def test_invalid_numeric_shapes_are_rejected(self):
        weights = json.loads(CANDIDATE.read_bytes())
        for value in (True, float("nan"), float("inf"), "0.0"):
            bad = deepcopy(weights)
            bad["voice"][0] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                promotion.parameters(bad)
        weights["patient"][0].pop()
        with self.assertRaises(ValueError):
            promotion.parameters(weights)

    def test_candidate_proposal_cannot_change_symbolic_owner(self):
        parent = promotion.inputs()[1]
        with patch.object(voice, "propose", side_effect=lambda t: voice.infer(t, parent)):
            before_cards, before = self.read()
        cards, after = self.read()
        self.assertEqual(voice.ROOT / voice.PATH, CANDIDATE)
        self.assertEqual(after["event_proposal"]["model_sha256"], sha256(CANDIDATE.read_bytes()).hexdigest())
        self.assertEqual(before_cards, cards)
        self.assertEqual(before["readings"], after["readings"])
        self.assertTrue(after["readings"])
        self.assertEqual(after["event_proposal"]["authority"], "NONE")
        self.assertFalse(after["world_truth_established"])
        forged = {**after["event_proposal"], "voice": "passive", "polarity": "deny",
                  "patient_surface": "الطَّالِبُ", "authority": "NONE"}
        with patch.object(voice, "propose", return_value=forged):
            _, wrong = self.read()
        self.assertEqual(wrong["readings"], after["readings"])

    def test_real_source_bytes_withdrawal_and_restoration(self):
        bank, _ = owner.curriculum()
        lexicon = owner.passive_relation._inventory()
        paths = {r["path"] for inv in (bank, lexicon) for r in inv["witnesses"].values()}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for relative in paths:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(owner.ROOT / relative, target)
            with patch.object(source_evidence_view, "ROOT", root):
                before_cards, before = self.read()
                self.assertTrue(before["readings"])
                target = root / bank["witnesses"]["governed"]["path"]
                withdrawn = target.with_suffix(target.suffix + ".withdrawn")
                target.rename(withdrawn)
                try:
                    cards, missing = self.read()
                    self.assertEqual(missing["status"], "SOURCE_EVIDENCE_UNAVAILABLE")
                    self.assertEqual(missing["readings"], [])
                    self.assertEqual(missing["event_proposal"]["status"], "PROPOSED")
                    self.assertEqual(missing["event_proposal"]["authority"], "NONE")
                    self.assertEqual(cards[0]["scope"], "technical")
                finally:
                    withdrawn.rename(target)
                self.assertEqual(self.read(), (before_cards, before))

    def test_checkpoint_withdrawal_tamper_and_restoration(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / voice.PATH
            target.parent.mkdir(parents=True)
            shutil.copyfile(voice.ROOT / voice.PATH, target)
            with patch.object(voice, "ROOT", root):
                before_cards, before = self.read()
                raw = target.read_bytes()
                target.unlink()
                cards, absent = self.read()
                self.assertEqual(absent["event_proposal"]["status"], "MODEL_UNAVAILABLE")
                self.assertEqual(absent["readings"], before["readings"])
                self.assertEqual(cards, before_cards)
                target.write_bytes(raw + b" ")
                self.assertEqual(self.read()[1]["event_proposal"]["status"], "MODEL_UNAVAILABLE")
                target.write_bytes(raw)
                self.assertEqual(self.read(), (before_cards, before))
