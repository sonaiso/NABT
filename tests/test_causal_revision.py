"""Compare symbolic status and nearest masks to concrete replays, including dormant paths."""
from collections import Counter
from itertools import combinations
from unittest import TestCase
import json

from tools.grammar_catalog import causal_audit, causal_cases as c, ntp, transition_gates as t
from tools.grammar_catalog.causal_policy import Goal, Path, Witness, evaluate
from tools.grammar_catalog.causal_revision import ANY, LIMIT, Fold, diagnose
from tools.grammar_catalog.operations import ROOT


def ledger(key, goal, *cuts):
    return causal_audit.analyze(c.TEXTS[key], 'test',
             dict(dossier=key, withdraw=list(cuts), revision=goal))


def powerset(names):
    return [frozenset(group) for i in range(len(names)+1) for group in combinations(names, i)]


class RevisionTests(TestCase):
    def test_exhaustive_distance_and_ties_on_signed_graph(self):
        w = [Witness(str(i), k, 'fact', '', s) for i, (k, s) in enumerate((
            ('a', True), ('a', True), ('a', False), ('b', True), ('b', False), ('c', True)))]
        goals = [Goal('left', 1, (Path(('a',), ('b',)),)),
                 Goal('right', 1, (Path(('c', 'b')),)),
                 Goal('either', 2, (Path(('left',)), Path(('right',)))),
                 Goal('both', 2, (Path(('left', 'right')),))]
        fold = Fold(w, goals)
        masks = powerset([x.name for x in w])
        rows = {cut: evaluate(w, goals, cut)['goals'] for cut in masks}
        for goal in goals:
            g = goal.name
            labels = {cut: row[g]['status'] for cut, row in rows.items()}
            self.assertEqual(fold.counts(g)[0], Counter(labels.values()))
            for cut in masks:
                self.assertEqual(fold.read(g, cut), labels[cut])
                for mode in ('withdraw', 'restore', 'both'):
                    best = fold.distances(g, cut, mode)
                    for outcome in ANY:
                        edits = [cut ^ m for m in masks if labels[m] == outcome
                                 and (mode != 'withdraw' or cut <= m)
                                 and (mode != 'restore' or cut >= m)]
                        if not edits:
                            self.assertNotIn(outcome, best)
                            continue
                        size = min(map(len, edits))
                        nearest = sorted(tuple(sorted(s)) for s in edits if len(s) == size)
                        self.assertEqual(best[outcome], (size, len(nearest), nearest[:LIMIT]))

    def test_loss_of_support_is_not_loss_of_status(self):
        key = 'civil_review'
        before = ledger('device', key)
        one = ledger('device', key, 'expert')
        self.assertEqual(before['revision']['current'], one['revision']['current'])
        self.assertIn('expert', before['revision']['single_toggle']['supports_only'])
        self.assertIn('direct', one['revision']['single_toggle']['status_changed'])
        self.assertEqual(len(before['goals'][key]['supports']), 2)
        self.assertEqual(len(one['goals'][key]['supports']), 1)
        lost = ledger('device', key, 'direct', 'expert')
        end = lost['revision']['outcomes']['PASS']
        self.assertEqual(lost['revision']['current'], 'DEFER')
        self.assertEqual(end['restore_only'], 1)
        self.assertIsNone(end['withdraw_only'])
        self.assertEqual([e['restore'] for e in end['examples']], [['direct'], ['expert']])
        self.assertEqual(lost['status'], 'DEFER')
        self.assertIsNone(lost['responsibility'])
        self.assertEqual(lost['authority'], 'NONE')
        self.assertEqual(lost['withdrawn'], ['direct', 'expert'])

    def test_same_status_same_empty_support_different_repairs(self):
        a = ledger('device', 'civil_review', 'harm')
        b = ledger('device', 'civil_review', 'direct', 'expert', 'harm')
        for row in (a, b):
            self.assertEqual(row['goals']['civil_review']['supports'], [])
            self.assertEqual(row['revision']['current'], 'DEFER')
        self.assertEqual([r['revision']['outcomes']['PASS']['distance'] for r in (a, b)], [1, 2])

    def test_conflict_is_not_resolved_by_the_diagnostic(self):
        audit = ledger('prior_crack', 'lamp_review')
        r = audit['revision']
        self.assertEqual(r['current'], 'CONFLICT')
        self.assertIsNone(r['outcomes']['PASS']['restore_only'])
        self.assertEqual(r['outcomes']['BLOCKED']['examples'][0]['withdraw'], ['fresh'])
        self.assertEqual(r['outcomes']['PASS']['examples'][0]['withdraw'], ['earlier_photo'])
        self.assertEqual(r['outcomes']['DEFER']['distance'], 2)
        self.assertFalse(r['evidence_changed'])
        self.assertTrue(r['independent_resolution_required'])
        self.assertEqual(audit['atoms']['old_crack']['status'], 'CONFLICT')
        self.assertEqual(audit['goals']['rope_review']['status'], 'PASS')

    def test_strike_scope_missing_or_contested(self):
        for p, status, cost in [('exercise', 'DEFER', 2), ('opposed', 'CONFLICT', 3),
                                ('out_of_scope', 'BLOCKED', None)]:
            tr = t.run(t.SOURCE, 'test', dict(transition=p, withdraw=['path', 'training_rule'],
                                             revision='D7'))
            r = tr['evidence']['revision']
            self.assertEqual(r['current'], status)
            self.assertEqual(r['outcomes']['PASS']['distance'], cost)
            self.assertEqual(sum(x['valuations'] for x in r['outcomes'].values()), r['valuations'])
            self.assertEqual(tr['authority'], 'NONE')
            if p == 'out_of_scope':
                self.assertEqual(r['outcomes']['PASS']['valuations'], 0)
                self.assertEqual(tr['gates']['G13'], 'NOT_APPLICABLE')

    def test_truncation_keeps_exact_tie_count_and_order(self):
        w = [c.premise(str(i), '') for i in range(14)]
        goals = [c.rule('all', 1, *(a.name for a in w))]
        result = diagnose(w, goals, [], 'all')['outcomes']['DEFER']
        self.assertEqual(result['nearest_count'], len(w))
        self.assertEqual(len(result['examples']), LIMIT)
        self.assertTrue(result['truncated'])
        self.assertEqual(result, diagnose(w[::-1], goals, [], 'all')['outcomes']['DEFER'])

    def test_scope_and_client_validation(self):
        for bad in [True, 1, {}, [], None, 'D7', 'norm.sa120', 'direct', '']:
            with self.assertRaises(ValueError):
                ntp.request('relations.analyze', dict(text=c.DEVICE,
                            causal_audit=dict(dossier='device', revision=bad)))
        with self.assertRaises(ValueError):
            t.validate(t.SOURCE, dict(transition='exercise', revision='civil_review'))
        for invalid in (True, 2.0):
            with self.assertRaises(ValueError):
                Fold([c.premise('p', '')], [c.rule('g', invalid, 'p')])
        path = ROOT / 'examples/io_gateway/causal_revision.json'
        req = json.loads(path.read_bytes())
        self.assertEqual(req, ntp.request('relations.analyze', req['payload']['input']))
        old = causal_audit.analyze(c.DEVICE, 'test', dict(dossier='device'))
        new = ledger('device', 'civil_review')
        del new['revision']
        self.assertEqual(old, new)
