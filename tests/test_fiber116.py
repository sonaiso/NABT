"""Independent finite oracles for the public owner; raw answers stay internal."""
from itertools import combinations, product
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch
import unittest

from tools.grammar_catalog.fiber116 import SCOPE, evaluate, _digits, _ledger, _validate_tree
from tools.grammar_catalog.fiber116_algebra import compute
from nabt.codec import unpack_cells


def tree(active, facts, rules, goal='G'):
    return dict(vocabulary=active, present=active, facts=facts, rules=rules, goal=goal)


def rule(head, *atoms, needs=(), blockers=()):
    return dict(head=head, requires=list(atoms), needs=needs, blockers=blockers)


def record(a,b,q,invert=False):
    v=['الْفَائِزُ '+a,'الْغَائِبُ '+b]
    if invert:
        v.reverse()
    return SCOPE+'يُكْرَمُ الْفَائِزُ إِلَّا الْغَائِبَ. '+'. '.join(v)+'. '+q+'، هَلْ يُكْرَمُ؟'


class TestFiber(unittest.TestCase):
    def test_bf16_exact_channel(self):
        model = deepcopy(_ledger()['projection'])
        self.assertEqual(_digits(model), tuple(range(1, 117)))
        model['dual'][0] = str(int(model['dual'][0]) + 1)
        with self.assertRaises(ValueError):
            _digits(model)

    def test_proposals_never_change_closure(self):
        a, b = 'خَالِدٌ', 'سَالِمٌ'
        x = evaluate(record(a,b,a), [])
        self.assertEqual(x['status'], 'LICENSED')
        obs = x['advisory']
        self.assertEqual(obs['schema'], 'nabt.fiber116.observation.v2')
        self.assertEqual(obs['profile'], 'fiber116.tree.v2')
        self.assertEqual(obs['authority'], 'NONE')
        self.assertIsNone(obs['chosen'])
        self.assertNotIn('score_micro', obs)
        self.assertEqual(obs['source_sha256'], sha256(record(a,b,a).encode()).hexdigest())
        inverted = evaluate(record(a,b,a,True), [])['advisory']
        self.assertEqual(obs['proposed'], inverted['proposed'])
        self.assertEqual(obs['canonical_sha256'], inverted['canonical_sha256'])
        self.assertNotEqual(obs['source_sha256'], inverted['source_sha256'])
        self.assertEqual(obs['tree']['slots']['A']['occurrence'], 5)
        self.assertEqual(inverted['tree']['slots']['A']['occurrence'], 7)
        obs['tree']['slots']['A']['span'][0] = 0
        self.assertNotEqual(evaluate(record(a,b,a), [])['advisory'], obs)
        self.assertIsNone(evaluate(record(a,b,a), ['identity'])['advisory'])
        self.assertIsNone(evaluate(record(a,b,a)[len(SCOPE):], [])['advisory'])
        book = deepcopy(_ledger())
        book['model'] = None
        with patch('tools.grammar_catalog.fiber116._ledger', return_value=book):
            y = evaluate(record(a,b,a), [])
            self.assertIsNone(y['advisory'])
            self.assertEqual(y['proof'], x['proof'])
            self.assertEqual(y['status'], 'LICENSED')

    def test_all_compiled_signs_and_rejection_of_corruption(self):
        model = _ledger()['model']
        self.assertEqual(len(model['cells']), 116)
        for i, row in enumerate(model['cells']):
            self.assertEqual(''.join('1' if n > 0 else '0' for n in row), f'{i:07b}')
        for key, signs in [('and', '0001'), ('eq', '1001'), ('not', '10')]:
            self.assertEqual(''.join('1' if n > 0 else '0' for n in model['gates'][key]), signs)
            for i in range(len(signs)):
                bad = deepcopy(model)
                bad['gates'][key][i] *= -1
                with self.subTest(gate=key, index=i), self.assertRaises(ValueError):
                    _validate_tree(bad)
        for i in range(116):
            bad = deepcopy(model)
            bad['cells'][i][i % 7] *= -1
            with self.subTest(cell=i), self.assertRaises(ValueError):
                _validate_tree(bad)
        for corrupt in (0, True, -0.5, '1', None):
            bad = deepcopy(model)
            bad['cells'][1][-1] = corrupt
            with self.subTest(margin=corrupt), self.assertRaises(ValueError):
                _validate_tree(bad)
        for bad in (dict(model, cache={}), dict(model, profile='fiber116.roles.v1'),
                    dict(model, weights_sha256='oops'), dict(model, cells=model['cells'][:-1]),
                    dict(model, gates=dict(model['gates'], extra=[1]))):
            with self.assertRaises(ValueError):
                _validate_tree(bad)
        book = deepcopy(_ledger())
        book['model']['gates']['eq'][0] = 0
        with patch('tools.grammar_catalog.fiber116._ledger', return_value=book), self.assertRaises(ValueError):
            evaluate(record('خَالِدٌ', 'سَالِمٌ', 'خَالِدٌ'), [])

    def test_tree_from_actual_bits_and_length_guard(self):
        for a, b, q in product(('خَالِدٌ', 'سَالِمٌ', 'زَيْدٌ'), repeat=3):
            out = evaluate(record(a,b,q), [])
            obs = out['advisory']
            tree = obs['tree']
            self.assertEqual(obs['proposed'], dict(condition=a == q, exception=b == q, composed=a == q != b))
            self.assertEqual(tree['grant']['active'], a == q != b)
            self.assertEqual(tree['blocker']['active'], b == q)
            self.assertEqual(obs['minimum_support'], out['proof']['minimum_for_current_verdict']['example'])
            self.assertGreater(obs['min_abs_margin'], 0)
            tapes = {}
            for name, word in zip('ABQ', (a, b, q)):
                slot = tree['slots'][name]
                occ = out['binding']['occurrences'][slot['occurrence']]
                self.assertEqual((occ['word'], occ['span'], occ['address']), (word, slot['span'], slot['address']))
                tapes[name] = ''.join(f'{cell:07b}' for cell in occ['cells'])
            for name, operation in [('A', 'condition'), ('B', 'exception')]:
                row = tree[operation]
                same_length = len(tapes[name]) == len(tapes['Q'])
                self.assertEqual(row['same_length'], same_length)
                self.assertEqual(row['tested_bits'], len(tapes['Q']) if same_length else 0)
                mismatch = [i for i, (x, y) in enumerate(zip(tapes[name], tapes['Q'])) if x != y]
                self.assertEqual(row['differing_bits'], mismatch if same_length else [])

    def test_occurrence_cannot_change_pinned_forms(self):
        text = record('خَالِدٌ', 'سَالِمٌ', 'خَالِدٌ')
        first = evaluate(text, [])['binding']['occurrences']
        before = first[5]['cells'][:]
        first[5]['cells'][:] = [0]
        self.assertEqual(first[8]['cells'], before)
        replay = evaluate(text, [])['binding']['occurrences']
        self.assertEqual(replay[5]['cells'], before)
        self.assertEqual(replay[5]['address'], first[5]['address'])
        retracted = evaluate(text, ['context'])['proof']['stages']
        self.assertFalse({'condition_matches', 'clearance', '!grant'}.intersection(
            item for layer in retracted for item in layer))

    def test_unsupported_and_no_authority(self):
        for text in ['نص لم تسمه القواعد','زَيْدٌ حَكِيمٌ وَ', 'هَلْ']:
            r=evaluate(text,[])
            self.assertEqual(r['status'],'DEFER')
            self.assertIsNone(r['chosen'])
        for cut in [['rule','rule'],[True],['missing']]:
            with self.assertRaises(ValueError):
                evaluate('زَيْدٌ حَكِيمٌ',cut)

    def test_finite_scope_and_all_deletions(self):
        keys=['rule','identity','condition','exception','query','text','singleton','context']
        for a,b,q in product(('خَالِدٌ','سَالِمٌ'),repeat=3):
            for order in [False,True]:
                t=record(a,b,q,order)
                p=evaluate(t,[])
                for w in p['binding']['occurrences']:
                    self.assertEqual(w['word'],t[slice(*w['span'])])
                    self.assertEqual(list(unpack_cells(bytes.fromhex(w['packed_hex']))),w['cells'])
                for bits in product((False,True),repeat=8):
                    cut=[k for k,dropped in zip(keys,bits) if dropped]
                    r=evaluate(t,cut)
                    blocked=b==q and not (set(cut)-{'condition','singleton'})
                    expected='BLOCKED' if blocked else 'LICENSED' if a==q!=b and not cut else 'DEFER'
                    self.assertEqual(r['status'],expected)
                    if cut:self.assertIsNone(r['advisory'])
                self.assertEqual(p,evaluate(t,[]))
                states=256 if a==q!=b else 64 if b==q else 1
                self.assertEqual(p['proof']['future']['states'],states)

    def test_ambiguity_and_role_boundaries(self):
        t=record('خَالِدٌ','سَالِمٌ','خَالِدٌ')
        for bad in [t.replace('خَالِدٌ','خَالِدًا'),t.replace('إِلَّا','حَتَّى'),
                    t.replace('الْغَائِبُ','الْفَائِزُ'),t.replace('سَالِمٌ','سَالِمٌ وَزَيْدٌ')]:
            self.assertEqual(evaluate(bad,[])['status'],'DEFER')
        unscoped=t[len(SCOPE):]
        for t0 in [unscoped,unscoped.replace('سَالِمٌ','خَالِدٌ')]:
            self.assertEqual(evaluate(t0,[])['status'],'DEFER')
        self.assertEqual(len(evaluate('زَيْدٌ كَاتِبٌ',[])['readings']),3)
        self.assertEqual(evaluate(record('زَيْدٌ','سَالِمٌ','سَعْدٌ'),[])['status'],'DEFER')

    def test_least_set_against_exhaustive_models(self):
        # Cross-check against the intersection of all closed supersets.
        atoms='ABG'
        rows=[rule('B','A'),rule('G','B'),rule('B','G'),rule('A','G')]
        for count in range(5):
            for subset in combinations(rows,count):
                for seeds in ([],['A'],['G']):
                    plan=tree(['x'],[(v,'x') for v in seeds],subset)
                    models=[]
                    for mask in product((False,True),repeat=3):
                        m={v for v,yes in zip(atoms,mask) if yes}
                        if m.issuperset(seeds) and all(r['head'] in m or not m.issuperset(r['requires']) for r in subset):
                            models.append(m)
                    got=compute(plan,[])
                    self.assertEqual(set(sum(got['stages'],[])),set.intersection(*models))
                    self.assertEqual(got['stages'],compute(tree(['x'],plan['facts'],subset[::-1]),[])['stages'])
                    self.assertEqual(compute(plan,['x'])['status'],'DEFER')

    def test_irredundant_is_not_minimum_and_guard_retraction(self):
        p=tree(list('abc'),[],[rule('G',needs=['a']),rule('G',needs=['b','c'])])
        self.assertEqual(compute(p,[])['minimum_for_current_verdict'],dict(size=1,count=1,example=['a']))
        self.assertEqual(compute(p,['a'])['minimum_for_current_verdict']['size'],2)
        p=tree(['allow','block'],[],[rule('G',needs=['allow'],blockers=['block']),rule('!G',needs=['block'])])
        self.assertEqual(compute(p,[])['status'],'BLOCKED')
        self.assertEqual(compute(p,['block'])['status'],'LICENSED')
        p['rules'][0]['blockers']=[]
        self.assertEqual(compute(p,[])['status'],'CONFLICT')
        self.assertEqual(compute(p,['block','allow'])['status'],'DEFER')

