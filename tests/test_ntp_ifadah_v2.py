"""Regression for the installed readout, including missing and restored evidence."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.lexical_training import ntp_ifadah as model, train_ntp_ifadah_v2 as training

QUESTION = 'هَلْ لَيْسَ الْكَاتِبُ حَاضِرًا؟'
NEGATIVE = 'لَيْسَ الْكَاتِبُ حَاضِرًا'


class CompositionReadout(unittest.TestCase):
    def test_exact_pair_and_order(self):
        observed = model.observe(QUESTION, 'pair')
        self.assertFalse(observed['neural_selection_permitted'])
        self.assertEqual(observed['authority'], 'NONE')
        item, = observed['observations']
        self.assertEqual(item['proposed_name'], 'ask_negation')
        self.assertEqual(item['model_sha256'], model.COMPOSITION_SHA256)
        self.assertEqual(item['encoder_sha256'], model.MODEL_SHA256)
        scores = item['scores']
        self.assertEqual([s['name'] for s in scores], list(model.CANDIDATES))
        self.assertAlmostEqual(sum(s['score'] for s in scores), 1.)
        words = [[100, 91], [88, 111, 44]]
        encoder = model.load()
        self.assertEqual(model.composition_scores(encoder, words), scores)
        self.assertNotEqual(model.composition_scores(encoder, words[::-1]), scores)
        self.assertEqual(model.observe(NEGATIVE, 'single')['observations'][0]['scores'],
                         model.scores(encoder, words[1:]))

    def test_missing_corrupt_and_restored_weights(self):
        before = model.observe(QUESTION, 'original')
        raw = model.COMPOSITION.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'readout.json'
            with patch.object(model, 'COMPOSITION', path):
                for replacement in (None, raw + b' '):
                    if replacement:
                        path.write_bytes(replacement)
                    bad = model.observe(QUESTION, 'original')
                    self.assertEqual(bad['status'], 'MODEL_UNAVAILABLE')
                    self.assertNotIn('proposed_name', bad['observations'][0])
                    self.assertEqual(bad['observations'][0]['operator_occurrences'],
                                     before['observations'][0]['operator_occurrences'])
                    self.assertEqual(model.observe(NEGATIVE, 'single')['status'], 'PROPOSED')
                path.write_bytes(raw)
                self.assertEqual(model.observe(QUESTION, 'original'), before)

    def test_standalone_inference_and_withdrawal(self):
        code = """
from tools.lexical_training import ntp_ifadah as model
r = model.observe('هَلْ لَيْسَ الْكَاتِبُ حَاضِرًا؟', 'portable')
assert r['observations'][0]['proposed_name'] == 'ask_negation'
assert model.observe('الْكَاتِبُ حَاضِرٌ', 'portable')['status'] == 'DEFER_NO_OPERATOR'
"""
        run = subprocess.run([sys.executable, '-B', '-S', '-c', code], cwd=model.net.ROOT,
                             env=dict(os.environ, PYTHONPATH='src:.'), timeout=30,
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'NumPy is training only')
    def test_replay_and_known_structural_regression(self):
        audit = training.check()
        held = audit['splits']['structure_test']
        self.assertEqual((held['before'], held['after'], held['eligible']), (0, 36, 36))
        self.assertEqual(audit['novelty']['structure_test']['distinct_operator_inputs'], 1)
        self.assertEqual(sum(s['deferred'] for s in audit['splits'].values()), 180)
        for split in ('train', 'dev', 'lexical_test'):
            part = audit['splits'][split]
            self.assertEqual(part['after'], part['before'])
