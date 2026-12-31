"""Scoped external warrant and an unfilled neural-promotion contract.

The acquisition record and its finite semantic mapping are trusted, installed
premises. Byte integrity is not source authenticity; source authenticity is not
entailment; corroborated warrant is not unrestricted external truth. External
clients use the existing FDE owner through NTP, never a caller-supplied policy.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from hashlib import sha256

import json

from nabt.errors import NabtError
from .core import Atom, EvidenceRef, Ledger, Node, Rejected, ReviewPolicy, Stage, digest, node_data
from .fde import And, FDEEngine, FDERule, Not, Ref, formula_data, receipt_data


PROFILE_ID = 'evidence.sufficiency.v0_6'
PROFILE_IDS = (PROFILE_ID,)
POLICY_VERSION = 'nabt.scoped-external-warrant/1'
ROOT = Path(__file__).resolve().parents[3]
SOURCE_ROOT = ROOT / 'evidence/fde_sufficiency_v0_6/source'
SOURCE_SHA256 = 'a7314ecc6cd5c5803eb75a94402ce6f6bebea57fb481cba1ef718effeb7c033e'
SCOPE = PROFILE_ID + ':kana-defective-cases.v1:' + SOURCE_SHA256
LAW_SOURCE = 'installed:scoped-external-warrant-policy:1'
LAW_REVIEWER = 'installed:scoped-warrant-law-check'
FACT_REVIEWER = 'installed:scoped-source-witness-check'
SOURCE_IDS = ('aljazeera.kana', 'unrwa.kana')
CLAIM = {
    'construction': 'kana_defective',
    'subject_case': 'nominative',
    'predicate_case': 'accusative',
    'case_level': 'syntactic',
    'polarity': 'positive',
    'conditions': ['defective_copular_use', 'nominal_subject_and_predicate'],
}

# These are obligations, not observations that the named events occurred. There
# is deliberately no checker that can approve them in this installed version.
NEURAL_OBLIGATIONS = {
    'training_run': {
        'depends_on': ['scoped_sufficiency'],
        'requires': 'Actual model/run identity, training inputs and labels, split lineage, reproducible execution, and retained current support references.',
    },
    'independent_holdout': {
        'depends_on': ['training_run'],
        'requires': 'Independent, source-group-separated held-out cases; fixed deployment scope; measured errors and abstentions; no training leakage; predeclared acceptance limits.',
    },
    'calibration': {
        'depends_on': ['independent_holdout'],
        'requires': 'Measured uncertainty/calibration and out-of-scope abstention for the exact model, evaluation population, and version; uncertainty of error estimates retained.',
    },
    'withdrawal_monitoring': {
        'depends_on': ['training_run'],
        'requires': 'Executed source-withdrawal and model-lineage invalidation tests, deployment monitoring, rollback procedure and responsible owner for the exact model version.',
    },
    'deployment_review': {
        'depends_on': ['calibration', 'withdrawal_monitoring'],
        'requires': 'Installed deployment-owner decision bound to the model, current evidence, scope, residual risks, evaluation policy and expiry; not a caller boolean.',
    },
}
SOURCE_WITNESSES = tuple(source + ':' + kind for source in SOURCE_IDS for kind in ('provenance', 'entailment'))


def profile_ids():
    return PROFILE_IDS


def _canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def _read_source():
    path = SOURCE_ROOT / 'sources.json'
    if SOURCE_ROOT.is_symlink() or path.is_symlink() or not path.resolve().is_relative_to(SOURCE_ROOT.resolve()):
        raise NabtError('SOURCE_BINDING', 'Fixed source excerpt path escaped')
    return path.read_bytes()


def source_catalog():
    raw = _read_source()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise NabtError('SOURCE_BINDING', 'Installed external source excerpts changed')
    data = json.loads(raw)
    sources = data['sources']
    if (tuple(s['id'] for s in sources) != SOURCE_IDS or
            len({s['publisher_group'] for s in sources}) != 2 or
            any(s['revision'] != 1 or s['claim'] != CLAIM for s in sources)):
        raise NabtError('SOURCE_BINDING', 'Source identity, semantic mapping, or publisher policy differs')
    return data


def contract():
    return {
        'schema': 'nabt.scoped-sufficiency.contract.v1',
        'profile_id': PROFILE_ID, 'policy_version': POLICY_VERSION, 'frame': SCOPE,
        'claim': deepcopy(CLAIM), 'minimum_publisher_groups': 2,
        'authority': 'DEFEASIBLE_WARRANT_FOR_INSTALLED_KANA_CASE_CLAIM_ONLY',
        'domain': 'Syntactic case of the subject and predicate in defective copular kana use, as described by the two installed school-grammar sources.',
        'exclusions': ['complete or extra kana', 'arbitrary Arabic parsing', 'case-marker realization',
                       'correctness of a user sentence', 'all Arabic', 'empirical world facts'],
        'provenance_check': 'Integrity of a trusted capture record and its short excerpts; no live publisher authentication is performed.',
        'currency_policy': 'Current revision means the local review ledger. This static source snapshot has no live publisher-status check or automatic time-expiry rule.',
        'entailment_check': 'Exact installed claim and conditions matched against a reviewed finite semantic mapping, not general natural-language entailment.',
        'warrant_check': 'Both source mappings, distinct publisher groups, current exact revisions, clean FDE support, and installed policy.',
        'independence_limit': 'Distinct publishers are counted once each; their underlying historical source independence is not proved.',
        'neural_obligations': deepcopy(NEURAL_OBLIGATIONS),
        'neural_certificate_admission_available': False,
        'neural_thresholds': 'Must be fixed by a future deployment policy before evaluation; this version does not invent measured performance or a universally sufficient sample count.',
        'rule_phases': {
            'formation': 'Reviewed finite claim mapping from independently published primary teaching material.',
            'adoption': 'Fixed application policy; no claimed human approval event.',
            'application': 'Exact claim, conditions, source snapshot, scope and current review revision.',
            'revision': 'Existing Ledger withdrawal, restoration to PENDING, recheck and current-revision approval.',
        },
        'resource_bounds': {'source_snapshots': 2, 'source_witnesses': 4, 'neural_obligations': 5,
                            'owner_events': 32, 'engine_proof_budget': 10000},
        'world_truth_established': False, 'whole_runtime_refinement_proved': False,
    }


def inspect_source(source_id, claim=None, *, source_revision=1, frame=SCOPE):
    """Keep integrity and semantic matching separate, including on mismatch."""
    if type(source_id) is not str or source_id not in SOURCE_IDS:
        raise Rejected('Unknown installed source')
    if type(source_revision) is not int or source_revision != 1 or frame != SCOPE:
        raise Rejected('Source revision or frame differs from installed scope')
    query = deepcopy(CLAIM) if claim is None else claim
    if (type(query) is not dict or set(query) != set(CLAIM) or
            any(type(query[k]) is not str for k in CLAIM if k != 'conditions') or
            type(query['conditions']) is not list or
            any(type(x) is not str for x in query['conditions'])):
        raise Rejected('Exact typed scoped claim required; no caller authority fields')
    source = next(row for row in source_catalog()['sources'] if row['id'] == source_id)
    return {
        'schema': 'nabt.scoped-source-inspection.v1', 'source_id': source_id,
        'source_revision': 1, 'frame': SCOPE, 'source_snapshot_sha256': SOURCE_SHA256,
        'publisher_group': source['publisher_group'], 'url': source['url'], 'locator': source['locator'],
        'provenance_bound': True, 'live_authenticity_verified': False,
        'semantic_entailment_checked': query == source['claim'],
        'semantic_method': source['bridge_kind'], 'claim': deepcopy(query),
        'independent_corroboration_established': False, 'external_warrant_established': False,
        'world_truth_established': False,
    }


def build_profile(profile_id=PROFILE_ID):
    if type(profile_id) is not str or profile_id != PROFILE_ID:
        raise Rejected('Unknown installed sufficiency profile')
    catalog = source_catalog()
    nodes, witnesses, rules, dependencies = {}, {}, [], {}

    def node(key, stage):
        n = Node(stage, Atom('scoped-sufficiency:' + key, (POLICY_VERSION, SOURCE_SHA256)), SCOPE)
        nodes[key] = n
        return n

    def rule(key, condition, out):
        # Negative support refutes this eligibility condition. It is never
        # interpreted as a general-world negation of the quoted grammar rule.
        for suffix, expr, target in (('', condition, out), (':negative', Not(condition), out.opposite())):
            rules.append(FDERule(key + suffix, expr, target, 'law:' + key + suffix))

    for source in catalog['sources']:
        identity = source['id']
        for kind in ('provenance', 'entailment'):
            key = identity + ':' + kind
            n = node('input:' + key, Stage.INPUT)
            witnesses[key] = {
                'node': n, 'source': 'installed:external-excerpt:' + identity,
                'source_revision': 1, 'reviewer': FACT_REVIEWER,
                'source_binding': {
                    'kind': 'SNAPSHOT_INTEGRITY' if kind == 'provenance' else 'FINITE_SEMANTIC_MAPPING',
                    'source_id': identity, 'source_revision': 1, 'frame': SCOPE,
                    'snapshot_sha256': SOURCE_SHA256, 'publisher_group': source['publisher_group'],
                    'url': source['url'], 'locator': source['locator'], 'claim': deepcopy(CLAIM),
                    'capture_is_trusted_premise': True, 'current_admission_available': True,
                    'absolute_truth_asserted': False,
                },
            }
        provenance = node(identity + ':provenance', Stage.CONCEPTION)
        entails = node(identity + ':entailment', Stage.LINKING)
        rule(identity + ':provenance', Ref(nodes['input:' + identity + ':provenance']), provenance)
        rule(identity + ':entailment', And(provenance, nodes['input:' + identity + ':entailment']), entails)
        dependencies[identity + ':provenance'] = ['input:' + identity + ':provenance']
        dependencies[identity + ':entailment'] = [identity + ':provenance', 'input:' + identity + ':entailment']

    warrant = node('scoped_warrant', Stage.INTERPRETATION)
    sufficient = node('scoped_sufficiency', Stage.JUDGMENT)
    rule('two-publisher-warrant', And(nodes[SOURCE_IDS[0] + ':entailment'], nodes[SOURCE_IDS[1] + ':entailment']), warrant)
    rule('scope-sufficiency', Ref(warrant), sufficient)
    dependencies['scoped_warrant'] = [identity + ':entailment' for identity in SOURCE_IDS]
    dependencies['scoped_sufficiency'] = ['scoped_warrant']
    condition = Ref(warrant)
    for key, obligation in NEURAL_OBLIGATIONS.items():
        n = node('input:neural:' + key, Stage.INPUT)
        witness_id = 'neural:' + key
        witnesses[witness_id] = {
            'node': n, 'source': 'installed:unavailable-neural-certificate:' + key,
            'source_revision': 1, 'reviewer': FACT_REVIEWER,
            'source_binding': {
                'kind': 'UNAVAILABLE_EXTERNAL_RUN_CERTIFICATE', 'obligation_id': key,
                'frame': SCOPE, 'requires': obligation['requires'],
                'current_admission_available': False, 'absolute_truth_asserted': False,
            },
        }
        condition = And(condition, n)
    promotion = node('neural_promotion', Stage.JUDGMENT)
    rule('neural-promotion', condition, promotion)
    dependencies['neural_promotion'] = ['scoped_warrant'] + ['input:neural:' + key for key in NEURAL_OBLIGATIONS]
    grants = {(LAW_SOURCE, 'RULE', LAW_REVIEWER, SCOPE)}
    # Unavailable neural certificates receive no grant at all, even if someone
    # calls Ledger.approve directly on this internal developer interface.
    grants.update((w['source'], 'FACT', FACT_REVIEWER, SCOPE) for key, w in witnesses.items() if key in SOURCE_WITNESSES)
    ledger = Ledger(ReviewPolicy(frozenset(grants)))
    for item in rules:
        ledger.submit(item.witness_id, kind='RULE', scope=SCOPE, source=LAW_SOURCE,
                      source_revision=1, rule_commitment=item.commitment)
        ledger.approve(item.witness_id, LAW_REVIEWER, 1)
    metadata = {
        'schema': 'nabt.scoped-sufficiency.profile.v1', 'profile_id': PROFILE_ID,
        'scope': SCOPE, 'source_snapshot_sha256': SOURCE_SHA256,
        'source_path': 'evidence/fde_sufficiency_v0_6/source/sources.json',
        'target_ids': list(dependencies), 'dependency_alternatives': {k: [v] for k, v in dependencies.items()},
        'operational_contract': contract(), 'source_witness_ids': list(SOURCE_WITNESSES),
        'publisher_groups': [source['publisher_group'] for source in catalog['sources']],
        'initial_fact_count': 0, 'world_truth_established': False,
        'whole_runtime_refinement_proved': False, 'weights_modified': False,
    }
    return {'engine': FDEEngine(ledger, rules), 'nodes': nodes, 'witnesses': witnesses,
            'metadata': metadata, 'target': 'scoped_sufficiency',
            'authority': 'SCOPED_DEFEASIBLE_TWO_PUBLISHER_GRAMMAR_WARRANT'}


def _assert_profile(profile):
    """Reject substituted law/policy/witness mappings, not only stale receipts."""
    fixed = build_profile()
    engine = profile['engine']
    if (profile['metadata'] != fixed['metadata'] or profile['nodes'] != fixed['nodes'] or
            profile['witnesses'] != fixed['witnesses'] or
            engine.rules != fixed['engine'].rules or engine.ledger.policy != fixed['engine'].ledger.policy):
        raise Rejected('Profile no longer matches the installed sufficiency contract')
    for identity, evidence in engine.ledger.records.items():
        if evidence.kind == 'RULE':
            expected = fixed['engine'].ledger.records.get(identity)
            if (expected is None or evidence.scope != expected.scope or evidence.source != expected.source or
                    evidence.source_revision != expected.source_revision or evidence.rule_commitment != expected.rule_commitment):
                raise Rejected('Rule evidence differs from the installed policy')
        else:
            expected = fixed['witnesses'].get(identity)
            if (expected is None or evidence.node != expected['node'] or evidence.source != expected['source'] or
                    evidence.source_revision != expected['source_revision'] or evidence.scope != SCOPE or
                    (identity not in SOURCE_WITNESSES and evidence.state == 'APPROVED')):
                raise Rejected('Fact evidence lacks an installed checked witness')


def check_witness(profile, witness_id):
    try:
        _assert_profile(profile)
        if witness_id not in SOURCE_WITNESSES:
            return False
        source_id, kind = witness_id.rsplit(':', 1)
        checked = inspect_source(source_id)
        return checked['provenance_bound'] and (kind == 'provenance' or checked['semantic_entailment_checked'])
    except (KeyError, TypeError, ValueError, OSError, NabtError):
        return False


def approve_witness(profile, witness_id, expected_revision):
    """Internal review helper; the external owner performs the same checks."""
    _assert_profile(profile)
    if type(expected_revision) is not int or expected_revision < 1:
        raise Rejected('Exact positive review revision required')
    witness = profile['witnesses'].get(witness_id)
    evidence = profile['engine'].ledger.records.get(witness_id)
    if witness is None or evidence is None or evidence.revision != expected_revision or evidence.state != 'PENDING':
        raise Rejected('Unknown, stale, or nonpending witness review')
    if not check_witness(profile, witness_id):
        return False
    profile['engine'].ledger.approve(witness_id, witness['reviewer'], expected_revision)
    return True


def _augment_need(profile, need):
    row = deepcopy(need)
    matches = [key for key, witness in profile['witnesses'].items()
               if row['kind'] == 'FACT' and node_data(witness['node']) == row.get('node')]
    row['installed_witness_ids'] = matches
    row['current_admission_available'] = bool(matches) and all(key in SOURCE_WITNESSES for key in matches)
    row['availability'] = ('FIXED_SOURCE_RECHECK_AND_CURRENT_REVIEW' if row['current_admission_available'] else
                           'UNAVAILABLE_NEURAL_CERTIFICATE' if any(key.startswith('neural:') for key in matches) else
                           'INTERNAL_RULE_REVIEW_OR_MODEL_GAP')
    return row


def algebraic_residual(profile, target_key=None):
    _assert_profile(profile)
    target_key = target_key or profile['target']
    if target_key not in profile['metadata']['target_ids']:
        raise Rejected('Unknown installed sufficiency target')
    engine = profile['engine']
    completion = engine.completion_report(profile['nodes'][target_key])
    plans = [[_augment_need(profile, need) for need in plan] for plan in completion['all_inclusion_minimal']]
    return {
        'schema': 'nabt.scoped-sufficiency.residual.v1', 'target_key': target_key, 'frame': SCOPE,
        'ledger_version': engine.ledger.version, 'law_commitment': engine.law_commitment,
        'status': completion['receipt']['value']['name'], 'completion': completion,
        'residual_dnf': {'or': [{'and': plan} for plan in plans]},
        'minimum_cardinality': completion['minimum_cardinality'],
        'current_executable_plans': [plan for plan in plans if all(n['current_admission_available'] for n in plan)],
        'cost_scope': 'Missing distinct requirements in this fixed finite policy only; unavailable run certificates are not self-certifiable facts.',
        'minimum_is_global': False, 'completion_establishes_absolute_truth': False,
        'world_truth_established': False,
    }


def sufficiency_snapshot(profile, target_key=None):
    _assert_profile(profile)
    engine = profile['engine']
    version = engine.ledger.version
    selected = target_key or profile['target']
    if selected not in profile['metadata']['target_ids']:
        raise Rejected('Unknown installed sufficiency target')
    receipts = {key: engine.evaluate(node) for key, node in profile['nodes'].items()}
    done = {key: receipt.value.name == 'T' for key, receipt in receipts.items()}
    groups = [source['publisher_group'] for source in source_catalog()['sources']
              if done[source['id'] + ':entailment']]
    obligations = {}
    for key in SOURCE_WITNESSES:
        obligations[key] = {'done': done['input:' + key], 'current_admission_available': True,
                            'depends_on': [], 'node_key': 'input:' + key}
    for key, spec in NEURAL_OBLIGATIONS.items():
        obligations[key] = {**deepcopy(spec), 'done': done['input:neural:' + key],
                            'current_admission_available': False, 'node_key': 'input:neural:' + key}
    ready = {**done, **{key: row['done'] for key, row in obligations.items()}}
    frontier = [key for key, row in obligations.items()
                if not row['done'] and all(ready[parent] for parent in row['depends_on'])]
    result = {
        'schema': 'nabt.scoped-sufficiency.snapshot.v1', 'profile_id': PROFILE_ID, 'frame': SCOPE,
        'ledger_version': version, 'law_commitment': engine.law_commitment,
        'claim': deepcopy(CLAIM), 'selected_target': selected,
        'source_checks': {
            identity: {'provenance_bound': done[identity + ':provenance'],
                       'semantic_entailment_checked': done[identity + ':entailment'],
                       'source_review_revisions': {kind: (engine.ledger.records[identity + ':' + kind].revision
                           if identity + ':' + kind in engine.ledger.records else None)
                           for kind in ('provenance', 'entailment')}} for identity in SOURCE_IDS},
        'current_publisher_groups': sorted(set(groups)), 'minimum_publisher_groups': 2,
        'external_warrant_established': done['scoped_warrant'] and len(set(groups)) >= 2,
        'scoped_sufficiency_established': done['scoped_sufficiency'],
        'neural_promotion_eligible': done['neural_promotion'],
        'obligations': obligations, 'dependency_frontier': frontier,
        'derivation_dependencies': deepcopy(profile['metadata']['dependency_alternatives']),
        'planning_dependencies_are_not_new_evidence': True,
        'target_receipt': receipt_data(receipts[selected]),
        'minimal_completion': algebraic_residual(profile, selected),
        'neural_minimal_completion': algebraic_residual(profile, 'neural_promotion'),
        'world_truth_established': False, 'weights_modified': False,
    }
    if engine.ledger.version != version:
        raise Rejected('Ledger changed during sufficiency snapshot')
    return result


def issue_certificate(profile):
    snapshot = sufficiency_snapshot(profile, 'scoped_sufficiency')
    if not snapshot['scoped_sufficiency_established'] or not snapshot['external_warrant_established']:
        raise Rejected('Current clean scoped external warrant is incomplete')
    ledger = profile['engine'].ledger
    return {
        'schema': 'nabt.scoped-sufficiency.certificate.v1', 'frame': SCOPE,
        'policy_version': POLICY_VERSION, 'source_snapshot_sha256': SOURCE_SHA256,
        'claim': deepcopy(CLAIM), 'receipt': snapshot['target_receipt'],
        'ledger_history_commitment': digest(ledger.events),
        'source_review_revisions': {key: ledger.records[key].revision for key in SOURCE_WITNESSES},
        'publisher_groups': snapshot['current_publisher_groups'],
        'authority': 'CURRENT_SCOPED_DEFEASIBLE_WARRANT_ONLY',
        'world_truth_established': False, 'neural_promotion_eligible': False,
    }


def verify_certificate(profile, certificate):
    try:
        # Python equality conflates False with 0 and revision 1 with 1.0. The
        # versioned JSON contract preserves those types, including on replay.
        return (type(certificate) is dict and
                _canonical_bytes(certificate) == _canonical_bytes(issue_certificate(profile)))
    except (KeyError, TypeError, ValueError, OSError, NabtError):
        return False


def describe_profile(profile):
    _assert_profile(profile)
    return {'metadata': deepcopy(profile['metadata']), 'target': profile['target'],
            'nodes': {key: node_data(node) for key, node in profile['nodes'].items()},
            'witnesses': {key: {**{k: deepcopy(v) for k, v in row.items() if k != 'node'},
                                'node': node_data(row['node'])} for key, row in profile['witnesses'].items()},
            'rules': [{'id': r.id, 'condition': formula_data(r.condition), 'output': node_data(r.output),
                       'license_witness': r.witness_id, 'commitment': r.commitment}
                      for r in profile['engine'].rules.values()]}


def concept_map(profile):
    snapshot = sufficiency_snapshot(profile)
    return {'schema': 'nabt.scoped-sufficiency.concept-map.v1',
            'profile_id': PROFILE_ID, 'frame': SCOPE, 'ledger_version': snapshot['ledger_version'],
            'nodes': [{'id': key, 'node': node_data(node),
                       'fde': profile['engine'].evaluate(node).value.name}
                      for key, node in profile['nodes'].items()],
            'derivation_dependencies': snapshot['derivation_dependencies'],
            'sufficiency': snapshot, 'contract': contract(), 'world_truth_established': False}
