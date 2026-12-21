"""The internal PADT observer has no authority in the NTP receipt."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.grammar_catalog import fiber116_raw as raw


class RawObserverTests(unittest.TestCase):
    def test_utf8_boundaries_and_diacritics(self):
        # Manually counted UTF-8 widths. The combining marks remain with their base.
        result = raw.analyze(' «قَرَأَ» 🚲\tبـ١')
        self.assertEqual([(r['start'], r['end']) for r in result['tokens']],
                         [(1, 3), (3, 15), (15, 17), (18, 22), (23, 29)])
        self.assertNotIn('قَرَأَ', json.dumps(result, ensure_ascii=False))
        self.assertEqual(raw.analyze(' \t')['tokens'], [])
        self.assertEqual(raw.analyze('قَرَأَ')['tokens'][0]['scores'],
                         raw.analyze('قرأ')['tokens'][0]['scores'])

    def test_pinned_proposals_and_counterexample(self):
        result = raw.analyze('سافرت ليلى إلى القاهرة.')
        self.assertTrue(result['advisory_only'])
        first, second = result['tokens'][:2]
        self.assertEqual(first, dict(start=0, end=10, roles=['verb', 'predicate'],
                                     scores=dict(verb=9991, subject=81, predicate=9937, passive=3558)))
        self.assertEqual(second['roles'], ['subject'])
        self.assertEqual([second['start'], second['end']], [11, 19])
        first['scores'].clear()
        self.assertEqual(raw.analyze('سافرت ليلى إلى القاهرة.')['tokens'][0]['scores']['verb'], 9991)
        missed = raw.analyze('أَكَلَ مُحَمَّدٌ تُفَّاحَةً.')
        self.assertTrue(all(not token['roles'] for token in missed['tokens']))

    def test_integer_scoring_against_hand_constructed_network(self):
        # A single active dimension gives [1, 2] then left + 2*center + right
        # three times, yielding [4, 5], [13, 14] and [40, 41]. Raw sigmoid
        # indices are exposed by a linear table, with a half-step tie at 41.
        def row(size, **values):
            vals = [0] * size
            for index, weight in values.items():
                vals[int(index[1:])] = weight
            return vals

        def layer(size, active):
            return ([active] + [[0] * size] * 31, [0] * 32)

        embeddings = [[0] * 8] * 12288
        embeddings[1], embeddings[2] = row(8, i0=1), row(8, i0=2)
        middle = layer(96, row(96, i0=1, i32=2, i64=1))
        layers = [layer(144, row(144, i0=1)), middle, middle, middle,
                  ([row(32, i0=1), row(32, i0=-1), [0] * 32, [0] * 32],
                   [0, 0, 64000, -64000])]
        model = (embeddings, layers, 64, list(range(641)), [0] * 4)
        self.assertEqual(raw._scores([(0, 2, 'ا'), (3, 5, 'ب')], model),
                         [[340, 300, 640, 0], [341, 300, 640, 0]])

    def test_no_model_override_or_silent_truncation(self):
        self.assertEqual(sha256(raw.DATA.read_bytes()).hexdigest(), raw.PIN)
        raw.analyze('ا')  # A cache hit must not mask a subsequent changed file.
        with patch.object(Path, 'read_bytes', return_value=b'{}'), self.assertRaises(ValueError):
            raw.analyze('ا')
        for value in ({'text': 'ا'}, b'text', True, None):
            with self.assertRaises(ValueError):
                raw.analyze(value)
        for value in ('،' * 1025, 'ا' * 8193):
            with self.assertRaises(OverflowError):
                raw.analyze(value)
        self.assertEqual(len(raw._tokens('،' * 1024)), 1024)
        self.assertEqual(len(raw._tokens('ا' * 8192)), 1)


if __name__ == '__main__':
    unittest.main()
