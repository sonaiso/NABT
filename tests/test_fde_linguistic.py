"""Source-grounded linguistic FDE tests; fixed examples, not general Arabic claims."""
from copy import deepcopy
import unittest

from nabt.cognitive_fde.core import Rejected, Stage, Ledger
from nabt.cognitive_fde.fde import FDEEngine
from tools.cognitive_fde.linguistic_profile import (
    build_profile, check_witness, profile_ids, describe_profile,
    algebraic_residual, concept_map,
)

LITERAL='linguistic.asad.literal.v1'
FIGURATIVE='linguistic.asad.figurative.v1'
CONFLICT='linguistic.asad.conflict.v1'
AMBIGUOUS='linguistic.qur.ambiguous.v1'


def submit(profile,key,approve=True):
    witness=profile['witnesses'][key]
    ref=profile['engine'].ledger.submit(key,kind='FACT',scope=witness['node'].scope,
        source=witness['source'],source_revision=witness['source_revision'],node=witness['node'])
    if approve:
        if not check_witness(profile,key): raise AssertionError('Installed source/native checker did not verify '+key)
        profile['engine'].ledger.approve(key,witness['reviewer'],ref.revision)
    return ref


def approve(profile,key,revision):
    if not check_witness(profile,key): raise AssertionError('Fixed witness failed replay')
    return profile['engine'].ledger.approve(key,profile['witnesses'][key]['reviewer'],revision)


def populate(profile,keys=None):
    for key in (tuple(profile['witnesses']) if keys is None else keys): submit(profile,key)


class LinguisticProfileTests(unittest.TestCase):
    def test_profiles_have_licensed_rules_and_no_initial_facts(self):
        self.assertEqual(len(profile_ids()),4)
        for identity in profile_ids():
            p=build_profile(identity)
            self.assertTrue(p['engine'].rules)
            self.assertFalse(any(e.kind=='FACT' for e in p['engine'].ledger.records.values()))
            self.assertTrue(all(p['engine'].rule_ref(r) for r in p['engine'].rules.values()))

    def test_existing_native_owner_really_runs_for_each_profile(self):
        expected={LITERAL:'COMPLETE',FIGURATIVE:'COMPLETE',CONFLICT:'CONFLICT',AMBIGUOUS:'UNKNOWN'}
        for identity,status in expected.items():
            p=build_profile(identity); report=p['metadata']['existing_owner_report']
            self.assertTrue(report['native_checked'],(identity,report['status']))
            self.assertEqual(report['status'],status)
            self.assertFalse(report['world_truth_established'])

    def test_literal_chain_missing_submit_review_withdraw_restore(self):
        p=build_profile(LITERAL);e=p['engine'];target=p['nodes']['literal_use']
        populate(p,['surface','convention','designation'])
        states=[e.evaluate(target).value.name]
        residual=algebraic_residual(p)
        self.assertEqual(residual['minimum_cardinality'],1)
        terms=residual['residual_dnf']['or']
        self.assertEqual(len(terms),1)
        self.assertEqual(terms[0]['and'][0]['installed_witness_ids'],['usage_original'])
        ref=submit(p,'usage_original',False);states.append(e.evaluate(target).value.name)
        approve(p,ref.id,ref.revision);states.append(e.evaluate(target).value.name)
        old=e.evaluate(target);support=old.positive_supports[0]
        e.ledger.withdraw('usage_original');states.append(e.evaluate(target).value.name)
        ref=e.ledger.restore('usage_original');states.append(e.evaluate(target).value.name)
        approve(p,ref.id,ref.revision);states.append(e.evaluate(target).value.name)
        self.assertEqual(states,['N','N','T','N','N','T'])
        self.assertFalse(e.verify_receipt(old))
        self.assertFalse(e.verify_support(target,support))
        replay=FDEEngine(Ledger.replay(e.ledger.policy,e.ledger.events),tuple(e.rules.values()))
        self.assertEqual(e.graph_snapshot(tuple(p['nodes'].values())),replay.graph_snapshot(tuple(p['nodes'].values())))

    def test_all_four_stages_really_derive(self):
        p=build_profile(LITERAL);populate(p)
        for key in ('conceived:asad_animal','bound:asad_animal','interpreted:asad_animal','judgment:asad_animal'):
            self.assertEqual(p['engine'].evaluate(p['nodes'][key]).value.name,'T')
        active={p['nodes'][key].stage for key in p['nodes'] if p['engine'].evaluate(p['nodes'][key]).value.t}
        self.assertTrue({Stage.CONCEPTION,Stage.LINKING,Stage.INTERPRETATION,Stage.JUDGMENT}<=active)

    def test_figurative_use_requires_relation_and_explicit_exclusion(self):
        p=build_profile(FIGURATIVE);e=p['engine'];t=p['nodes']['figurative_use']
        populate(p,['surface','convention','designation','usage_other'])
        self.assertEqual(e.evaluate(t).value.name,'N')
        names={n.node.atom.predicate for plan in e.missing_sets(t) for n in plan if n.node}
        self.assertEqual(names,{'figurative_relation_attested','declared_use'})
        submit(p,'relation');self.assertEqual(e.evaluate(t).value.name,'N')
        submit(p,'exclusion_original');self.assertEqual(e.evaluate(t).value.name,'T')
        self.assertEqual(e.evaluate(p['nodes']['literal_use']).value.name,'F')
        self.assertTrue(check_witness(p,'exclusion_original'))
        binding=p['witnesses']['exclusion_original']['source_binding']
        self.assertIs(binding['premise']['positive'],False)

    def test_conflicting_explicit_clause_preserves_both_signs(self):
        p=build_profile(CONFLICT);populate(p);e=p['engine'];target=p['nodes']['literal_use']
        self.assertEqual(e.evaluate(target).value.name,'B')
        self.assertTrue(e.evaluate(target).positive_supports)
        self.assertTrue(e.evaluate(target).negative_supports)
        e.ledger.withdraw('exclusion_original');self.assertEqual(e.evaluate(target).value.name,'T')
        ref=e.ledger.restore('exclusion_original');self.assertEqual(e.evaluate(target).value.name,'T')
        approve(p,ref.id,ref.revision);self.assertEqual(e.evaluate(target).value.name,'B')
        e.ledger.withdraw('usage_original');self.assertEqual(e.evaluate(target).value.name,'F')

    def test_bare_polysemy_has_two_unresolved_residual_alternatives(self):
        p=build_profile(AMBIGUOUS);populate(p);e=p['engine'];target=p['nodes'][p['target']]
        self.assertEqual(e.evaluate(target).value.name,'N')
        plan=algebraic_residual(p)
        alternatives=plan['residual_dnf']['or']
        self.assertEqual(len(alternatives),2)
        self.assertEqual({a['and'][0]['node']['args'][-1] for a in alternatives},{'qur_tuhr','qur_hayd'})
        self.assertTrue(all(len(a['and'])==1 for a in alternatives))
        self.assertTrue(all(a['and'][0]['availability']=='EXTERNAL_WITNESS_REQUIRED' for a in alternatives))
        self.assertEqual(set(p['witnesses']),{'surface','convention','designation_tuhr','designation_hayd'})
        self.assertEqual({r['sense_id'] for r in p['metadata']['candidate_senses']},{'qur_tuhr','qur_hayd'})

    def test_missing_convention_not_silently_inferred(self):
        p=build_profile(LITERAL);populate(p,['surface','designation','usage_original'])
        self.assertEqual(p['engine'].evaluate(p['nodes']['literal_use']).value.name,'N')
        missing=p['engine'].missing_sets(p['nodes']['literal_use'])
        self.assertEqual({n.node for group in missing for n in group},{p['nodes']['convention']})

    def test_source_span_tampering_is_rejected(self):
        p=build_profile(LITERAL)
        p['witnesses']['usage_original']['source_binding']['premise']['sense_span']['start_byte']+=1
        self.assertFalse(check_witness(p,'usage_original'))

    def test_cross_occurrence_witness_is_rejected(self):
        p=build_profile(LITERAL);other=build_profile(FIGURATIVE)
        p['witnesses']['usage_original']=deepcopy(other['witnesses']['usage_other'])
        self.assertFalse(check_witness(p,'usage_original'))

    def test_no_world_truth_or_actual_mental_intent_bridge(self):
        for identity in (LITERAL,FIGURATIVE,CONFLICT):
            p=build_profile(identity);populate(p)
            for target in ('world_truth','speaker_intent'):
                self.assertEqual(p['engine'].evaluate(p['nodes'][target]).value.name,'N')
                self.assertEqual({n.kind for group in p['engine'].missing_sets(p['nodes'][target]) for n in group},{'MODEL_GAP'})
            self.assertFalse(p['metadata']['truth_boundaries']['world_truth_established'])

    def test_concept_map_matches_actual_node_and_rule_identifiers(self):
        p=build_profile(LITERAL);populate(p);m=concept_map(p)
        self.assertEqual({r['id'] for r in m['relations']},set(p['engine'].rules))
        self.assertEqual({r['id'] for r in m['nodes']},set(p['nodes']))
        self.assertEqual({r['id'] for r in m['nodes'] if r['open_bridge']},{'world_truth','speaker_intent'})
        self.assertIn('shakhsiyya3_linguistic_truth_selected::p425',m['source_passage_ids'])
        self.assertFalse(m['world_truth_established'])

    def test_source_inventory_subquotes_are_bound(self):
        p=build_profile(LITERAL)
        source=p['witnesses']['designation']['source_binding']['record']
        self.assertEqual(source['designation_id'],'asad_animal')
        self.assertEqual(source['evidence'][0]['sha256'],'c28049a67d8f02fd798cdfb3a2e589bb0ad6c0232f789a82aa1f17c989d19bd0')
        self.assertTrue(check_witness(p,'designation'))

    def test_no_direct_derived_truth_injection(self):
        p=build_profile(LITERAL)
        with self.assertRaises(Rejected):
            p['engine'].ledger.submit('fabricated',kind='FACT',scope=p['nodes']['literal_use'].scope,
                source='caller',source_revision=1,node=p['nodes']['literal_use'])
        with self.assertRaises(Rejected): build_profile('caller-defined-profile')


if __name__=='__main__': unittest.main()
