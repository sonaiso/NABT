"""Independent scope and lifecycle checks for the sealed v0.3 method audit.

Expected conclusions and support sets are stated here as the audit contract;
the tests do not reimplement the engine's recurrence or claim a runtime proof.
"""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from tools.cognitive_fde import owner, method_profile
from nabt.cognitive_fde.core import EvidenceRef, Ledger, Rejected, Stage
from nabt.cognitive_fde.fde import FDEEngine, Ref


PROFILE = 'method.nabt-fde.v0_3.audit.v1'
WITNESSES = (
    'audit_scope', 'kernel_catalogue', 'kernel_source_binding',
    'fde_77_tests', 'gateway_replay', 'release_run_failure',
)
OBLIGATIONS = (
    'runtime_contract', 'provenance_callbacks_refinement',
    'minimal_gap_refinement', 'graph_assembly_refinement',
    'ledger_lifecycle_refinement', 'ntp_transport_refinement',
    'composition_coverage_theorem',
)
KERNEL_FACTS = frozenset(('audit_scope', 'kernel_catalogue', 'kernel_source_binding'))
OBSERVATION_FACTS = frozenset(('audit_scope', 'fde_77_tests', 'gateway_replay'))
FAILURE_FACTS = frozenset(('audit_scope', 'release_run_failure'))


def submit(profile, identity, approve=True):
    witness = profile['witnesses'][identity]
    ref = profile['engine'].ledger.submit(
        identity, kind='FACT', scope=witness['node'].scope,
        source=witness['source'], source_revision=witness['source_revision'],
        node=witness['node'])
    if approve:
        review(profile, identity, ref.revision)
    return ref


def review(profile, identity, revision):
    if not method_profile.check_witness(profile, identity):
        raise AssertionError('Sealed source verification failed: ' + identity)
    return profile['engine'].ledger.approve(
        identity, profile['witnesses'][identity]['reviewer'], revision)


def populate(profile, identities=WITNESSES):
    for identity in identities:
        submit(profile, identity)


def fact_supports(profile, target, positive=True):
    engine = profile['engine']
    receipt = engine.evaluate(profile['nodes'][target])
    family = receipt.positive_supports if positive else receipt.negative_supports
    return {
        frozenset(ref.id for ref in support if engine.ledger.records[ref.id].kind == 'FACT')
        for support in family
    }


def request(initial=(), events=(), target='full_runtime_refinement'):
    return {'schema': owner.SCHEMA, 'profile': PROFILE, 'initial': list(initial),
            'events': list(events), 'target': target}


class MethodAuditSemantics(unittest.TestCase):
    def test_fixed_profile_starts_with_licenses_and_without_asserted_facts(self):
        self.assertEqual(method_profile.profile_ids(), (PROFILE,))
        p = method_profile.build_profile(PROFILE)
        self.assertEqual(set(p['witnesses']), set(WITNESSES))
        self.assertEqual(p['target'], 'full_runtime_refinement')
        self.assertFalse(any(r.kind == 'FACT' for r in p['engine'].ledger.records.values()))
        self.assertTrue(p['engine'].rules)
        self.assertTrue(all(p['engine'].rule_ref(r) for r in p['engine'].rules.values()))
        for key in ('kernel_refinement', 'bounded_observation', 'release_run_success',
                    'full_runtime_refinement', 'declared_workplan_complete'):
            self.assertEqual(p['engine'].evaluate(p['nodes'][key]).value.name, 'N', key)

    def test_exact_positive_and_negative_support_contracts(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        expected = {'kernel_refinement': 'T', 'bounded_observation': 'T',
                    'release_run_success': 'F', 'full_runtime_refinement': 'N',
                    'declared_workplan_complete': 'N'}
        for target, value in expected.items():
            self.assertEqual(p['engine'].evaluate(p['nodes'][target]).value.name, value, target)
        self.assertEqual(fact_supports(p, 'kernel_refinement'), {KERNEL_FACTS})
        self.assertEqual(fact_supports(p, 'bounded_observation'), {OBSERVATION_FACTS})
        self.assertEqual(fact_supports(p, 'release_run_success', False), {FAILURE_FACTS})
        self.assertEqual(fact_supports(p, 'release_run_success'), set())

    def test_stage_values_preserve_the_original_claim_scope(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        for target, expected in (
            ('kernel_refinement', ('T', 'T', 'T', 'T')),
            ('bounded_observation', ('T', 'T', 'T', 'T')),
            ('release_run_success', ('F', 'F', 'F', 'F')),
            ('full_runtime_refinement', ('T', 'N', 'N', 'N')),
        ):
            keys = ('conceived:' + target, 'linked:' + target, 'interpreted:' + target, target)
            actual = tuple(p['engine'].evaluate(p['nodes'][key]).value.name for key in keys)
            self.assertEqual(actual, expected, target)

    def test_kernel_proof_requires_both_catalogue_and_source_binding(self):
        for missing in ('kernel_catalogue', 'kernel_source_binding'):
            with self.subTest(missing=missing):
                p = method_profile.build_profile(PROFILE)
                populate(p, tuple(x for x in WITNESSES if x != missing))
                target = p['nodes']['kernel_refinement']
                self.assertEqual(p['engine'].evaluate(target).value.name, 'N')
                needs = p['engine'].missing_sets(target)
                self.assertEqual(len(needs), 1)
                self.assertEqual({n.node for n in needs[0]}, {p['witnesses'][missing]['node']})
                self.assertEqual({n.kind for n in needs[0]}, {'FACT'})

    def test_tests_and_gateway_observation_jointly_required(self):
        for missing in ('fde_77_tests', 'gateway_replay'):
            with self.subTest(missing=missing):
                p = method_profile.build_profile(PROFILE)
                populate(p, tuple(x for x in WITNESSES if x != missing))
                self.assertEqual(p['engine'].evaluate(p['nodes']['bounded_observation']).value.name, 'N')
                self.assertEqual(p['engine'].evaluate(p['nodes']['kernel_refinement']).value.name, 'T')

    def test_77_tests_do_not_promote_to_kernel_or_full_refinement(self):
        p = method_profile.build_profile(PROFILE)
        populate(p, ('audit_scope', 'fde_77_tests', 'gateway_replay'))
        self.assertEqual(p['engine'].evaluate(p['nodes']['bounded_observation']).value.name, 'T')
        for target in ('kernel_refinement', 'full_runtime_refinement'):
            self.assertEqual(p['engine'].evaluate(p['nodes'][target]).value.name, 'N')
            self.assertFalse(p['engine'].evaluate(p['nodes'][target]).negative_supports)

    def test_full_refinement_remains_non_executable_model_gap(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        engine = p['engine']; target = p['nodes']['full_runtime_refinement']
        receipt = engine.evaluate(target)
        self.assertEqual(receipt.value.name, 'N')
        self.assertEqual(receipt.status, 'UNVERIFIED')
        self.assertFalse(receipt.positive_supports or receipt.negative_supports)
        completion = engine.completion_report(target)
        self.assertIsNone(completion['minimum_cardinality'])
        self.assertEqual(completion['executable_inclusion_minimal'], [])
        self.assertEqual({n.kind for group in engine.missing_sets(target) for n in group}, {'MODEL_GAP'})

    def test_seven_obligations_are_a_local_unavailable_plan_only(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        engine = p['engine']; target = p['nodes']['declared_workplan_complete']
        groups = engine.missing_sets(target)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 7)
        self.assertEqual({n.kind for n in groups[0]}, {'FACT'})
        expected = {p['nodes'][key] for key in OBLIGATIONS}
        self.assertEqual({n.node for n in groups[0]}, expected)
        self.assertTrue(all(n.stage == Stage.INPUT for n in expected))
        self.assertFalse(expected & {w['node'] for w in p['witnesses'].values()})
        self.assertEqual(engine.completion_report(target)['minimum_cardinality'], 7)
        self.assertIsNone(engine.completion_report(p['nodes']['full_runtime_refinement'])['minimum_cardinality'])
        full_link = p['nodes']['linked:full_runtime_refinement']
        self.assertFalse(any(r.output in (full_link, full_link.opposite()) for r in engine.rules.values()),
                         'No plan stage or certificate may silently supply the absent full-runtime bridge')

    def test_plan_residual_does_not_submit_or_review_missing_proofs(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        before = deepcopy(p['engine'].ledger.events)
        residual = method_profile.algebraic_residual(p, 'declared_workplan_complete')
        self.assertEqual(residual['minimum_cardinality'], 7)
        self.assertEqual(p['engine'].ledger.events, before)
        self.assertEqual(p['engine'].evaluate(p['nodes']['declared_workplan_complete']).value.name, 'N')
        self.assertEqual(p['engine'].evaluate(p['nodes']['full_runtime_refinement']).value.name, 'N')

    def test_general_arabic_and_world_truth_are_not_inherited(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        for key in ('general_arabic_applicability', 'world_truth'):
            target = p['nodes'][key]
            self.assertEqual(p['engine'].evaluate(target).value.name, 'N')
            self.assertEqual({n.kind for group in p['engine'].missing_sets(target) for n in group}, {'MODEL_GAP'})

    def test_receipts_and_missing_sets_are_target_specific(self):
        p = method_profile.build_profile(PROFILE)
        populate(p, ('audit_scope', 'kernel_catalogue', 'fde_77_tests'))
        engine = p['engine']; kernel = p['nodes']['kernel_refinement']; observed = p['nodes']['bounded_observation']
        self.assertEqual({n.node for g in engine.missing_sets(kernel) for n in g},
                         {p['witnesses']['kernel_source_binding']['node']})
        self.assertEqual({n.node for g in engine.missing_sets(observed) for n in g},
                         {p['witnesses']['gateway_replay']['node']})
        kernel_report = engine.completion_report(kernel)
        self.assertTrue(engine.verify_completion_report(kernel_report, kernel))
        self.assertFalse(engine.verify_completion_report(kernel_report, observed))
        submit(p, 'kernel_source_binding')
        kernel_receipt = engine.evaluate(kernel)
        self.assertTrue(engine.verify_receipt(kernel_receipt))
        self.assertFalse(engine.verify_receipt(replace(kernel_receipt, target=Ref(observed))))

    def test_kernel_withdraw_restore_requires_new_review_and_invalidates_old_refs(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        engine = p['engine']; target = p['nodes']['kernel_refinement']
        old = engine.evaluate(target); support = old.positive_supports[0]
        states = [old.value.name]
        engine.ledger.withdraw('kernel_catalogue')
        states.append(engine.evaluate(target).value.name)
        self.assertFalse(engine.ledger.valid(EvidenceRef('kernel_catalogue', 1)))
        restored = engine.ledger.restore('kernel_catalogue')
        states.append(engine.evaluate(target).value.name)
        self.assertEqual(restored.revision, 3)
        with self.assertRaises(Rejected): review(p, 'kernel_catalogue', 1)
        review(p, 'kernel_catalogue', restored.revision)
        states.append(engine.evaluate(target).value.name)
        self.assertEqual(states, ['T', 'N', 'N', 'T'])
        self.assertFalse(engine.verify_receipt(old))
        self.assertFalse(engine.verify_support(target, support))
        self.assertTrue(any(EvidenceRef('kernel_catalogue', 3) in s for s in engine.evaluate(target).positive_supports))
        replay = FDEEngine(Ledger.replay(engine.ledger.policy, engine.ledger.events), tuple(engine.rules.values()))
        self.assertEqual(engine.graph_snapshot(tuple(p['nodes'].values())),
                         replay.graph_snapshot(tuple(p['nodes'].values())))

    def test_negative_historical_run_is_not_repaired_by_positive_additions(self):
        p = method_profile.build_profile(PROFILE)
        populate(p, ('audit_scope', 'release_run_failure'))
        engine = p['engine']; target = p['nodes']['release_run_success']
        states = [engine.evaluate(target).value.name]
        for identity in ('kernel_catalogue', 'kernel_source_binding', 'fde_77_tests', 'gateway_replay'):
            submit(p, identity)
            states.append(engine.evaluate(target).value.name)
        self.assertEqual(states, ['F'] * 5)
        self.assertEqual(fact_supports(p, 'release_run_success', False), {FAILURE_FACTS})
        self.assertFalse(engine.evaluate(target).positive_supports)

    def test_failure_withdrawal_means_unknown_not_historical_success(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        engine = p['engine']; target = p['nodes']['release_run_success']
        engine.ledger.withdraw('release_run_failure')
        self.assertEqual(engine.evaluate(target).value.name, 'N')
        ref = engine.ledger.restore('release_run_failure')
        self.assertEqual(engine.evaluate(target).value.name, 'N')
        review(p, ref.id, ref.revision)
        self.assertEqual(engine.evaluate(target).value.name, 'F')

    def test_facts_alone_do_not_authorize_an_unlicensed_audit_transition(self):
        p = method_profile.build_profile(PROFILE)
        populate(p)
        engine = p['engine']; rule = engine.rules['kernel_refinement:link']
        engine.ledger.withdraw(rule.witness_id)
        self.assertIsNone(engine.rule_ref(rule))
        self.assertEqual(engine.evaluate(p['nodes']['kernel_refinement']).value.name, 'N')
        self.assertEqual(engine.evaluate(p['nodes']['bounded_observation']).value.name, 'T')
        self.assertEqual(engine.evaluate(p['nodes']['release_run_success']).value.name, 'F')
        groups = engine.missing_sets(p['nodes']['kernel_refinement'])
        self.assertEqual(len(groups), 1)
        self.assertEqual({(n.kind, n.rule_id) for n in groups[0]}, {('RULE', 'kernel_refinement:link')})

    def test_sealed_witness_identity_and_polarity_cannot_be_changed(self):
        for identity in WITNESSES:
            with self.subTest(identity=identity):
                p = method_profile.build_profile(PROFILE)
                self.assertTrue(method_profile.check_witness(p, identity))
                p['witnesses'][identity]['source_binding']['caller_claim'] = 'certified'
                self.assertFalse(method_profile.check_witness(p, identity))
        p = method_profile.build_profile(PROFILE)
        p['witnesses']['release_run_failure']['node'] = p['witnesses']['release_run_failure']['node'].opposite()
        self.assertFalse(method_profile.check_witness(p, 'release_run_failure'))

    def test_sealed_source_bytes_are_checked_again_before_approval(self):
        p = method_profile.build_profile(PROFILE)
        with tempfile.TemporaryDirectory() as temporary:
            copied = Path(temporary) / 'audit'
            shutil.copytree(method_profile.AUDIT_ROOT, copied)
            manifest = json.loads((copied / 'manifest.json').read_text())
            asset = copied / manifest['files']['python_kernel']['path']
            asset.write_bytes(asset.read_bytes() + b'\n# changed after audit\n')
            with patch.object(method_profile, 'AUDIT_ROOT', copied):
                self.assertFalse(method_profile.check_witness(p, 'kernel_source_binding'))
        self.assertTrue(method_profile.check_witness(p, 'kernel_source_binding'))

    def test_review_manifest_cannot_be_replaced_by_a_caller_claim(self):
        p = method_profile.build_profile(PROFILE)
        with tempfile.TemporaryDirectory() as temporary:
            copied = Path(temporary) / 'audit'
            shutil.copytree(method_profile.AUDIT_ROOT, copied)
            path = copied / 'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['current_v0_4_certification'] = True
            path.write_text(json.dumps(manifest))
            with patch.object(method_profile, 'AUDIT_ROOT', copied):
                self.assertFalse(method_profile.check_witness(p, 'audit_scope'))

    def test_audit_evidence_is_historical_and_does_not_include_its_own_tests(self):
        manifest = json.loads((method_profile.AUDIT_ROOT / 'manifest.json').read_text())
        self.assertEqual(manifest['audited_artifact_version'], '0.3')
        self.assertEqual(manifest['historical_run_id'],
                         'nabt-v0.3:make-test:2026-12-31:interrupted-130')
        self.assertIs(manifest['current_v0_4_certification'], False)
        self.assertEqual(manifest['evidence_status'], 'HISTORICAL_RECORDS_NOT_NEW_EXECUTION')
        source_paths = {r['original_path'] for r in manifest['files'].values()}
        self.assertNotIn('tests/test_fde_method.py', source_paths)
        self.assertNotIn('src/nabt/cognitive_fde/method_profile.py', source_paths)
        self.assertNotIn('evidence/fde_method_v1/method_tests.log', source_paths)

    def test_audit_scope_is_required_and_is_not_a_truth_certificate(self):
        p = method_profile.build_profile(PROFILE)
        populate(p, tuple(x for x in WITNESSES if x != 'audit_scope'))
        for key in ('kernel_refinement', 'bounded_observation', 'release_run_success'):
            self.assertEqual(p['engine'].evaluate(p['nodes'][key]).value.name, 'N')
        p = method_profile.build_profile(PROFILE)
        submit(p, 'audit_scope')
        for key in ('kernel_refinement', 'bounded_observation', 'full_runtime_refinement'):
            self.assertEqual(p['engine'].evaluate(p['nodes'][key]).value.name, 'N')

    def test_derived_judgment_cannot_be_injected_as_fact(self):
        p = method_profile.build_profile(PROFILE)
        for key in ('full_runtime_refinement', 'kernel_refinement', 'declared_workplan_complete'):
            target = p['nodes'][key]
            with self.subTest(target=key), self.assertRaises(Rejected):
                p['engine'].ledger.submit('self-certified', kind='FACT', scope=target.scope,
                                          source='caller', source_revision=1, node=target)


class MethodAuditOwnerBoundary(unittest.TestCase):
    def test_owner_recognizes_the_fixed_profile(self):
        p = request(WITNESSES)
        self.assertEqual(owner.validate(p), p)

    def test_caller_cannot_supply_authority_or_hidden_grants(self):
        for extra in ({'approved': True}, {'proof_status': 'VERIFIED'}, {'claim': 'complete'},
                      {'rules': []}, {'grants': [['caller', 'FACT', 'self', PROFILE]]},
                      {'policy': {'allow_all': True}}, {'source_binding': {'sha256': '0' * 64}},
                      {'reviewer': 'installed:source-owner-replay'}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                owner.validate({**request(), **extra})
        for extra in ({'reviewer': 'self'}, {'source': 'caller'}, {'proof_status': 'PASSED'},
                      {'claim': True}, {'rule_commitment': 'trusted'}, {'approved': True}):
            event = {'action': 'approve', 'witness': 'kernel_catalogue', 'expected_revision': 1, **extra}
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                owner.validate(request(events=(event,)))

    def test_unknown_proof_obligations_cannot_be_submitted_by_fixed_id(self):
        for identity in OBLIGATIONS:
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                owner.run(request(events=({'action': 'submit', 'witness': identity},)))

    def test_owner_lifecycle_has_no_automatic_restore_approval(self):
        events = (
            {'action': 'withdraw', 'witness': 'kernel_catalogue'},
            {'action': 'restore', 'witness': 'kernel_catalogue'},
            {'action': 'approve', 'witness': 'kernel_catalogue', 'expected_revision': 3},
        )
        result = owner.run(request(WITNESSES, events, 'kernel_refinement'))
        self.assertEqual([r['target']['value']['name'] for r in result['timeline']], ['T', 'N', 'N', 'T'])
        self.assertTrue(result['event_replay_equal'])
        self.assertFalse(any(result['timeline'][-1]['previous_receipts_valid']))
        self.assertFalse(result['limits']['whole_runtime_refinement_proved'])
        self.assertFalse(result['world_truth_established'])

    def test_owner_reports_seven_plan_units_without_a_current_admission_path(self):
        result = owner.run(request(WITNESSES, target='declared_workplan_complete'))
        self.assertEqual(result['target']['value']['name'], 'N')
        self.assertEqual(result['completion']['minimum_cardinality'], 7)
        self.assertEqual(result['algebraic_residual']['minimum_cardinality'], 7)
        obligations = result['source_profile']['proof_obligations']
        self.assertEqual({row['id'] for row in obligations}, set(OBLIGATIONS))
        for row in obligations:
            self.assertIs(row['certificate_present'], False)
            self.assertEqual(row['installed_witness_ids'], [])
            self.assertEqual(row['availability'], 'UNAVAILABLE_CERTIFICATE_NO_APPROVAL_PATH')
        boundaries = result['source_profile']['truth_boundaries']
        self.assertIs(boundaries['plan_implies_runtime_refinement'], False)
        self.assertIs(boundaries['runtime_contract_complete'], False)
        self.assertIs(result['source_profile']['certifies_current_v0_4'], False)
        self.assertIs(result['source_profile']['historical_evidence_only'], True)
        self.assertEqual(result['source_profile']['audited_artifact_version'], '0.3')
        self.assertEqual(result['timeline'][-1]['nodes']['full_runtime_refinement']['value']['name'], 'N')

    def test_unverified_source_defers_without_approving_or_negating(self):
        with patch('tools.cognitive_fde.method_profile.check_witness', return_value=False):
            result = owner.run(request(WITNESSES, target='kernel_refinement'))
        self.assertEqual(result['target']['value']['name'], 'N')
        self.assertEqual(result['status'], 'UNVERIFIED')
        self.assertEqual({r['witness'] for r in result['review_deferrals']}, set(WITNESSES))
        self.assertFalse(any(r['action'] == 'approve' and r['id'] in WITNESSES for r in result['ledger_events']))


if __name__ == '__main__':
    unittest.main()
