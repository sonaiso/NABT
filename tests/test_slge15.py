"""SLGE proposals cannot authorize an action or settle an interpretation."""
from copy import deepcopy
from pathlib import Path
from hashlib import sha256
from itertools import product
import json
from unittest import TestCase, mock

from tools.grammar_catalog import fiber116_open, gateway_routes, ntp, slge15 as slge
from integrations.fiber116.slge import fit, recovery


def read(text, **extra):
    p = ntp.request('fiber116', dict(text=text, slge_review=True, **extra))
    return gateway_routes.execute('ntp', p['payload'])


class SLGE15(TestCase):
    def test_reproduce_only_from_annotations(self):
        self.assertEqual(fit.fit(), slge.MODEL.read_bytes())
        self.assertEqual(fit.evaluate(), json.loads((fit.HERE/'transfer_results.json').read_bytes()))
        with self.assertRaises(ValueError):
            slge._load(slge.MATRIX.read_bytes(), slge.MODEL.read_bytes()+b' ')

    def test_topic_names_only_propose(self):
        for row in json.loads(slge.MATRIX.read_bytes()):
            with self.subTest(criterion=row['id']):
                report = read(row['title'])['slge_observation']
                by_id = {r['criterion']: r for r in report['candidates']}
                self.assertEqual(by_id[row['id']]['pending'], row['requirements'])
                self.assertEqual(by_id[row['id']]['route'], 'PENDING')
                self.assertIsNone(report['chosen'])

    def test_recovery_and_loss_with_same_judgment(self):
        self.assertEqual(recovery.evaluate(), dict(texts=4, snapshots=520,
                         judgment=520, support=520, alternatives=520, joint=520,
                         interventions=516, silenced=516, restored=516))
        scoped, _, senses, _ = recovery.cases()
        for case, lost in ((scoped, 'support'), (senses, 'alternatives')):
            answer = recovery.run(case[0], [])['owner_result']
            if lost == 'support':
                answer['proof']['minimum_for_current_verdict']['example'].pop()
            else:
                answer['readings'].pop()
            scores = recovery.compare(case, [], answer)
            self.assertTrue(scores['judgment'])
            self.assertFalse(scores[lost])

    def test_four_states_per_local_obligation(self):
        rows = json.loads(slge.MATRIX.read_bytes())
        self.assertEqual([row['id'] for row in rows], [f'{i:02}' for i in range(1,16)])
        refs = json.loads((fit.HERE/'references.json').read_bytes())
        runs = 0
        for row in rows:
            self.assertTrue(set(row['refs'].split()) <= refs.keys())
            n = len(row['requirements'])
            for xs in product((1,0,-1,2), repeat=n):
                got = slge.route(xs)
                self.assertEqual(got == 'SUPPORTED_ROUTE', all(v == 1 for v in xs))
                self.assertEqual(got == 'CONFLICT', 2 in xs)
                self.assertEqual(got == 'REFUTED_ROUTE', -1 in xs and 2 not in xs)
                self.assertEqual(got == 'PENDING', 0 in xs and min(xs) == 0 and max(xs) < 2)
                runs += 1
        self.assertEqual(runs,9216)
        for invalid in ([], [True], [False], [3], [1.0]):
            with self.assertRaises(ValueError):
                slge.route(invalid)

    def test_occurrence_and_scope(self):
        text = '📘 «مَفْهُومُ العَدَدِ» ثم مفهوم العدد. دلالة الاقتضاء'
        result = read(text)
        plain = gateway_routes.execute('ntp',ntp.request('fiber116',{'text':text})['payload'])
        self.assertNotIn('slge_observation',plain)
        review = result.pop('slge_observation')
        self.assertEqual(result, plain)
        self.assertEqual(review['authority'], 'NONE')
        self.assertFalse(review['neural_selection_permitted'])
        self.assertIsNone(review['chosen'])
        self.assertEqual(review['source_sha256'], sha256(text.encode()).hexdigest())
        by_code = {r['criterion']:r for r in review['candidates']}
        self.assertTrue({'09','06'} <= by_code.keys())
        for row in by_code.values():
            self.assertEqual(row['route'],'PENDING')
            self.assertTrue(row['pending'])
            for i in row['occurrence_indices']:
                hit = review['occurrences'][i]
                self.assertEqual(hit['criterion'],row['criterion'])
                self.assertEqual(text.encode()[slice(*hit['utf8_span'])].decode(),hit['surface'])
        marks = [r for r in review['occurrences'] if slge.spelling(r['surface'])=='مفهوم العدد']
        self.assertEqual(len(marks),2)
        self.assertNotEqual(marks[0]['utf8_span'],marks[1]['utf8_span'])
        split = read('مفهوم. العدد')['slge_observation']
        self.assertNotIn('مفهوم. العدد', [x['surface'] for x in split['occurrences']])

    def test_withdrawal_and_no_injection(self):
        text = json.loads((fit.ROOT/'examples/io_gateway/fiber116.json').read_bytes())['payload']['input']['text']
        before = read(text)
        cut = read(text,withdraw=['identity'])
        self.assertEqual(cut['slge_observation']['reason'],'WITHDRAWAL')
        self.assertEqual(cut['slge_observation']['occurrences'],[])
        self.assertNotIn('sanad', cut['slge_observation'])
        self.assertIsNone(cut['owner_result']['advisory'])
        self.assertEqual(before,read(text))
        for key, val in [('slge_review',1),('slge_review','yes'),('route_states',[1]),
                         ('slge_weights',{}),('slge_approved',True)]:
            with self.assertRaises(ValueError):
                ntp.request('fiber116',{'text':text,key:val})

    def test_fail_closed(self):
        view = fiber116_open.observe({'text':'إذا حضر أحمد'})
        with mock.patch.object(slge,'MODEL',Path('/missing-model')):
            self.assertEqual(slge.observe(view)['reason'],'MODEL_UNAVAILABLE')
        altered = deepcopy(view)
        altered['source_sha256']='0'*64
        with self.assertRaises(ValueError):
            slge.observe(altered)
        for s,reason in [('كل '*55,'RESOURCE_LIMIT'),('اسم '*129,'RESOURCE_LIMIT'),
                         ('«المانع','SOURCE_REVIEW'),('إُِذا','SOURCE_REVIEW')]:
            r = slge.observe(fiber116_open.observe({'text':s}))
            self.assertEqual(r['reason'],reason)
            self.assertFalse(r['occurrences'])


class SanadReview(TestCase):
    def setUp(self):
        from tools.grammar_catalog import sanad116
        self.module = sanad116
        self.text = 'قررت المدرسة فتح المختبر، ولا نعلم هل حضر المشرف.'
        self.start = mock.patch.object(sanad116, 'CHECKPOINT', Path('/missing-sanad-checkpoint'))
        self.start.start()
        self.addCleanup(self.start.stop)

    def test_scope_fallback_and_non_authority(self):
        review = read(self.text)['slge_observation']
        s = review['sanad']
        self.assertEqual(s['source_sha256'], review['source_sha256'])
        self.assertEqual(s['channel'], 'CV116')
        self.assertEqual(s['allam']['status'], 'CHECKPOINT_NOT_INSTALLED')
        self.assertEqual(s['predicted_state'], 'INCOMPLETE')
        self.assertEqual(s['qualifier']['surface'], 'ولا نعلم هل حضر المشرف')
        a, b = s['qualifier']['utf8_span']
        self.assertEqual(self.text.encode()[a:b].decode(), s['qualifier']['surface'])
        self.assertEqual((s['authority'], s['licensed'], s['chosen'], s['application']),
                         ('NONE', False, None, 'PENDING'))
        for key in ('sanad', 'predicted_state', 'checkpoint', 'qualifier'):
            with self.assertRaises(ValueError):
                ntp.request('fiber116', {'text': self.text, key: 'SUFFICIENT'})

    def test_scope_withdrawal_and_replay(self):
        before = read(self.text)
        for t in ('تنجح التجربة، «لا يوجد مانع».', 'تنجح التجربة، هل يوجد مانع؟',
                  'English test, multiple words.', 'قررت المدرسة فتح المختبر.', 'قالت «نعم، بشرط».',
                  'فتح المختبر، ولا نعلم، هل حضر المشرف.'):
            s = read(t)['slge_observation']['sanad']
            self.assertEqual(s['status'], 'DEFER')
            self.assertIsNone(s['predicted_state'])
        cut = slge.observe(fiber116_open.observe(dict(text=self.text, withdraw=['identity'])))
        self.assertEqual(cut['reason'], 'WITHDRAWAL')
        self.assertNotIn('sanad', cut)
        self.assertEqual(before, read(self.text))

    def test_pins_and_lexical_independence(self):
        for name in self.module.PINS:
            self.module.read_asset(name)
        text = 'جاء مفهوم العدد، ولا نعلم هل اكتمل النص.'
        old = read(text)['slge_observation']
        self.assertTrue(old['occurrences'])
        with mock.patch.dict(self.module.PINS, {'contrast.json': '0'*64}):
            new = read(text)['slge_observation']
        self.assertEqual(new['sanad']['reason'], 'MODEL_UNAVAILABLE')
        self.assertIsNone(new['sanad']['predicted_state'])
        for key in ('candidates', 'occurrences', 'model_sha256', 'chosen'):
            self.assertEqual(old[key], new[key])

    def test_no_tie_break_into_license(self):
        self.assertEqual(self.module.state([6, 6, -2]), 'DEFER_TIE')
        self.assertEqual(self.module.state([9, 6, -2]), 'SUFFICIENT')
        self.assertEqual(self.module.state([6, 5, 8]), 'BLOCKED')

    def test_guard_all_pairs_including_ties(self):
        labels = self.module.LABELS3 + ("DEFER_TIE",)
        for incumbent, proposed in product(labels, repeat=2):
            with self.subTest(old=incumbent, new=proposed):
                actual = self.module.guarded_state(incumbent, proposed)
                self.assertEqual(actual == "SUFFICIENT",
                                 incumbent == proposed == "SUFFICIENT")
                if proposed == "DEFER_TIE" or incumbent == "DEFER_TIE" and proposed == "SUFFICIENT":
                    self.assertEqual(actual, "DEFER_TIE")
                if proposed in ("BLOCKED", "INCOMPLETE"):
                    self.assertEqual(actual, proposed)

    def test_refit_fallback_and_disagreement_in_receipt(self):
        import sys
        import types
        path = Path(self.module.__file__).resolve().parent
        net = types.ModuleType("tools.grammar_catalog.sanad_allam")
        for new, expected, guarded in (
             ([1000, 0, 0], "BLOCKED", True),
             ([0, 1000, 0], "INCOMPLETE", False),
             (None, "BLOCKED", False)):
            meta = dict(status="RAN", refit_status="INCUMBENT_ONLY" if new is None else "RAN")
            net.infer = mock.Mock(return_value=(meta, ([0, 0, 1000], new)))
            with mock.patch.object(self.module, "CHECKPOINT", path), mock.patch.dict(
                    sys.modules, {net.__name__: net}):
                ans = read(self.text)["slge_observation"]["sanad"]
            self.assertEqual(ans["predicted_state"], expected)
            self.assertEqual(ans["allam"]["guard_applied"], guarded)
            asset = "projection.npz" if new is None else "projection_safe.npz"
            self.assertEqual(ans["allam"]["contrast_sha256"], self.module.PINS[asset])
            self.assertIsNone(ans["chosen"])
            self.assertEqual((ans["authority"], ans["licensed"]), ("NONE", False))
