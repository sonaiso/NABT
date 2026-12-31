"""Independent examples and boundary oracles for the three-layer framework."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest

from nabt.alphabet import MAX_SOURCE_BYTES
from nabt.errors import NabtError
from nabt.cognitive_fde import framework_contract as contract
from nabt.cognitive_fde import framework_profile
from nabt.cognitive_fde.core import EvidenceRef
from nabt.cognitive_fde.fde import T, F, N, B


PROFILE = 'framework.binary-to-concept.v1'
CLOSED_ID = 'framework.demo.closed-pair.v1'
CLOSED_SOURCE = 'framework:authored-closed-pair:v1'
CLOSED_SHA = sha256(b'alpha|beta').hexdigest()


def candidate(identity, value=T, **overrides):
    constraints = {'compat': value, 'condition': T, 'no_preventer': T, 'time': T, 'evidence': T}
    constraints.update(overrides)
    return {'id': identity, 'constraints': constraints}


class BinaryCarrierContract(unittest.TestCase):
    def test_exact_utf8_scalar_and_segment_spans_roundtrip(self):
        raw = 'كَتَبَ\nبِ'.encode('utf-8')
        result = contract.phi(raw, source_id='independent:marked-example')
        self.assertEqual(result['status'], 'CARRIER_IDENTITY_VERIFIED')
        self.assertEqual(result['source']['raw_text'], 'كَتَبَ\nبِ')
        self.assertEqual(result['source']['raw_hex'], raw.hex())
        self.assertEqual(result['source']['sha256'], sha256(raw).hexdigest())
        self.assertEqual(result['source']['byte_length'], 17)
        expected = [(0, 2), (2, 4), (4, 6), (6, 8), (8, 10), (10, 12),
                    (12, 13), (13, 15), (15, 17)]
        self.assertEqual([(s['start_byte'], s['end_byte']) for s in result['scalars']], expected)
        self.assertEqual([(s['kind'], s['span']['start_byte'], s['span']['end_byte'])
                          for s in result['segments']],
                         [('WORD', 0, 12), ('BOUNDARY', 12, 13), ('WORD', 13, 17)])
        self.assertEqual(b''.join(bytes.fromhex(s['raw_hex']) for s in result['scalars']), raw)
        self.assertEqual(b''.join(bytes.fromhex(s['span']['raw_hex']) for s in result['segments']), raw)
        for span in result['scalars']:
            self.assertEqual(raw[span['start_byte']:span['end_byte']], span['raw_text'].encode('utf-8'))

    def test_fully_marked_a116_has_known_cells_but_no_lexical_root(self):
        result = contract.phi('كَتَبَ\nبِ'.encode(), source_id='independent:marked-example')
        self.assertEqual([c['cells'] for c in result['candidates']], [[84, 8, 4], [6]])
        for row in result['candidates']:
            self.assertEqual(row['status'], 'A116_EXACT')
            self.assertEqual(row['alphabet_id'], 'nabt.a116.v1')
            self.assertIs(row['roundtrip_verified'], True)
            self.assertIsNone(row['root'])
            self.assertIsNone(row['morphology'])
            self.assertIsNone(row['inflection'])
            self.assertEqual({r['kind'] for r in row['semantic_residuals']}, {
                'LEXICAL_ROOT_BRIDGE_REQUIRED', 'MORPHOLOGICAL_BRIDGE_REQUIRED',
                'INFLECTION_CONTEXT_BRIDGE_REQUIRED'})
        self.assertIs(result['root_inferred_from_bits'], False)
        self.assertIs(result['semantic_completion_established'], False)
        self.assertIs(result['neural_model_executed'], False)

    def test_unvocalized_input_defers_without_guessed_states(self):
        result = contract.phi('كتب'.encode(), source_id='independent:unmarked')
        self.assertEqual(result['status'], 'DEFER')
        row = result['candidates'][0]
        self.assertEqual(row['span']['raw_text'], 'كتب')
        self.assertEqual(row['error']['code'], 'MISSING_VOCALIZATION')
        self.assertIsNone(row['cells'])
        self.assertIsNone(row['packed_hex'])
        self.assertIsNone(row['number'])
        self.assertIsNone(row['root'])
        self.assertEqual([(n['kind'], n['carrier']) for n in result['carrier_requirements']], [
            ('EXPLICIT_VOCALIZATION_REQUIRED', 'ك'),
            ('EXPLICIT_VOCALIZATION_REQUIRED', 'ت'),
            ('EXPLICIT_VOCALIZATION_REQUIRED', 'ب')])

    def test_unsupported_spelling_is_retained_and_not_normalized(self):
        raw_a = 'أَ'.encode(); raw_b = 'أَ'.encode()
        a = contract.phi(raw_a, source_id='independent:precomposed')
        b = contract.phi(raw_b, source_id='independent:decomposed')
        for raw, result in ((raw_a, a), (raw_b, b)):
            self.assertEqual(result['status'], 'DEFER')
            self.assertEqual(result['source']['raw_hex'], raw.hex())
            self.assertIsNone(result['candidates'][0]['cells'])
            self.assertEqual(result['candidates'][0]['error']['code'], 'UNSUPPORTED_ORTHOGRAPHY')
        self.assertNotEqual(a['source']['sha256'], b['source']['sha256'])
        self.assertTrue(any(n['kind'] == 'ORTHOGRAPHIC_OR_CARRIER_BRIDGE_REQUIRED'
                            for n in a['carrier_requirements']))

    def test_malformed_utf8_and_wrong_raw_type_reject(self):
        for raw in (b'\xff', b'\xc0\xaf', b'\xed\xa0\x80', b'\xd9'):
            with self.subTest(raw=raw), self.assertRaises(NabtError) as context:
                contract.phi(raw, source_id='independent:invalid')
            self.assertEqual(context.exception.code, 'INVALID_UTF8')
        for raw in ('كَتَبَ', bytearray(b'a'), memoryview(b'a')):
            with self.subTest(raw=type(raw)), self.assertRaises(NabtError) as context:
                contract.phi(raw, source_id='independent:invalid')
            self.assertEqual(context.exception.code, 'INVALID_BYTES')

    def test_conflicting_marks_are_rejected_not_repaired(self):
        result = contract.phi('بَُ'.encode(), source_id='independent:conflicting-marks')
        self.assertEqual(result['status'], 'REJECT')
        self.assertEqual(result['candidates'][0]['error']['code'], 'CONFLICTING_MARKS')
        self.assertIsNone(result['candidates'][0]['cells'])

    def test_empty_source_and_resource_exhaustion_are_distinct(self):
        for raw in (b'', b' \n\t'):
            with self.subTest(raw=raw):
                result = contract.phi(raw, source_id='independent:empty')
                self.assertEqual(result['status'], 'DEFER')
                self.assertEqual(result['candidates'], [])
                self.assertEqual(result['carrier_requirements'], [{'kind': 'NONEMPTY_WORD_SOURCE_REQUIRED'}])
        with self.assertRaises(NabtError) as context:
            contract.phi(b'a' * (MAX_SOURCE_BYTES + 1), source_id='independent:limit')
        self.assertEqual(context.exception.code, 'RESOURCE_LIMIT')
        self.assertEqual(context.exception.status, 'DEFER')


class FourValuedHardMask(unittest.TestCase):
    def test_four_values_have_independent_admission_outcomes(self):
        result = contract.hard_mask([0, 100, 200, 300], [
            candidate('proved', T), candidate('refuted', F),
            candidate('unknown', N), candidate('conflicted', B)])
        self.assertEqual([(r['id'], r['fde'], r['state'], r['probability']) for r in result['candidates']], [
            ('proved', 'T', 'ADMITTED', 1.0), ('refuted', 'F', 'REJECTED', 0.0),
            ('unknown', 'N', 'DEFERRED', 0.0), ('conflicted', 'B', 'CONFLICT', 0.0)])
        self.assertEqual(result['admitted'], ['proved'])
        self.assertEqual(result['rejected'], ['refuted'])
        self.assertEqual(result['deferred'], ['unknown'])
        self.assertEqual(result['conflicting'], ['conflicted'])
        self.assertIs(result['score_is_proof'], False)
        self.assertIs(result['neural_model_executed'], False)
        self.assertIs(result['weights_updated'], False)

    def test_every_required_guard_must_be_supported(self):
        for key in ('compat', 'condition', 'no_preventer', 'time', 'evidence'):
            for value, expected in ((N, 'DEFERRED'), (F, 'REJECTED'), (B, 'CONFLICT')):
                with self.subTest(key=key, value=value.name):
                    result = contract.hard_mask([10], [candidate('x', **{key: value})])
                    self.assertEqual(result['admitted'], [])
                    self.assertEqual(result['candidates'][0]['state'], expected)
                    self.assertEqual(result['candidates'][0]['probability'], 0.0)

    def test_explicit_negative_preventer_evidence_is_required(self):
        self.assertEqual(contract.absence_of_preventer(N), N)
        self.assertEqual(contract.absence_of_preventer(T), F)
        self.assertEqual(contract.absence_of_preventer(F), T)
        self.assertEqual(contract.absence_of_preventer(B), B)
        unknown = candidate('x', no_preventer=contract.absence_of_preventer(N))
        absent = candidate('x', no_preventer=contract.absence_of_preventer(F))
        self.assertEqual(contract.hard_mask([999], [unknown])['admitted'], [])
        self.assertEqual(contract.hard_mask([-999], [absent])['admitted'], ['x'])

    def test_all_masked_and_empty_lists_produce_finite_zero_probabilities(self):
        for candidates, expected in (([], 'DEFER'),
                                     ([candidate('f', F), candidate('n', N)], 'DEFER'),
                                     ([candidate('b', B)], 'CONFLICT')):
            with self.subTest(expected=expected, size=len(candidates)):
                result = contract.hard_mask([1000] * len(candidates), candidates)
                self.assertEqual(result['status'], expected)
                self.assertEqual(result['admitted'], [])
                self.assertTrue(all(r['probability'] == 0.0 for r in result['candidates']))
                json.dumps(result, allow_nan=False)

    def test_equal_admitted_scores_split_mass_but_never_prove_uniqueness(self):
        result = contract.hard_mask([5, 5, 1000], [candidate('a'), candidate('b'), candidate('c', N)])
        self.assertEqual([r['probability'] for r in result['candidates']], [0.5, 0.5, 0.0])
        self.assertEqual(result['ranked_admitted'], ['a', 'b'])
        extreme = contract.hard_mask([1e308, -1e308], [candidate('a'), candidate('b')])
        self.assertEqual([r['probability'] for r in extreme['candidates']], [1.0, 0.0])
        self.assertEqual(extreme['admitted'], ['a', 'b'])
        json.dumps(extreme, allow_nan=False)

    def test_numeric_values_must_be_finite_and_cannot_be_booleans(self):
        for value in (True, False, float('nan'), float('inf'), -float('inf'), '1', 10 ** 1000):
            with self.subTest(value=repr(value)[:40]), self.assertRaises(NabtError) as context:
                contract.hard_mask([value], [candidate('a')])
            self.assertEqual(context.exception.code, 'INVALID_LOGIT')

    def test_constraints_have_exact_keys_and_typed_fde_values(self):
        for key in ('compat', 'condition', 'no_preventer', 'time', 'evidence'):
            bad = candidate('a'); del bad['constraints'][key]
            with self.subTest(missing=key), self.assertRaises(NabtError):
                contract.hard_mask([0], [bad])
        bad = candidate('a'); bad['constraints']['caller_approved'] = T
        with self.assertRaises(NabtError): contract.hard_mask([0], [bad])
        for value in (True, 'T', {'t': True, 'f': False}, (True, False)):
            with self.subTest(value=value), self.assertRaises(NabtError):
                contract.hard_mask([0], [candidate('a', evidence=value)])
        for extra in ({'approved': True}, {'proof_status': 'VERIFIED'}, {'probability': 1.0}):
            with self.subTest(extra=extra), self.assertRaises(NabtError):
                contract.hard_mask([0], [{**candidate('a'), **extra}])

    def test_ids_shapes_and_resource_limits_are_enforced(self):
        for scores, candidates in (([], [candidate('a')]), ([1, 2], [candidate('a')]),
                                    ([1, 2], [candidate('a'), candidate('a')]),
                                    ([1], [candidate('')])):
            with self.subTest(scores=scores), self.assertRaises(NabtError):
                contract.hard_mask(scores, candidates)
        with self.assertRaises(NabtError) as context:
            contract.hard_mask([0] * (contract.MAX_CANDIDATES + 1),
                               [candidate(str(i)) for i in range(contract.MAX_CANDIDATES + 1)])
        self.assertEqual(context.exception.code, 'RESOURCE_LIMIT')

    def test_masking_retains_input_constraints_without_mutating_them(self):
        values = [candidate('a', B, condition=N), candidate('b', T)]
        before = deepcopy(values)
        result = contract.hard_mask([9, 0], values)
        self.assertEqual(values, before)
        self.assertEqual([r['id'] for r in result['candidates']], ['a', 'b'])
        # B ∧ N is F in FDE; both original guard valuations remain inspectable.
        self.assertEqual(result['candidates'][0]['fde'], 'F')
        self.assertEqual(result['candidates'][0]['constraints']['compat']['name'], 'B')
        self.assertEqual(result['candidates'][0]['constraints']['condition']['name'], 'N')


class CandidateSpaceCompleteness(unittest.TestCase):
    def decide(self, scores, candidates, **overrides):
        params = {'source_id': CLOSED_SOURCE, 'source_sha256': CLOSED_SHA,
                  'completeness_id': CLOSED_ID}
        params.update(overrides)
        return contract.adjudicate_candidates(scores, candidates, **params)

    def test_closed_pair_has_conditional_unique_result_with_one_explicit_rejection(self):
        result = self.decide([-1000, 1000], [candidate('alpha', T), candidate('beta', F)])
        self.assertEqual(result['status'], 'VERIFIED_UNIQUE')
        self.assertEqual(result['unique_among_admitted'], 'alpha')
        self.assertEqual(result['mask']['rejected'], ['beta'])
        self.assertEqual(result['unresolved_alternatives'], [])
        self.assertIs(result['candidate_space_complete'], True)
        self.assertIs(result['conditional_on_supplied_constraints'], True)
        self.assertIs(result['completeness_establishes_guard_truth'], False)
        self.assertIs(result['scores_establish_uniqueness'], False)
        self.assertIs(result['general_arabic_verified'], False)
        self.assertIs(result['world_truth_established'], False)

    def test_larger_score_never_resolves_multiple_supported_candidates(self):
        result = self.decide([1000, -1000], [candidate('alpha'), candidate('beta')])
        self.assertEqual(result['status'], 'AMBIGUOUS')
        self.assertIsNone(result['unique_among_admitted'])
        self.assertEqual(result['mask']['admitted'], ['alpha', 'beta'])
        self.assertEqual(result['mask']['candidates'][1]['probability'], 0.0)

    def test_singleton_supported_with_pending_or_conflict_is_not_verified_unique(self):
        for alternative in (N, B):
            with self.subTest(alternative=alternative.name):
                result = self.decide([1000, -1000], [candidate('alpha'), candidate('beta', alternative)])
                self.assertEqual(result['status'], 'CONDITIONAL_UNIQUE')
                self.assertEqual(result['unresolved_alternatives'], ['beta'])
                self.assertIn('UNRESOLVED_ALTERNATIVES_REQUIRE_EVIDENCE', result['open_requirements'])

    def test_missing_closure_leaves_a_named_open_requirement(self):
        result = self.decide([0, 1], [candidate('alpha'), candidate('beta', F)], completeness_id=None)
        self.assertEqual(result['status'], 'CONDITIONAL_UNIQUE')
        self.assertIs(result['candidate_space_complete'], False)
        self.assertIsNone(result['candidate_space_certificate'])
        self.assertIn('SOURCE_BOUND_CANDIDATE_SPACE_COMPLETENESS_REQUIRED', result['open_requirements'])

    def test_completeness_cannot_cross_source_or_candidate_coverage(self):
        values = [candidate('alpha'), candidate('beta', F)]
        for fields in ({'source_id': 'another-source'}, {'source_sha256': '0' * 64}):
            with self.subTest(fields=fields), self.assertRaises(NabtError) as context:
                self.decide([0, 0], values, **fields)
            self.assertEqual(context.exception.code, 'COMPLETENESS_BINDING_MISMATCH')
        for candidates in ([candidate('alpha')], [candidate('alpha'), candidate('gamma', F)],
                           values + [candidate('gamma', F)]):
            with self.subTest(candidates=[c['id'] for c in candidates]), self.assertRaises(NabtError) as context:
                self.decide([0] * len(candidates), candidates)
            self.assertEqual(context.exception.code, 'COMPLETENESS_BINDING_MISMATCH')

    def test_no_caller_boolean_or_fabricated_certificate_is_authority(self):
        for identity in (True, {'complete': True}, 'caller-certified'):
            with self.subTest(identity=identity), self.assertRaises(NabtError):
                self.decide([0, 0], [candidate('alpha'), candidate('beta', F)], completeness_id=identity)
        record = contract.completeness_record(CLOSED_ID)
        self.assertEqual(record['candidate_ids'], ['alpha', 'beta'])
        self.assertEqual(record['source_sha256'], CLOSED_SHA)
        self.assertIs(record['general_lexical_completeness'], False)
        record['candidate_ids'].append('caller')
        self.assertEqual(contract.completeness_record(CLOSED_ID)['candidate_ids'], ['alpha', 'beta'])

    def test_no_admitted_candidates_do_not_become_a_unique_answer(self):
        for values, expected in (((F, N), 'DEFER'), ((F, B), 'CONFLICT'), ((F, F), 'DEFER')):
            with self.subTest(values=[v.name for v in values]):
                result = self.decide([100, 200], [candidate('alpha', values[0]), candidate('beta', values[1])])
                self.assertEqual(result['status'], expected)
                self.assertIsNone(result['unique_among_admitted'])
                json.dumps(result, allow_nan=False)


def submit_observation(profile, identity):
    witness = profile['witnesses'][identity]
    if not framework_profile.check_witness(profile, identity):
        raise AssertionError('Fixed observation did not replay: ' + identity)
    reference = profile['engine'].ledger.submit(
        identity, kind='FACT', scope=witness['node'].scope, source=witness['source'],
        source_revision=witness['source_revision'], node=witness['node'])
    profile['engine'].ledger.approve(identity, witness['reviewer'], reference.revision)
    return reference


class FrameworkProfile(unittest.TestCase):
    def test_only_two_fixed_observations_exist_and_none_is_preapproved(self):
        self.assertEqual(framework_profile.profile_ids(), (PROFILE,))
        p = framework_profile.build_profile(PROFILE)
        self.assertEqual(p['target'], 'end_to_end_general')
        self.assertEqual(set(p['witnesses']), {'identity_observation', 'masking_observation'})
        self.assertFalse(any(r.kind == 'FACT' for r in p['engine'].ledger.records.values()))
        self.assertTrue(all(p['engine'].rule_ref(r) for r in p['engine'].rules.values()))

    def test_bounded_observations_reach_judgment_without_closing_general_bridges(self):
        p = framework_profile.build_profile(PROFILE)
        for key in ('identity_observation', 'masking_observation'): submit_observation(p, key)
        for target, values in (
            ('identity_contract', ('T', 'T', 'T', 'T')),
            ('masking_contract', ('T', 'T', 'T', 'T')),
            ('general_binary_to_root', ('T', 'N', 'N', 'N')),
            ('full_neural_bridge', ('T', 'N', 'N', 'N')),
            ('end_to_end_general', ('T', 'N', 'N', 'N')),
        ):
            keys = ('conceived:' + target, 'linked:' + target, 'interpreted:' + target, target)
            self.assertEqual(tuple(p['engine'].evaluate(p['nodes'][key]).value.name for key in keys), values, target)

    def test_general_targets_have_no_incoming_bridge_or_executable_completion(self):
        p = framework_profile.build_profile(PROFILE)
        for key in p['witnesses']: submit_observation(p, key)
        expected = {'general_binary_to_root': 'LEXICAL_ROOT_BRIDGE_UNSPECIFIED',
                    'full_neural_bridge': 'TRAINED_MODEL_AND_CONSTRAINT_INTEGRATION_UNESTABLISHED',
                    'end_to_end_general': 'GENERAL_CARRIER_SEMANTIC_COMPOSITION_CONTRACT_UNSPECIFIED'}
        for target, gap in expected.items():
            link = p['nodes']['linked:' + target]
            self.assertFalse(any(r.output in (link, link.opposite()) for r in p['engine'].rules.values()))
            report = framework_profile.algebraic_residual(p, target)
            self.assertEqual(report['status'], 'N')
            self.assertEqual(report['first_generating_gap'], gap)
            self.assertIsNone(report['minimum_cardinality'])
            self.assertEqual(report['completion']['executable_inclusion_minimal'], [])
            needs = [need for term in report['residual_dnf']['or'] for need in term['and']]
            self.assertEqual({n['kind'] for n in needs}, {'MODEL_GAP'})
            self.assertEqual({n['availability'] for n in needs}, {'NON_EXECUTABLE_MODEL_GAP'})

    def test_contract_supports_depend_on_their_own_observation(self):
        p = framework_profile.build_profile(PROFILE)
        for key in p['witnesses']: submit_observation(p, key)
        engine = p['engine']
        for target, witness in (('identity_contract', 'identity_observation'),
                                ('masking_contract', 'masking_observation')):
            supports = engine.evaluate(p['nodes'][target]).positive_supports
            facts = {frozenset(ref.id for ref in support if engine.ledger.records[ref.id].kind == 'FACT')
                     for support in supports}
            self.assertEqual(facts, {frozenset((witness,))})
        old = engine.evaluate(p['nodes']['identity_contract'])
        engine.ledger.withdraw('identity_observation')
        self.assertEqual(engine.evaluate(p['nodes']['identity_contract']).value.name, 'N')
        self.assertEqual(engine.evaluate(p['nodes']['masking_contract']).value.name, 'T')
        restored = engine.ledger.restore('identity_observation')
        self.assertEqual(engine.evaluate(p['nodes']['identity_contract']).value.name, 'N')
        self.assertTrue(framework_profile.check_witness(p, 'identity_observation'))
        engine.ledger.approve('identity_observation', p['witnesses']['identity_observation']['reviewer'], restored.revision)
        self.assertEqual(engine.evaluate(p['nodes']['identity_contract']).value.name, 'T')
        self.assertFalse(engine.verify_receipt(old))
        self.assertFalse(engine.ledger.valid(EvidenceRef('identity_observation', 1)))

    def test_observation_identity_or_general_coverage_claim_cannot_be_rewritten(self):
        for key in ('identity_observation', 'masking_observation'):
            with self.subTest(key=key):
                p = framework_profile.build_profile(PROFILE)
                self.assertTrue(framework_profile.check_witness(p, key))
                p['witnesses'][key]['source_binding']['general_coverage_claim'] = True
                self.assertFalse(framework_profile.check_witness(p, key))
        p = framework_profile.build_profile(PROFILE)
        p['witnesses']['identity_observation']['source_binding']['observation']['marked']['source']['raw_hex'] = '00'
        self.assertFalse(framework_profile.check_witness(p, 'identity_observation'))

    def test_no_neural_training_general_arabic_or_world_truth_is_claimed(self):
        p = framework_profile.build_profile(PROFILE)
        self.assertEqual(p['metadata']['guard_schema'], ['compat', 'condition', 'evidence', 'no_preventer', 'time'])
        self.assertEqual(p['metadata']['evidence_guard_kind'], 'FDE_ADEQUACY_PROPOSITION_NOT_SCALAR_K')
        for key in ('root_encoded_in_unicode_bits', 'trained_model_executed', 'weights_updated',
                    'general_arabic_verified', 'world_truth_established'):
            self.assertIs(p['metadata']['truth_boundaries'][key], False)
        graph = framework_profile.concept_map(p)
        self.assertEqual({r['id'] for r in graph['relations']}, set(p['engine'].rules))
        self.assertEqual({n['id'] for n in graph['nodes'] if n['open_bridge']}, {
            'linked:general_binary_to_root', 'linked:full_neural_bridge', 'linked:end_to_end_general'})
        self.assertIs(graph['neural_model_executed'], False)
        self.assertIs(graph['world_truth_established'], False)


if __name__ == '__main__':
    unittest.main()
