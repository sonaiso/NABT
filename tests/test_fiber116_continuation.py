"""Check installed readout identity and calibration, independent of offline NumPy."""
import base64
from hashlib import sha256
from itertools import chain
import json
from pathlib import Path
import struct
import unittest

from tools.grammar_catalog import fiber116

HERE = Path(__file__).resolve().parents[1] / 'integrations' / 'fiber116'


class RefitContinuation(unittest.TestCase):
    def setUp(self):
        self.model = fiber116._ledger()['model']
        self.metrics = json.loads((HERE / 'refit_metrics.json').read_bytes())

    def test_installed_parameters_and_parent(self):
        r = json.loads((HERE / 'rows.json').read_bytes())
        raw = base64.b64decode(r['data'], validate=True)
        self.assertEqual((r['tensor'], r['format'], r['shape'], r['first_row']),
                         ('lm_head.weight', 'BF16_LE', [8, 4096], 3))
        self.assertEqual(len(raw), 65536)
        self.assertTrue(all((word & 0x7f80) != 0x7f80
                            for (word,) in struct.iter_unpack('<H', raw)))
        digest = sha256(raw).hexdigest()
        self.assertEqual(r['sha256'], digest)
        self.assertEqual(self.model['weights_sha256'], digest)
        self.assertEqual(self.metrics['after_sha256'], digest)
        self.assertEqual(self.metrics['ledger_sha256'], fiber116.PIN)
        self.assertEqual(self.metrics['before_sha256'],
                         '30fbde09b93f0cda8f4da0515d5a8e939a6dcd97e8a74285882dedbc73426d78')
        self.assertNotEqual(digest, self.metrics['before_sha256'])

    def test_independent_margin_oracle(self):
        values = list(chain.from_iterable(self.model['cells']))
        for op in ('and', 'eq', 'not'):
            values.extend(self.model['gates'][op])
        expected = ''.join(format(i, '07b') for i in range(116)) + '0001100110'
        self.assertEqual(''.join(str(int(x > 0)) for x in values), expected)
        self.assertEqual(self.metrics['correct_margins'][1], len(expected))
        # Squared errors computed on integers until the final division.
        mse = sum((abs(x) - 1000000) ** 2 for x in values) / (len(values) * 10**12)
        self.assertEqual(self.metrics['mean_squared_error_to_unit_margin'][1], round(mse, 12))
        self.assertLess(mse, self.metrics['mean_squared_error_to_unit_margin'][0])
        for key, rows in [('minimum_micro', values), ('minimum_gate_micro', values[-10:])]:
            old = self.metrics[key][0]
            new = min(map(abs, rows))
            self.assertGreater(new, old)
            self.assertEqual(self.metrics[key], [old, new])
