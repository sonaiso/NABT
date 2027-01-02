"""Read-only evidence layer on the actual FDE ledger and signed support graph."""
from __future__ import annotations

from nabt.cognitive_fde import evidence_sufficiency as es
from nabt.cognitive_fde.core import EvidenceRef, Rejected, digest, node_data, node_from
from .evidence_law import VERSION, Witness, assess
from nabt.cognitive_fde.fde import RelationTarget, receipt_data

# Finite contrast, conditional on precisely the same defective use of kana.
# Other constructions and case values lie outside this comparison.
RIVAL = 'accusative-subject+nominative-predicate'
CLAIM_KEYS = ('scoped_warrant', 'scoped_sufficiency')


def _source_plan(profile, target, receipt):
    """A publisher needs both live attestations. A law token never counts as a source."""
    engine = profile['engine']
    ledger = engine.ledger
    checked = {}
    required = frozenset(es.SOURCE_WITNESSES)
    pool = []
    for identity in es.SOURCE_IDS:
        checks = {}
        origin = None
        for kind in ('provenance', 'entailment'):
            key = identity + ':' + kind
            spec = profile['witnesses'][key]
            row = ledger.records.get(key)
            if (row is None or row.kind != 'FACT' or row.node != spec['node']
                    or row.source != spec['source'] or row.source_revision != spec['source_revision']
                    or row.scope != es.SCOPE or not ledger.valid(EvidenceRef(key, row.revision))
                    or not es.check_witness(profile, key)):
                continue
            source = es.inspect_source(identity, frame=row.scope, source_revision=row.source_revision)
            if not source['semantic_entailment_checked']:
                continue
            origin = source['publisher_group']
            checks[key] = row.revision
        checked.update(checks)
        if checks:
            # Distinct roles attest one publisher. Pin the *entire* revision vector below.
            covers = frozenset(checks)
            compared = (len(checks) == 2 and es.CLAIM['subject_case'] == 'nominative'
                        and es.CLAIM['predicate_case'] == 'accusative')
            pool.append(Witness(EvidenceRef(origin, ledger.version), origin, es.SOURCE_SHA256,
                                covers, ceil=2, cost=1, depth=1, external=True, not_derived=True,
                                scope_ok=True, hash_ok=True, model_generated=False, approved=True, live=True,
                                favours=frozenset([RIVAL]) if compared else frozenset()))
    # Bind both publishers to ONE current derivation, never union rival branches.
    path_ok = any(required <= {ref['id'] for ref in path if checked.get(ref['id']) == ref['revision']}
                  for path in receipt['positive_supports'])
    record_hash = digest([VERSION, es.SCOPE, target, es.CLAIM, engine.law_commitment])
    result = assess(required, pool, proposer='installed:fde-proposal', record_hash=record_hash,
                    rivals=frozenset([RIVAL]), direct=path_ok, previous=path_ok,
                    opposition=receipt['value']['f'])
    result.update(source_revisions=checked, claim_hash=record_hash, source_sha256=es.SOURCE_SHA256,
                  unit='publisher_group@ledger_version', one_path_verified=path_ok,
                  rival={'id': RIVAL, 'subject_case': 'accusative', 'predicate_case': 'nominative'},
                  scope='reviewed teaching rule only, conditional on the two installed premises')
    questions = {'provenance': 'هل طابق المقتطف بصمة المصدر وموضعه في هذه النسخة؟',
                 'entailment': 'هل يشهد المقتطف لرفع الاسم ونصب الخبر في الاستعمال الناقص المقيّد؟'}
    result['requests'] = [dict(witness=key, source=key.rsplit(':', 1)[0],
                               question_ar=questions[key.rsplit(':', 1)[1]],
                               operation='RECHECK_SOURCE_AND_REVIEW_CURRENT_REVISION')
                          for key in result['missing']]
    return result


def rank(profile, target_id, receipt):
    state = receipt['value']['name']
    row = dict(state=state, action='CONFLICT' if state == 'B' else 'DEFER',
               reason='SIGNED_CONFLICT' if state == 'B' else
               'EXTERNAL_COMPARISON_MISSING' if state in ('T', 'F') else 'SUPPORT_MISSING',
               can_adopt=False)
    if profile['metadata']['profile_id'] == es.PROFILE_ID and target_id in CLAIM_KEYS:
        plan = _source_plan(profile, target_id, receipt)
        row.update(plan=plan, action=plan['action'],
                   reason='EXPLICIT_CASE_CONTRAST' if plan['action'] == 'PREFERRED' else
                   'OPPOSING_SUPPORT' if plan['opposition'] else 'INCOMPLETE_EXTERNAL_PATH')
    return row


def _residual(engine, plans):
    def item(need):
        return dict(kind=need.kind, node=node_data(need.node) if need.node else None, rule=need.rule_id)
    return dict(alternatives=[sorted((item(n) for n in plan), key=digest) for plan in plans],
                minimum_structural_size=min(map(len, engine.executable_plans(plans)), default=None))


def project(profile, graph, target_id, target_receipt):
    """Match canonical graph rows by index. Keep every owner's signed receipt intact."""
    engine = profile['engine']
    if digest(target_receipt) != digest(receipt_data(engine.evaluate(profile['nodes'][target_id]))):
        raise Rejected('Target differs from current owner receipt')
    labels = {n: key for key, n in profile['nodes'].items()}
    targets = [node_from(row['target']['formula']['node']) for row in graph['nodes']]
    targets.extend(RelationTarget(row['rule_id']) for row in graph['relations'])
    nodes, relations = [], []
    for row, target in zip(graph['nodes'] + graph['relations'], targets, strict=True):
        positive = engine.missing_sets(target)
        negative = engine.missing_sets(target, False)
        relation = isinstance(target, RelationTarget)
        key = target.rule_id if relation else labels.get(target)
        status = rank(profile, None if relation else key, row)
        (relations if relation else nodes).append(dict(key=key, **status,
            positive=_residual(engine, positive), negative=_residual(engine, negative)))
    if engine.ledger.version != graph['ledger_version'] or engine.law_commitment != graph['law_commitment']:
        raise Rejected('Stale evidence graph')
    return dict(schema=VERSION, ledger_version=engine.ledger.version, law_commitment=engine.law_commitment,
                target=rank(profile, target_id, target_receipt), nodes=nodes, relations=relations,
                residual_unit='distinct signed FACT or RULE needs, separate from publisher cost',
                authority='PROPOSALS_ONLY', external_authorization=False, weights_promoted=False,
                world_truth_established=False)
