"""Spelling, sense and authority are distinct at the relations boundary."""
from collections import Counter
from itertools import product
import json
from unittest import TestCase
from tools.grammar_catalog import masdar_matrix as m, ntp, relational


def read(text, **opt):
    return m.analyze(text, 'evidence', opt or {'noun': 1})['reference_candidates']


class MasdarMatrixTests(TestCase):
    def test_policy_all_inputs_and_precedence(self):
        self.assertEqual(Counter(m.decide(*bits) for bits in product((False, True), repeat=5)),
                         {'DEFER':11, 'BLOCKED':8, 'CONFLICT':8, 'ATTESTED':4, 'ANALOGY':1})
        self.assertEqual(m.decide(True, False, False, True, True), 'DEFER')
        self.assertEqual(m.decide(False, True, True, True, True), 'CONFLICT')
        with self.assertRaises(ValueError):
            m.decide(1, False, False, False, True)

    def test_inventory_and_withdrawals(self):
        data = m.inventory()
        self.assertFalse(data['human_review'])
        original = [r for r in data['cases'] if not r['id'].startswith('X')]
        self.assertEqual(len(original), 67)
        self.assertEqual(len(set(r['id'].split('.')[0] for r in original)), 25)
        for r in original:
            key = m.support_id(r)
            opts = {'verb': 1, 'noun': 2}
            text = r['verb'] + ' ' + r['noun']
            def pick(cuts):
                matches = read(text, **opts, withdraw=cuts)
                return next(x for x in matches if x['case_id'] == key)
            s = pick([])
            self.assertEqual(s['status'], 'BLOCKED' if key == 'S03.2' else 'ATTESTED', key)
            hidden = pick([key])
            self.assertEqual(hidden['status'], 'DEFER')
            self.assertNotIn(key, hidden['witness_ids'])
            self.assertIsNone(hidden['reference'])
            self.assertEqual(s, pick([]))

    def test_open_vowels_and_occurrence_boundaries(self):
        self.assertEqual({r['kind'] for r in read('جلسة')}, {'once', 'manner'})
        self.assertEqual([r['kind'] for r in read('جِلْسَةً')], ['manner'])
        self.assertEqual([r['kind'] for r in read('جَلْسَة')], ['once'])
        self.assertEqual(read('جَلِْسَة'), [])
        self.assertEqual(read('جلسات'), [])
        self.assertEqual(read('سَعِدَ جُلُوس', verb=1, noun=2), [])
        self.assertEqual(read('مَضْرِب')[0]['status'], 'BLOCKED')
        self.assertEqual(read('مَضْرَب')[0]['status'], 'ATTESTED')
        self.assertFalse(read('عِلْمًا')[0]['matches_default'])
        text = '«علم» .. «علم»'
        r = m.analyze(text, 'x', dict(noun=2))
        a,b = r['occurrences']['noun']['utf8_span']
        self.assertEqual(text.encode()[a:b].decode(), 'علم')
        self.assertEqual(a,text.encode().rindex('علم'.encode()))
        self.assertEqual(r['context_status'], 'DEFER')
        self.assertIsNone(r['chosen'])
        self.assertIsNone(r['responsibility'])
        self.assertEqual(read('هذا المستخرج', noun=2), [])

    def test_independent_geometry_and_noninventory_roots(self):
        for root, form, target in [('نظم','فَعَّلَ','تَنْظِيم'), ('سلم','أَفْعَلَ','إِسْلَام'),
                                    ('قوم','اِسْتَفْعَلَ','اِسْتِقَامَة'), ('حمر','اِفْعَلَّ','اِحْمِرَار'),
                                    ('بعثر','فَعْلَلَ','بَعْثَرَة'), ('نقي','فَعَّلَ','تَنْقِيَة')]:
            self.assertIn(target,[m.realize(root,p) for p in m.propose(root,form)])
        self.assertEqual(m.propose('يمن','فَاعَلَ'), ('مُفَاعَلَة',))
        self.assertEqual(m.propose('علم','فَعِلَ'), ())
        self.assertEqual(m.propose('وعد','فَعَلَ','mimi'), ())
        self.assertEqual(m.propose('وعد','فَعَلَ','mimi',drops_waw=True), ('مَفْعِل',))
        self.assertEqual(m.propose('علم','فَعَّلَ','manner'), ())
        self.assertEqual(m.once_from('إِقَامَة'),'إِقَامَة وَاحِدَة')
        with self.assertRaises(ValueError):
            m.realize('قطع', 'فَعْلَلَة')

    def test_one_event_after_sound_change_and_evidence_scope(self):
        for root,form,expected in [('عون','اِسْتَفْعَلَ','اِسْتِعَانَة وَاحِدَة'),
                                    ('زكو','فَعَّلَ','تَزْكِيَة وَاحِدَة'),
                                    ('دحرج','فَعْلَلَ','دَحْرَجَة وَاحِدَة')]:
            self.assertEqual([m.realize(root,p) for p in m.propose(root,form,'once')], [expected])
        self.assertEqual(read('مَوْعِد')[0]['check_separately'], ['زمان','مكان'])
        self.assertEqual(read('تَجْرِبَة')[0]['status'],'DEFER')
        self.assertEqual(read('مَسْعَاة')[0]['witness_ids'],[])

    def test_preserve_alternatives_and_unrelated_senses(self):
        opts = dict(verb=1)
        for word, nouns in [('صام',{'صَوْم','صِيَام'}),('قاتل',{'قِتَال','مُقَاتَلَة'}),
                            ('زلزل',{'زَلْزَلَة','زِلْزَال'})]:
            results = read(word,**opts)
            self.assertEqual({x['noun'] for x in results if x['kind']=='ordinary'}, nouns)
            self.assertFalse(any(x['selected'] for x in results))
        self.assertEqual(read('صام', **opts), read('صام', **opts, withdraw=['S03.2']))
        self.assertEqual([x['noun'] for x in read('صام',**opts,withdraw=['T04.1'])
                          if x['status']=='ATTESTED'], ['صِيَام'])
        self.assertEqual(read('سَهُلَ', **opts, withdraw=['T06.1'])[0]['status'],'DEFER')
        self.assertEqual(len(read('سَهُلَ', **opts)),1)

    def test_published_request_is_accepted_by_inherited_readers(self):
        sample = json.loads((m.ROOT/'examples/io_gateway/masdar_matrix.json').read_bytes())
        body = sample['payload']['input']
        self.assertEqual(sample, ntp.request('relations.analyze',body))
        data = relational.analyze(body)
        self.assertEqual(data['owner_failures'], {})
        self.assertEqual([r['noun'] for r in data['masdar_matrix']['reference_candidates']],
                         ['جَلْسَة', 'جِلْسَة'])
        with self.assertRaises(ValueError):
            ntp.request('relations.analyze',dict(body,source_id='bad-source'))

    def test_gateway_and_tamper(self):
        body = {'text':'جَلَسَ جِلْسَةً','masdar_matrix':{'verb':1,'noun':2}}
        req = ntp.request('relations.analyze',body)
        self.assertEqual(req['route'], 'ntp')
        response = relational.analyze(body)
        self.assertFalse(response['empirical_causality_established'])
        self.assertFalse(response['world_truth_established'])
        self.assertEqual(response['masdar_matrix']['reference_candidates'][0]['kind'], 'manner')
        for opt in [{'noun':True}, {'noun':-1}, {}, {'verb':1,'noun':1},
                    {'noun':1,'withdraw':['bogus']},{'verb':2,'license':True}]:
            with self.assertRaises(ValueError):
                ntp.request('relations.analyze',dict(body,masdar_matrix=opt))
        with self.assertRaises(ValueError):
            m.checked(m.FILE.read_bytes()+b' ')
