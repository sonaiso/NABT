"""Counterexamples to automatic promotion, unlimited positions and text normalization."""
import unittest
import json
from itertools import product
from dataclasses import replace
import numpy as np
import tape
from gates import review,Route,Witness,judge,aggregate,SCHEMAS
from reader import read,diagnostic
from distill import apply,learn
from relative import relocate
from joint import trace


class Boundary(unittest.TestCase):
    def test_cells(self):
        cells = [tape.encode(c+m) for c in tape.ABC for m in tape.MARK]
        self.assertEqual(cells,[[['cell',i]] for i in range(116)])
        self.assertNotEqual(tape.bits('ب'),tape.bits('بَ'))
        self.assertNotEqual(tape.bits('أ'),tape.bits('ا'))
        self.assertNotEqual(tape.bits('لَمْ'),tape.bits('لَنْ'))

    def test_offsets(self):
        text = ' أَكَلَ، ثمّ نامَ!'
        for word,(a,b) in tape.terms(text):
            self.assertEqual(text.encode()[a:b].decode(),word)
        self.assertIsNone(SCHEMAS['99']['cue_utf8'])
        self.assertIsNone(SCHEMAS['100']['cue_utf8'])

    def test_states(self):
        values = [set(),{False},{True},{False,True}]
        for i,j in product(range(4), repeat=2):
            self.assertEqual(values[aggregate([i,j],all_required=True)],{a and b for a in values[i] for b in values[j]})
            self.assertEqual(values[aggregate([i,j],all_required=False)],{a or b for a in values[i] for b in values[j]})
        self.assertEqual(judge(2,3),'awaitEvidence')
        self.assertEqual(judge(2,2),'vetoed')
        self.assertEqual(judge(2,0),'conflict')
        self.assertRaises(ValueError,judge,True,1)

    def test_substitution(self):
        r = Route(37,'03','قول','قراءة')
        w = Witness('A',r,'g0',True,'اختبار')
        self.assertEqual(review([replace(r,occurrence='2')],[w])['unbound'],['A'])
        self.assertRaises(ValueError,review,[r],[w,w])
        self.assertRaises(ValueError,review,[r],[w],['B'])
        self.assertRaises(ValueError,Witness,'A',r,'g0',1,'اختبار')

    def test_distilled_vacuum(self):
        self.assertEqual(learn(['من','من'],[1,2]),[])
        self.assertEqual(apply([{'out':2,'requires':['a','b']}],{'b':1}),{})

    def test_ambiguous_position(self):
        w = {0:{'anchors':{'مِنْ':2},'delta':1,'prefix':''}}
        p = dict(reranked=dict(governor=1),candidates=[{'pattern':0}])
        self.assertIsNone(relocate('من هنا من هناك',p,w)['after'])

    def test_no_implicit_approval(self):
        t = trace('إِنْ تَصْبِرْ تَظْفَرْ.','03')
        self.assertEqual(t['authority'],'NONE')
        self.assertFalse(t['licensed'])
        self.assertEqual(t['state'],'awaitEvidence')
        self.assertEqual(t['coupling']['reranked']['relation'],'conditional')
        self.assertNotEqual(t['coupling']['independent'],t['coupling']['reranked'])
        self.assertRaises(ValueError,trace,'نعم','16')

    def test_budget(self):
        for t in ['','…','x '*13,'ب'*513]:
            self.assertRaises(ValueError,diagnostic,t)


if __name__=='__main__':
    unittest.main()
