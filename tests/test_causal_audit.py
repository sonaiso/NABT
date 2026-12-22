"""Independent interventions on the audit boundary and its bounded hypotheses."""
import json
from unittest import TestCase

from tools.grammar_catalog import causal_audit as audit, causal_cases as c, ntp, relational
from tools.grammar_catalog.causal_policy import Goal, Path, Witness, evaluate
from tools.grammar_catalog.fiber116_open import decode
from tools.grammar_catalog.operations import ROOT


def dossier(name, *cuts):
    return audit.analyze(c.TEXTS[name], 'sample', dict(dossier=name, withdraw=list(cuts)))


def status(name, *cuts):
    return {k: v['status'] for k, v in dossier(name, *cuts)['goals'].items()}


class CausalAudit(TestCase):
    def test_dossier_not_in_text(self):
        for name, text in c.TEXTS.items():
            result = audit.analyze(text, 'sample', {})
            self.assertFalse(any(r['grade'] >= 4 for r in result['goals'].values()))
            self.assertIsNone(result['dossier'])
            for item in (result, dossier(name)):
                self.assertEqual(decode(item['tape']), text)
                self.assertEqual(item['status'], 'DEFER')
                self.assertEqual(item['authority'], 'NONE')
                self.assertFalse(item['human_review'])
                for key in ('responsibility', 'empirical_cause', 'action', 'world_truth', 'chosen'):
                    self.assertIsNone(item[key])
                self.assertEqual(json.loads(json.dumps(item)), item)
                for t in item['terms']:
                    a, b = t['utf8_span']
                    self.assertEqual(text.encode()[a:b].decode(), t['surface'])

    def test_lamp_objects_and_coreference(self):
        result = dossier('lamp')
        a, b, d = result['reading_hypotheses']
        self.assertEqual([a['object'], b['subject'], d['implicit_ref']], [3, 7, 7])
        self.assertIsNone(d['subject'])
        self.assertEqual(status('lamp', 'pronoun')['break_clause'], 'DEFER')
        self.assertEqual(status('lamp', 'lamp_excess')['rope_review'], 'PASS')
        self.assertEqual(status('lamp', 'lamp_excess')['lamp_review'], 'DEFER')
        for key in ('other_owner', 'identity', 'cut', 'clear'):
            states = status('lamp', key)
            self.assertEqual((states['rope_review'], states['lamp_review']), ('DEFER', 'DEFER'))
        for key in ('support', 'impact', 'usual', 'intention', 'majalla_indirect'):
            states = status('lamp', key)
            self.assertEqual((states['rope_review'], states['lamp_review']), ('PASS', 'DEFER'))
        self.assertEqual(status('lamp', 'usual')['lamp_mediated'], 'PASS')

    def test_conflict_and_explicit_absence(self):
        for cuts, expected in [((), 'CONFLICT'), (('earlier_photo',), 'PASS'),
                               (('fresh',), 'BLOCKED'), (('fresh', 'earlier_photo'), 'DEFER')]:
            state = status('prior_crack', *cuts)
            self.assertEqual(state['lamp_review'], expected)
            self.assertEqual(state['rope_review'], 'PASS')
        self.assertEqual(status('lamp', 'fresh')['lamp_mediated'], 'DEFER')

    def test_presumption_and_independent_expert(self):
        goal = dossier('device')['goals']['civil_review']
        self.assertEqual(len(goal['supports']), 2)
        self.assertEqual(status('device', 'direct')['presumption'], 'DEFER')
        for key in ('expert', 'direct', 'sa121', 'review'):
            self.assertEqual(status('device', key)['civil_review'], 'PASS')
        for cuts in [('expert', 'direct'), ('expert', 'review'), ('fault',), ('sa120',), ('scope',)]:
            self.assertEqual(status('device', *cuts)['civil_review'], 'DEFER')
        self.assertEqual(status('device', 'control')['supervision_review'], 'DEFER')
        self.assertEqual(status('device', 'control')['civil_review'], 'PASS')
        self.assertNotIn('sa121', dossier('device', 'direct')['goals']['civil_review']['supports'][0])

    def test_conditional_inheritance_and_independent_sensor(self):
        door = dossier('door')
        self.assertEqual(door['masdar']['reference_candidates'][0]['witness_ids'], ['T01.2'])
        self.assertEqual({v['grade'] for v in door['goals'].values()}, set(range(1, 7)))
        for key in ('hinge', 'clearance'):
            state = status('door', key)
            self.assertEqual((state['partition'], state['can_open'], state['observed_opening']),
                             ('PASS', 'DEFER', 'PASS'))
        self.assertEqual(status('door', 'sensor')['can_open'], 'PASS')
        self.assertEqual(status('door', 'sensor')['observed_opening'], 'DEFER')
        self.assertEqual(status('door', 'T01.2')['observed_opening'], 'PASS')
        self.assertEqual(status('door', 'T01.2')['expressed_opening'], 'DEFER')
        self.assertEqual(status('door', 'link')['matched_report'], 'PASS')
        for key in ('T01.2', 'analysis', 'actor_match', 'sensor', 'link', 'duty', 'door_policy'):
            self.assertEqual(status('door', key)['duty_review'], 'DEFER')
        self.assertEqual(status('door')['duty_review'], 'PASS')

    def test_order_does_not_choose(self):
        self.assertEqual([r['tier'] for r in dossier('count')['review_order']], [2, 1])
        self.assertEqual([r['tier'] for r in dossier('count', 'count_cue')['review_order']], [1, 1])
        self.assertEqual(status('rival_cues')['once_in_context'], 'CONFLICT')
        self.assertEqual(status('rival_cues', 'manner_cue')['once_in_context'], 'PASS')
        self.assertEqual(status('count', 'S01.2')['manner'], 'PASS')
        self.assertIsNone(dossier('count', 'S01.2')['chosen'])

    def test_ethics_and_different_norms(self):
        self.assertEqual(status('notice')['ethical_review'], 'PASS')
        for key in ('free', 'received', 'understood', 'opportunity', 'ethics'):
            self.assertEqual(status('notice', key)['ethical_review'], 'DEFER')
        self.assertEqual(status('notice', 'received')['aware'], 'DEFER')
        self.assertEqual(status('necessity')['necessity_review'], 'PASS')
        self.assertEqual(status('necessity', 'no_exit')['necessity_review'], 'DEFER')
        for name in c.TEXTS:
            full = dossier(name)
            norms = [x['name'] for x in full['assumptions'] if x['kind'] == 'norm']
            for goal in full['goals'].values():
                if goal['grade'] == 6:
                    self.assertTrue(all(set(s) & set(norms) for s in goal['supports']))

    def test_figures_passive_negation_and_unseen(self):
        for text, kind in ((c.PASTURE, 'CAUSE_FOR_RESULT'), (c.RAIN, 'RESULT_FOR_CAUSE'),
                           ('فُتِحَ الباب', 'ASSERTED_PASSIVE'), ('لم يُفتح الباب', 'NEGATED_EVENT'),
                           ('الباب قابل للفتح', 'DISPOSITION'), ('الباب مفتوح', 'STATE')):
            result = audit.analyze(text, 'sample', {})
            frame, = result['reading_hypotheses']
            self.assertEqual(frame['kind'], kind)
            self.assertIsNone(frame.get('executor'))
        self.assertEqual(status('commission', 'labor')['figurative_attribution'], 'DEFER')
        self.assertEqual(status('commission', 'order')['attribution'], 'PASS')
        self.assertEqual(audit.analyze('قال إن الباب مفتوح', 'sample', {})['goals'], {})
        query = audit.analyze('أعجبني ما صنعت', 'sample', {})
        self.assertEqual(len(query['morphology_probe']['alternatives']), 3)

    def test_simulation_cannot_promote_or_change_evidence(self):
        for scenario in ('direct', 'confounding', 'omission', 'preemption'):
            record = audit.analyze(c.LAMP, 'sample', dict(dossier='lamp', simulation=scenario))
            self.assertEqual(record['goals'], dossier('lamp')['goals'])
            self.assertFalse(record['simulation_used_as_evidence'])

    def test_forgery_and_wrong_scope(self):
        for options in (None, {'dossier': 'door'}, {'grade': 6}, {'world_truth': True},
                        {'dossier': None}, {'simulation': {}}, {'norm': 'sa121'},
                        {'simulation': 'wild'}, {'withdraw': [True]}, {'withdraw': ['cut']},
                        {'dossier': 'lamp', 'withdraw': ['cut', 'cut']},
                        {'dossier': 'lamp', 'withdraw': ['sa121']}):
            with self.assertRaises(ValueError):
                ntp.request('relations.analyze', dict(text=c.LAMP, causal_audit=options))
        with self.assertRaises(ValueError):
            ntp.request('relations.analyze', dict(text=c.OPEN, causal_audit={}, masdar_matrix={'verb': 1}))
        with self.assertRaises(ValueError):
            ntp.request('relations.analyze', dict(text=c.LAMP+'؟', causal_audit=dict(dossier='lamp')))

    def test_reject_inconsistent_graph(self):
        w = Witness('x', 'x', 'observation', '')
        for g in (Goal('x', 1, (Path(('x',)),)), Goal('y', 4, (Path(('y',)),)),
                  Goal('y', 4, (Path(('x',), ('x',)),)), Goal('y', 6, (Path(('x',)),)),
                  Goal('y', 1, (Path(()),)), Goal('y', 1, (Path(('missing',)),))):
            with self.assertRaises(ValueError):
                evaluate([w], [g])
        with self.assertRaises(ValueError):
            evaluate([Witness('x', 'norm.x', 'observation', '')], [])

    def test_examples_and_owner_separation(self):
        for key in ('door', 'lamp', 'device'):
            req = json.loads((ROOT / ('examples/io_gateway/causal_' + key + '.json')).read_bytes())
            body = req['payload']['input']
            self.assertEqual(req, ntp.request('relations.analyze', body))
            response = relational.analyze(body)
            self.assertEqual(response['owner_failures'], {})
            self.assertFalse(response['world_truth_established'])
            self.assertFalse(response['empirical_causality_established'])
            self.assertEqual(response['causal_audit']['dossier'], key)
