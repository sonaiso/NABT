"""Independent oracles for lossless coverage and the advisory-only boundary."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tools.grammar_catalog import fiber116, fiber116_open as opened, fiber116_raw as raw
from tools.grammar_catalog import gateway_routes, ntp


HERE = Path(__file__).resolve().parents[1] / 'integrations/fiber116'


class OpenSurfaceTests(TestCase):
    def test_all_cells_residuals_and_corruption(self):
        for i, c in enumerate('ابتثجحخدذرزسشصضطظعغفقكلمنهويء'):
            self.assertEqual(opened.encode(c), [['mask', 4 * i]])
            for j, h in enumerate('َُِْ'):
                self.assertEqual(opened.decode([['cell', i * 4 + j]]), c + h)
        for s in ['أ', 'ا\u0654', 'قِرَاءَةٌ', 'سَّ', 'سَّ', 'ی ہے', '🙂\r\n', '😀' * 2048]:
            self.assertEqual(opened.decode(opened.encode(s)), s)
        self.assertNotEqual(opened.encode('أ'), opened.encode('ا\u0654'))
        for tape in [[['mask', 3]], [['cell', True]], [['cell', 116]], [['scalar', 0xd800]],
                     [['scalar', ord('ب')]], [['mask', 4], ['scalar', ord('َ')]]]:
            with self.assertRaises(ValueError):
                opened.decode(tape)

    def test_boundary_and_scope(self):
        text = '🙂 «قال «بُِ» ثم سكت»'
        r = opened.observe({'text': text})
        self.assertFalse(r['complete_arabic'])
        self.assertEqual(r['scopes']['guillemets'][1]['parent'], 0)
        self.assertEqual(r['mark_review_utf8'], [text.encode().index('ِ'.encode())])
        for obj, cut in zip(r['scopes']['guillemets'], ['«قال «بُِ» ثم سكت»', '«بُِ»'], strict=True):
            self.assertEqual(text.encode()[obj['start']:obj['end']], cut.encode())
        self.assertFalse(opened.observe({'text': '» «'})['scopes']['balanced'])
        many = opened.observe({'text': '!' * 1025, 'padt_research': True})
        self.assertEqual(many['neural']['reason'], 'RESOURCE_LIMIT')
        self.assertEqual(opened.decode(many['tape']), '!' * 1025)

    def test_dictionary_is_a_blinded_reference_not_a_disambiguator(self):
        data = json.loads(opened.REVIEW.read_bytes())
        self.assertFalse(data['human_review'])
        self.assertEqual([x['id'] for x in data['cases']], list(range(1, 21)))
        for t in data['cases']:
            self.assertIn(t['target'], t['text'])
            for read in (t['left'], t['right']):
                self.assertEqual(read['id'], t['id'])
                self.assertTrue(read['source'].startswith('https://'))
                self.assertEqual(read['ambiguous'], t['alignment'] is None)
            self.assertEqual(t['left']['pos'], t['right']['pos'])
        self.assertEqual([x['id'] for x in data['cases'] if not x['alignment']], [11, 12, 20])
        r = opened.observe({'text': 'هذا البيت، وهذا البيت. الخاتم.'})['lexical']
        self.assertIsNone(r['chosen'])
        self.assertEqual([len(x['candidates']) for x in r['occurrences']], [2, 2, 1])
        self.assertNotEqual(r['occurrences'][0]['utf8_span'], r['occurrences'][1]['utf8_span'])
        with self.assertRaises(ValueError):
            opened._index(opened.REVIEW.read_bytes() + b' ')

    def test_review_repair_keeps_prior_alternatives_and_does_not_resolve_a_use(self):
        expected = {'العقد': {'contract', 'necklace', 'decade'},
                    'علم': {'flag', 'know', 'discipline', 'knowledge'}}
        for word, senses in expected.items():
            report = opened.observe({'text': word})['lexical']
            self.assertIsNone(report['chosen'])
            self.assertFalse(report['exhaustive'])
            refs = report['occurrences'][0]['candidates']
            self.assertEqual({r['sense'] for r in refs}, senses)
            self.assertNotIn(20, [r['case_id'] for r in refs])
        self.assertEqual(opened.observe({'text': 'علمنا'})['lexical']['occurrences'], [])

    def test_inference_uses_exact_raw_input_and_never_supplies_evidence(self):
        s = 'سافرت ليلى إلى القاهرة.'
        def result(body):
            return gateway_routes.execute('ntp', ntp.request('fiber116', body)['payload'])
        plain, observed = result(dict(text=s)), result(dict(text=s, padt_research=True))
        self.assertEqual(plain['owner_result'], observed['owner_result'])
        self.assertEqual(observed['owner_result']['status'], 'DEFER')
        self.assertIsNone(plain['open_surface']['neural'])
        r = observed['open_surface']['neural']
        self.assertEqual(r['authority'], 'NONE')
        self.assertEqual(r['model_sha256'], sha256(raw.DATA.read_bytes()).hexdigest())
        self.assertIn('verb', r['tokens'][0]['roles'])
        self.assertIn('subject', r['tokens'][1]['roles'])
        self.assertEqual([s.encode()[t['start']:t['end']].decode() for t in r['tokens']],
                         ['سافرت', 'ليلى', 'إلى', 'القاهرة', '.'])
        for t in r['tokens']:
            self.assertNotIn('passive', t['roles'])
            self.assertNotIn('passive', t['scores'])
        with patch.object(raw, 'analyze', side_effect=OSError()):
            fail = result(dict(text=s, padt_research=True))
            self.assertEqual(fail['owner_result'], plain['owner_result'])
            self.assertEqual(fail['open_surface']['neural']['reason'], 'MODEL_UNAVAILABLE')
        with self.assertRaises(ValueError):
            raw._model(raw.DATA.read_bytes() + b' ')
        for bad in [1, 'true', None, {}, []]:
            with self.assertRaises(ValueError):
                ntp.request('fiber116', {'text': s, 'padt_research': bad})

    def test_published_head_and_retraction(self):
        meta = json.loads((HERE/'refit_metrics.json').read_bytes())
        rows = json.loads((HERE/'rows.json').read_bytes())
        self.assertEqual(sha256(b64decode(rows['data'], validate=True)).hexdigest(),
                         meta['after_sha256'])
        self.assertEqual(fiber116._ledger()['model']['weights_sha256'], meta['after_sha256'])
        self.assertNotEqual(meta['before_sha256'], meta['after_sha256'])
        s = json.loads((HERE.parents[1]/'examples/io_gateway/fiber116.json').read_bytes())
        request = dict(s['payload']['input'], padt_research=True)
        def execute(cut):
            p = ntp.request('fiber116', dict(request, withdraw=cut))['payload']
            return gateway_routes.execute('ntp', p)
        before = execute([])
        self.assertEqual(before['owner_result']['advisory']['weights_sha256'], meta['after_sha256'])
        with patch.object(raw, 'analyze', side_effect=AssertionError('must not run')):
            disabled = execute(['identity'])
        self.assertEqual(disabled['open_surface']['reason'], 'WITHDRAWAL')
        self.assertNotIn('neural', disabled['open_surface'])
        self.assertNotIn('lexical', disabled['open_surface'])
        self.assertIsNone(disabled['owner_result']['advisory'])
        self.assertEqual(disabled['owner_result']['status'], 'DEFER')
        self.assertEqual(before, execute([]))
