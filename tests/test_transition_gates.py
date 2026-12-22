"""Falsification tests for the D0 to D7 teaching example, excluding real judgments."""
from itertools import product
import json
from unittest import TestCase

from tools.grammar_catalog import causal_audit, masdar_matrix, ntp, relational, transition_gates as g
from tools.grammar_catalog.operations import ROOT


def trace(*cuts, profile='exercise'):
    return causal_audit.analyze(g.SOURCE, 'strike_case',
                                dict(transition=profile, withdraw=list(cuts)))['transition_trace']


class TransitionTests(TestCase):
    def test_steps_and_complete_witness_replay(self):
        for profile in g.PROFILES:
            r = trace(profile=profile)
            self.assertEqual(set(r['gates']), {'G'+str(i) for i in range(1, 20)})
            self.assertEqual([x['step'] for x in r['trace']], ['D'+str(i) for i in range(8)])
            self.assertIsNone(r['responsibility'])
            for name in r['witnesses']:
                after = trace(name, profile=profile)
                statuses = [t['status'] == 'PASS' for t in after['trace']]
                self.assertEqual(statuses, sorted(statuses, reverse=True))
                self.assertFalse(any(name in s for v in after['evidence']['goals'].values()
                                     for s in v['supports']))
                self.assertEqual(trace(profile=profile), r)

    def test_single_cut_oracle(self):
        self.assertEqual(trace()['highest'], 'D7')
        for key, degree in [('concept', None), ('T01.1', 'D0'), ('form', 'D0'), ('syntax', 'D1'),
                            ('impact', 'D1'), ('report', 'D2'), ('direction', 'D3'), ('scope', 'D4'),
                            ('duty', 'D4'), ('path', 'D5'), ('new_damage', 'D5'), ('choice', 'D5'),
                            ('identity', 'D5'), ('no_contact', 'D5'), ('no_exception', 'D5'),
                            ('training_rule', 'D6'), ('referral', 'D6')]:
            self.assertEqual(trace(key)['highest'], degree, key)
        self.assertEqual(trace('path')['gates']['G16'], 'D6')
        self.assertEqual(trace('direction', 'training_rule')['highest'], 'D3')

    def test_three_way_output_is_not_parity(self):
        for h, r in product((True, False), repeat=2):
            c = g.source_class(h, r)
            self.assertEqual(sum(c['one_hot']), 1)
            self.assertEqual(c['primary'], {(True, True): 'HEARD', (True, False): 'HEARD',
                                            (False, True): 'ANALOGY', (False, False): 'DEFER'}[h, r])
        self.assertTrue(True ^ True ^ True)
        self.assertTrue(trace()['source_class']['both'])
        self.assertEqual(trace('T01.1')['source_class']['primary'], 'DEFER')
        with self.assertRaises(ValueError):
            g.source_class(1, False)
        other, = masdar_matrix.analyze('عَلِمَ عِلْم', 'sample',
                                       dict(verb=1, noun=2))['reference_candidates']
        self.assertFalse(other['matches_default'])
        self.assertEqual(other['status'], 'ATTESTED')

    def test_no_skip_or_unsupported_reversal(self):
        for i, j, cap in product(range(8), repeat=3):
            self.assertEqual(g.adjacent(i,j,cap), (i,j) in list(zip(range(cap), range(1,cap+1))))
        for bad in (False, -1, 8, '7'):
            with self.assertRaises(ValueError):
                g.adjacent(3,4,bad)
        self.assertEqual(trace()['gates']['G19'], 'NO_INVERSE_WITNESS')
        self.assertEqual(trace('surface')['gates']['G8'], 'PASS')
        self.assertEqual(trace('surface')['gates']['G9'], 'DEFER')
        self.assertEqual(trace('surface')['highest'], 'D7')
        self.assertEqual(trace('member')['gates']['G8'], 'DEFER')
        self.assertEqual(trace('mobility')['gates']['G9'], 'DEFER')

    def test_scope_and_conflict(self):
        normal = trace()['gates']
        self.assertEqual(normal['G13'], 'REVIEW_ONLY')
        self.assertEqual(normal['G14'], 'TRANSITIVE')
        self.assertEqual(normal['G15']['direct_hit'], 'الكرة')
        self.assertEqual(normal['G15']['mediated_damage'], 'الزجاج')
        self.assertEqual(trace('syntax')['gates']['G14'], 'DEFER')
        self.assertEqual(trace(profile='out_of_scope')['gates']['G13'], 'NOT_APPLICABLE')
        self.assertEqual(trace('scope', profile='out_of_scope')['gates']['G13'], 'DEFER')
        disputed = trace(profile='opposed')
        self.assertEqual(disputed['highest'], 'D6')
        self.assertEqual(disputed['gates']['G18'], 'CONFLICT')
        self.assertEqual(trace('opposition', profile='opposed')['highest'], 'D7')
        self.assertEqual(trace('referral', profile='opposed')['gates']['G6'], 'BLOCKED')

    def test_fixed_ntp_case(self):
        req = json.loads((ROOT/'examples/io_gateway/causal_strike.json').read_text())
        body = req['payload']['input']
        self.assertEqual(req, ntp.request('relations.analyze', body))
        owner = relational.analyze(body)
        self.assertEqual(owner['owner_failures'], {})
        self.assertFalse(owner['empirical_causality_established'])
        self.assertEqual(owner['causal_audit']['status'], 'DEFER')
        self.assertEqual(owner['causal_audit']['transition_trace'], trace())
        for x in [dict(transition=None),dict(transition='exercise', grade=7),
                  dict(transition='exercise', withdraw=['unlisted']),dict(transition='verdict'),
                  dict(transition='exercise', withdraw=['path','path'])]:
            with self.assertRaises(ValueError):
                ntp.request('relations.analyze', dict(body, causal_audit=x))
        with self.assertRaises(ValueError):
            ntp.request('relations.analyze', dict(body, text='لم يضرب'))
