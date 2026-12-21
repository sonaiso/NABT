"""Independent finite oracles for the public owner; raw answers stay internal."""
from itertools import combinations, product
from copy import deepcopy
from unittest.mock import patch
import unittest

from tools.grammar_catalog.fiber116 import SCOPE, evaluate, _digits, _ledger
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
        self.assertEqual(obs['authority'], 'NONE')
        self.assertEqual(obs, evaluate(record(a,b,a,True), [])['advisory'])
        obs['score_micro']['direct'] = 0
        self.assertNotEqual(evaluate(record(a,b,a), [])['advisory'], obs)
        self.assertIsNone(evaluate(record(a,b,a), ['identity'])['advisory'])
        self.assertIsNone(evaluate(record(a,b,a)[len(SCOPE):], [])['advisory'])
        book = deepcopy(_ledger())
        book['model']['cache'][obs['canonical_sha256']] = [-1, -1, 1]
        with patch('tools.grammar_catalog.fiber116._ledger', return_value=book):
            y = evaluate(record(a,b,a), [])
            self.assertFalse(y['advisory']['proposed']['composed'])
            self.assertEqual(y['proof'], x['proof'])
            self.assertEqual(y['status'], 'LICENSED')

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

