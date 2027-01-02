"""Evidence order, one conditional contrast, no writes and native NTP replay."""
import os
import unittest
from copy import deepcopy
from dataclasses import replace
from itertools import product

from nabt.cognitive_fde import evidence_sufficiency as es
from nabt.cognitive_fde.core import EvidenceRef, Rejected, ResourceLimit
from tools.cognitive_fde.evidence_law import VERSION, Witness, assess, classify
from tools.check_fde_sufficiency import cases
from tools.cognitive_fde import owner
from tools.cognitive_fde.evidence_preferences import rows
from tools.grammar_catalog import gateway


def witness(key, *covers):
    return Witness(EvidenceRef(str(key), 1), 'source-' + str(key), 'snapshot-' + str(key),
                   frozenset(covers), 2, 1, 1, True, True, True, True, False, True, True)


def decide(pool, required=('root', 'role'), **kw):
    return assess(frozenset(required), pool, proposer='jais', record_hash='889856', **kw)


def request(name):
    req = cases()[name][0]
    req['payload']['input']['evidence_law'] = VERSION
    return req


class WitnessOrder(unittest.TestCase):
    def test_occurrence_889856_is_a_simulation_not_a_license(self):
        pool = [replace(witness(1, 'root', 'sense'), ceil=3), witness(2, 'role'),
                replace(witness(3, 'role', 'root'), origin='jais'),
                replace(witness(4, 'role', 'root'), blockers=frozenset(['contra']))]
        row = decide(pool)
        self.assertEqual((row['selected'], row['ceiling'], row['invalid']), (['1', '2'], 2, ['3']))
        self.assertEqual(row['blocked'], {'4': ['contra']})
        self.assertFalse(row['can_adopt'])
        self.assertEqual(row['action'], 'DEFER')
        row = decide(pool, ('role', 'root', 'reference'))
        self.assertEqual((row['missing'], row['minima'], row['ceiling']), (['reference'], [], None))

    def test_valid_first_and_revision_identity(self):
        w = witness(1, 'role', 'root')
        for kwargs in [dict(not_derived=False), dict(source_hash='889856'), dict(approved=False),
                       dict(hash_ok=False), dict(model_generated=True), dict(live=False),
                       dict(scope_ok=False), dict(external=False)]:
            self.assertEqual(decide([replace(w, **kwargs)])['invalid'], ['1'])
        with self.assertRaises(Rejected):
            decide([w, replace(w, ref=EvidenceRef('1', 3))])
        with self.assertRaises(Rejected):
            replace(w, ceil=True)
        with self.assertRaises(Rejected):
            decide([], ())
        with self.assertRaises(ResourceLimit):
            decide([witness(i, 'role', 'root') for i in range(17)])

    def test_cost_tie_is_never_broken_by_rank_or_order(self):
        a = replace(witness(1, 'role', 'root'), ceil=3, depth=3, cost=12)
        b = replace(witness(2, 'role', 'root'), ceil=2, depth=3, cost=12)
        self.assertEqual(decide([a, b]), decide([b, a]))
        self.assertEqual(decide([b, a])['minima'], [['1'], ['2']])
        self.assertEqual(decide([b, a])['selected'], [])
        self.assertEqual(decide([b, a])['action'], 'DEFER')
        self.assertEqual(decide([a, replace(b, depth=2)])['selected'], ['2'])
        self.assertEqual(decide([a, replace(b, cost=11, depth=40)])['selected'], ['2'])
        self.assertEqual(decide([a, witness(3, 'root'), witness(4, 'role')])['selected'], ['1'])

    def test_all_binary_three_witness_incidence_matrices(self):
        # Independent oracle enumerates covers by bitwise union, including tied optima.
        for masks in product(range(4), repeat=3):
            pool = [witness(i, *(x for j, x in enumerate(('root', 'role')) if m >> j & 1))
                    for i, m in enumerate(masks)]
            options = []
            for subset in range(1, 8):
                union = 0
                for i, m in enumerate(masks):
                    if subset >> i & 1:
                        union |= m
                if union == 3:
                    options.append(tuple(str(i) for i in range(3) if subset >> i & 1))
            n = min(map(len, options), default=None)
            self.assertEqual({tuple(p) for p in decide(pool)['minima']}, {p for p in options if len(p) == n})

    def test_comparison_must_defeat_all_declared_rivals(self):
        w = replace(witness(1, 'role', 'root'), favours=frozenset(['a']))
        kwargs = dict(previous=True, direct=True, rivals=w.favours)
        self.assertEqual(decide([w], **kwargs)['action'], 'PREFERRED')
        for change in [dict(rivals=frozenset()), dict(rivals=frozenset(['a', 'b'])),
                       dict(previous=False), dict(reverse=True), dict(direct=False)]:
            self.assertEqual(decide([w], **(kwargs | change))['action'], 'DEFER')
        self.assertEqual(decide([w], opposition=True, **kwargs)['action'], 'CONFLICT')
        self.assertEqual(decide([replace(w, ceil=1)], **kwargs)['action'], 'SEARCH')

    def test_preference_actions_and_invariance_under_distractor_scores(self):
        labels = {}
        count = 0
        for row in rows():
            count += 1
            self.assertNotEqual(row['chosen'], row['rejected'])
            key = tuple(row['features'].values())
            self.assertEqual(labels.setdefault(key, row['target']), row['target'])
        self.assertEqual((count, len(labels)), (1500, 25))
        f = [1, 1, 1, 0, 1, 0, 3, 1, 1, 0, 1, 1, 1, 1, 1]
        self.assertEqual(classify(f), 'CERTAIN')
        for i in (7, 10, 11, 12, 13, 14):
            g = f.copy()
            g[i] = 0
            self.assertNotEqual(classify(g), 'CERTAIN')
        with self.assertRaises(Rejected):
            classify([True] + f[1:])


class OwnerProjection(unittest.TestCase):
    def test_no_grant_injected(self):
        raw = request('complete')
        for change in [dict(evidence_law=True), dict(score=100), dict(external_auth=1),
                       dict(floor=3), dict(rivals=[]), dict(evidence_law='unknown')]:
            modified = deepcopy(raw)
            modified['payload']['input'].update(change)
            with self.assertRaises(ValueError):
                gateway.validate_request(modified)

    def test_withdrawal_keeps_original_and_separates_application(self):
        raw = request('withdraw_restore')['payload']['input']
        r = owner.run(raw)
        t = [x['evidence_rank'] for x in r['timeline']]
        self.assertEqual([x['action'] for x in t], ['PREFERRED', 'DEFER', 'DEFER', 'PREFERRED'])
        self.assertEqual(t[0]['plan']['cost'], [2, 2, 2])
        self.assertEqual(t[1]['plan']['missing'], [es.SOURCE_WITNESSES[-1]])
        self.assertEqual([q['witness'] for q in t[1]['plan']['requests']], [es.SOURCE_WITNESSES[-1]])
        self.assertEqual(t[-1]['plan']['requests'], [])
        self.assertFalse(r['evidence_law']['curriculum']['root_pattern_licensed'])
        self.assertEqual(t[-1]['plan']['source_revisions'][es.SOURCE_WITNESSES[-1]], 3)
        self.assertFalse(any(x['can_adopt'] for x in t))
        self.assertFalse(r['sufficiency']['neural_promotion_eligible'])
        self.assertEqual(r['evidence_law']['target'], t[-1])
        for category in ('nodes', 'relations'):
            before, after = r['graph'][category], r['evidence_law'][category]
            self.assertEqual(len(before), len(after))
            for original, rank in zip(before, after):
                self.assertEqual(original['value']['name'], rank['state'])
                for sign in ('positive', 'negative'):
                    self.assertEqual(bool(original[sign+'_supports']), [] in rank[sign]['alternatives'])
        raw.pop('evidence_law')
        old = owner.run(raw)
        self.assertNotIn('evidence_law', old)
        self.assertEqual(old['graph'], r['graph'])

    def test_neural_target_remains_open(self):
        r = owner.run(request('neural_blocked')['payload']['input'])
        self.assertEqual(r['evidence_law']['target']['action'], 'DEFER')
        self.assertEqual(r['completion']['minimum_cardinality'], 5)

    @unittest.skipUnless(os.environ.get('NABT_FDE_GATEWAY_LIVE') == '1', 'requires current compiled snapshot')
    def test_official_gateway_replays_and_rejects_forgery(self):
        req = request('withdraw_restore')
        report = gateway.run(req)
        self.assertTrue(gateway.accept_output(report, expected_request=req)['valid'])
        target = report['execution']['owner_result']['owner_result']['evidence_law']['target']
        self.assertEqual(target['action'], 'PREFERRED')
        target['action'] = 'CERTAIN'
        self.assertFalse(gateway.accept_output(report, expected_request=req)['valid'])


class NegativeControls(unittest.TestCase):
    def test_joint_model_errors_stay_below_the_comparison_gate(self):
        # Four profiles on which both research readers preferred without warrant.
        for bits in ('111010111000000', '110010311000100', '111010111000101', '101010311000101'):
            self.assertEqual(classify([int(x) for x in bits]), 'SEARCH')

    def test_projection_rejects_stale_target(self):
        from nabt.cognitive_fde.fde import receipt_data
        from tools.cognitive_fde.evidence_projection import project
        profile = es.build_profile()
        engine = profile['engine']
        target = profile['target']
        stale = receipt_data(engine.evaluate(profile['nodes'][target]))
        stale['ledger_version'] += 1
        with self.assertRaises(Rejected):
            project(profile, engine.graph_snapshot(), target, stale)
