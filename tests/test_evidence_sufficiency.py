"""Independent source cases, missing-concept plans, and stale-review attacks."""
from copy import deepcopy
from itertools import combinations
import unittest
from unittest.mock import patch

from nabt.errors import NabtError
from nabt.cognitive_fde import evidence_sufficiency as es
from nabt.cognitive_fde.core import EvidenceRef, Ledger, Rejected
from nabt.cognitive_fde.fde import FDEEngine


def submit(profile, identity):
    witness = profile['witnesses'][identity]
    return profile['engine'].ledger.submit(identity, kind='FACT', scope=es.SCOPE,
        source=witness['source'], source_revision=witness['source_revision'], node=witness['node'])


def activate(profile, identities):
    for identity in identities:
        ref = submit(profile, identity)
        if not es.approve_witness(profile, identity, ref.revision):
            raise AssertionError('Expected a real installed witness: ' + identity)


class EvidenceSufficiencyTests(unittest.TestCase):
    def test_fixed_primary_sources_have_short_excerpts_and_distinct_publishers(self):
        sources = es.source_catalog()['sources']
        self.assertEqual(len({row['publisher_group'] for row in sources}), 2)
        self.assertEqual([row['url'].split('/')[2] for row in sources],
                         ['learning.aljazeera.net', 'keeplearning.unrwa.org'])
        self.assertTrue(all(len(row['excerpt'].split()) <= 25 for row in sources))
        self.assertTrue(all(row['claim']['subject_case'] == 'nominative' and
                            row['claim']['predicate_case'] == 'accusative' for row in sources))

    def test_case_swap_and_inna_substitution_do_not_inherit_source_entailment(self):
        for changes in ({'subject_case': 'accusative', 'predicate_case': 'nominative'},
                        {'construction': 'inna'}, {'polarity': 'negative'},
                        {'conditions': []}, {'case_level': 'surface_mark'}):
            result = es.inspect_source('aljazeera.kana', {**deepcopy(es.CLAIM), **changes})
            self.assertTrue(result['provenance_bound'])
            self.assertFalse(result['semantic_entailment_checked'])
            self.assertFalse(result['external_warrant_established'])
            self.assertFalse(result['world_truth_established'])

    def test_source_revision_frame_and_extra_authority_fields_rejected(self):
        for kwargs in ({'source_revision': True}, {'source_revision': 2}, {'frame': 'other'}):
            with self.assertRaises(Rejected):
                es.inspect_source('aljazeera.kana', **kwargs)
        with self.assertRaises(Rejected):
            es.inspect_source('invented-publisher')
        with self.assertRaises(Rejected):
            es.inspect_source('aljazeera.kana', {**es.CLAIM, 'truth': True})

    def test_start_has_no_approved_external_facts(self):
        profile = es.build_profile()
        self.assertFalse(any(row.kind == 'FACT' for row in profile['engine'].ledger.records.values()))
        result = es.sufficiency_snapshot(profile)
        self.assertFalse(result['external_warrant_established'])
        self.assertEqual(result['minimal_completion']['minimum_cardinality'], 4)
        self.assertEqual(set(result['dependency_frontier']), set(es.SOURCE_WITNESSES))

    def test_provenance_alone_does_not_discharge_semantic_mapping(self):
        profile = es.build_profile()
        activate(profile, ['aljazeera.kana:provenance'])
        checked = es.sufficiency_snapshot(profile)['source_checks']['aljazeera.kana']
        self.assertTrue(checked['provenance_bound'])
        self.assertFalse(checked['semantic_entailment_checked'])
        self.assertEqual(es.algebraic_residual(profile)['minimum_cardinality'], 3)

    def test_mapping_alone_does_not_discharge_source_capture(self):
        profile = es.build_profile()
        activate(profile, ['aljazeera.kana:entailment'])
        checked = es.sufficiency_snapshot(profile)['source_checks']['aljazeera.kana']
        self.assertFalse(checked['provenance_bound'])
        self.assertFalse(checked['semantic_entailment_checked'])

    def test_one_publisher_is_not_two_independent_witnesses(self):
        profile = es.build_profile()
        activate(profile, ['aljazeera.kana:provenance', 'aljazeera.kana:entailment'])
        result = es.sufficiency_snapshot(profile)
        self.assertEqual(result['current_publisher_groups'], ['aljazeera-learning'])
        self.assertFalse(result['external_warrant_established'])
        self.assertEqual(result['minimal_completion']['minimum_cardinality'], 2)

    def test_all_16_source_subsets_against_four_independent_requirements(self):
        # This is the policy's independently stated acceptance table: each of
        # two publishers must pass integrity AND meaning, with neither optional.
        for count in range(5):
            for selected in combinations(es.SOURCE_WITNESSES, count):
                profile = es.build_profile()
                activate(profile, selected)
                result = es.sufficiency_snapshot(profile)
                self.assertEqual(result['scoped_sufficiency_established'], count == 4)
                self.assertEqual(result['minimal_completion']['minimum_cardinality'], 4 - count)
                self.assertFalse(result['neural_promotion_eligible'])

    def test_scoped_warrant_certificate_does_not_claim_universal_truth(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        certificate = es.issue_certificate(profile)
        self.assertTrue(es.verify_certificate(profile, certificate))
        self.assertEqual(certificate['claim']['construction'], 'kana_defective')
        self.assertFalse(certificate['world_truth_established'])
        self.assertFalse(certificate['neural_promotion_eligible'])
        for field, value in [('frame', 'other'), ('policy_version', 'caller-policy'),
                             ('world_truth_established', True), ('publisher_groups', ['one'])]:
            self.assertFalse(es.verify_certificate(profile, {**certificate, field: value}))

    def test_withdraw_restore_requires_current_revision_review_and_new_certificate(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        ledger = profile['engine'].ledger
        old = es.issue_certificate(profile)
        identity = 'unrwa.kana:entailment'
        ledger.withdraw(identity)
        self.assertFalse(es.verify_certificate(profile, old))
        self.assertFalse(es.sufficiency_snapshot(profile)['scoped_sufficiency_established'])
        ledger.restore(identity)
        self.assertFalse(ledger.valid(EvidenceRef(identity, 1)))
        self.assertFalse(es.sufficiency_snapshot(profile)['scoped_sufficiency_established'])
        with self.assertRaises(Rejected):
            es.approve_witness(profile, identity, 1)
        self.assertTrue(es.approve_witness(profile, identity, 3))
        self.assertFalse(es.verify_certificate(profile, old))
        new = es.issue_certificate(profile)
        self.assertEqual(new['source_review_revisions'][identity], 3)
        self.assertTrue(es.verify_certificate(profile, new))

    def test_certificate_rejects_equal_python_values_with_wrong_json_types(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        certificate = es.issue_certificate(profile)
        for field in ('world_truth_established', 'neural_promotion_eligible'):
            self.assertFalse(es.verify_certificate(profile, {**certificate, field: 0}))
        bad = deepcopy(certificate)
        bad['source_review_revisions'][es.SOURCE_WITNESSES[0]] = 1.0
        self.assertFalse(es.verify_certificate(profile, bad))
        bad = deepcopy(certificate)
        bad['receipt']['ledger_version'] = float(bad['receipt']['ledger_version'])
        self.assertFalse(es.verify_certificate(profile, bad))
        bad = deepcopy(certificate)
        bad['extra'] = float('nan')
        self.assertFalse(es.verify_certificate(profile, bad))

    def test_snapshot_tamper_blocks_reapproval_and_old_certificate(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        old = es.issue_certificate(profile)
        raw = es._read_source()
        with patch.object(es, '_read_source', return_value=raw + b' '):
            self.assertFalse(es.check_witness(profile, es.SOURCE_WITNESSES[0]))
            self.assertFalse(es.verify_certificate(profile, old))
            with self.assertRaises(NabtError):
                es.sufficiency_snapshot(profile)

    def test_caller_cannot_relabel_a_source_group_or_install_own_claim(self):
        for field, value in [('publisher_group', 'forged-second-publisher'),
                             ('claim', {**es.CLAIM, 'subject_case': 'accusative'}),
                             ('current_admission_available', True)]:
            profile = es.build_profile()
            key = 'neural:training_run' if field == 'current_admission_available' else es.SOURCE_WITNESSES[0]
            profile['witnesses'][key]['source_binding'][field] = value
            self.assertFalse(es.check_witness(profile, key))

    def test_unavailable_neural_requirements_cannot_be_approved(self):
        profile = es.build_profile()
        for obligation in es.NEURAL_OBLIGATIONS:
            identity = 'neural:' + obligation
            ref = submit(profile, identity)
            self.assertFalse(es.check_witness(profile, identity))
            self.assertFalse(es.approve_witness(profile, identity, ref.revision))
            with self.assertRaises(Rejected):
                profile['engine'].ledger.approve(identity, es.FACT_REVIEWER, ref.revision)
        self.assertFalse(es.sufficiency_snapshot(profile)['neural_promotion_eligible'])

    def test_promotion_residual_is_five_unavailable_certificates_after_source_closure(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        snapshot = es.sufficiency_snapshot(profile, 'neural_promotion')
        residual = snapshot['minimal_completion']
        self.assertEqual(residual['minimum_cardinality'], 5)
        self.assertEqual(residual['current_executable_plans'], [])
        needs = residual['residual_dnf']['or'][0]['and']
        self.assertEqual({n['installed_witness_ids'][0] for n in needs},
                         {'neural:' + key for key in es.NEURAL_OBLIGATIONS})
        self.assertEqual(snapshot['dependency_frontier'], ['training_run'])
        self.assertTrue(all(n['availability'] == 'UNAVAILABLE_NEURAL_CERTIFICATE' for n in needs))
        self.assertFalse(residual['minimum_is_global'])

    def test_promotion_planning_graph_is_acyclic_and_scope_precedes_training(self):
        dependencies = {k: v['depends_on'] for k, v in es.NEURAL_OBLIGATIONS.items()}
        completed = {'scoped_sufficiency'}
        while len(completed) < len(dependencies) + 1:
            frontier = {k for k, deps in dependencies.items() if k not in completed and set(deps) <= completed}
            self.assertTrue(frontier)
            completed |= frontier
        self.assertEqual(dependencies['training_run'], ['scoped_sufficiency'])
        self.assertEqual(set(dependencies['deployment_review']), {'calibration', 'withdrawal_monitoring'})

    def test_rule_withdrawal_invalidates_current_warrant(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        old = es.issue_certificate(profile)
        profile['engine'].ledger.withdraw('law:two-publisher-warrant')
        self.assertFalse(es.verify_certificate(profile, old))
        self.assertFalse(es.sufficiency_snapshot(profile)['external_warrant_established'])
        residual = es.algebraic_residual(profile)
        self.assertEqual(residual['minimum_cardinality'], 1)
        self.assertEqual(residual['current_executable_plans'], [])

    def test_unrelated_new_pending_record_makes_certificate_stale(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        old = es.issue_certificate(profile)
        submit(profile, 'neural:training_run')
        self.assertFalse(es.verify_certificate(profile, old))
        self.assertTrue(es.verify_certificate(profile, es.issue_certificate(profile)))

    def test_ledger_event_replay_preserves_scoped_result(self):
        profile = es.build_profile()
        activate(profile, es.SOURCE_WITNESSES)
        ledger = profile['engine'].ledger
        identity = es.SOURCE_WITNESSES[0]
        ledger.withdraw(identity)
        ledger.restore(identity)
        es.approve_witness(profile, identity, 3)
        original = es.issue_certificate(profile)
        replay = Ledger.replay(ledger.policy, ledger.events)
        profile['engine'] = FDEEngine(replay, tuple(profile['engine'].rules.values()))
        self.assertEqual(es.issue_certificate(profile), original)

    def test_unknown_targets_witnesses_and_boolean_review_revisions_rejected(self):
        profile = es.build_profile()
        self.assertFalse(es.check_witness(profile, 'caller-grant'))
        with self.assertRaises(Rejected):
            es.algebraic_residual(profile, 'world_truth')
        with self.assertRaises(Rejected):
            es.approve_witness(profile, es.SOURCE_WITNESSES[0], True)
        with self.assertRaises(Rejected):
            es.issue_certificate(profile)


if __name__ == '__main__':
    unittest.main()
