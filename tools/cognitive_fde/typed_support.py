"""Signed support diagnostic over the one installed, replayed FDE owner.

Exact source-bound atoms and complete signed support families are retained.
The native certificate checks finite guards and gaps, not semantic adoption,
external premise truth, or independent current-state freshness.
"""
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from tools.linguistic_truth import runtime
from tools.linguistic_truth.sources import build_inventory
from tools.grammar_catalog import semantic_projection
from nabt.cognitive_fde.core import EvidenceRef, node_data
from nabt.cognitive_fde.fde import receipt_data

PROFILE = 'linguistic.asad.figurative.v1'
SUPPORTED_PROFILES = (PROFILE, 'linguistic.asad.conflict.v1')
BRIDGE = 'PROPOSED_TYPED_EXISTING_OWNER_BINDING_V1'

def wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)

def digest(value):
    return hashlib.sha256(wire(value).encode()).hexdigest()

def require(test, message):
    if not test:
        raise ValueError(message)

def profile_identity(profile):
    return {'metadata': profile['metadata'],
            'witnesses': {k: {**v, 'node': node_data(v['node'])}
                          for k, v in profile['witnesses'].items()},
            'nodes': {k: node_data(v) for k, v in profile['nodes'].items()},
            'target': profile['target'],
            'law_commitment': profile['engine'].law_commitment}

def _current_receipt(engine, node):
    receipt = engine.evaluate(node)
    require(engine.verify_receipt(receipt), 'CURRENT_OWNER_RECEIPT_REQUIRED')
    for polarity, families in ((True, receipt.positive_supports),
                               (False, receipt.negative_supports)):
        for support in families:
            require(engine.verify_support(node, support, polarity),
                    'COMPLETE_CURRENT_SUPPORT_FAMILY_REQUIRED')
    return receipt, receipt_data(receipt)

def _snapshot(profile):
    engine = profile['engine']
    return {'ledger_version': engine.ledger.version,
            'ledger_events': engine.ledger.events,
            'records': {k: _evidence_data(v) for k, v in engine.ledger.records.items()},
            'policy': [list(grant) for grant in sorted(engine.ledger.policy.grants)],
            'law_commitment': engine.law_commitment}

def _evidence_data(evidence):
    """Preserve exact fields using the owner's strict JSON node representation."""
    result = asdict(evidence)
    result['node'] = node_data(evidence.node) if evidence.node is not None else None
    return result

def project(profile, validated_request, source_identity, owner_result):
    """Read one replayed owner state; no events, approval, or profile creation.

    These arguments are internal owner values. The public NTP input cannot
    provide them, a certificate, a source identity, or an authority override.
    """
    from .owner import validate
    independent = validate(validated_request)
    require(independent['profile'] in SUPPORTED_PROFILES, 'EXACT_INSTALLED_PROFILE_REQUIRED')
    require(independent['profile'] == profile['metadata']['profile_id'], 'OWNER_PROFILE_DIFFERS')
    require(type(source_identity) is str and wire(profile_identity(profile)) == source_identity,
            'PINNED_OWNER_SOURCE_OR_BINDING_DIFFERS')
    require(independent == owner_result['request'], 'INDEPENDENT_REQUEST_DIFFERS')
    require(owner_result['event_replay_equal'] is True and
            owner_result['ledger_events'] == profile['engine'].ledger.events,
            'EXACT_REPLAYED_OWNER_REQUIRED')
    require(owner_result['graph'] == profile['engine'].graph_snapshot(tuple(profile['nodes'].values())),
            'OWNER_GRAPH_DIFFERS')
    before = _snapshot(profile)
    engine = profile['engine']; meta = profile['metadata']
    actual = meta['existing_owner_report']
    require(actual['native_checked'] is True and actual['acquisition_scan_complete'] is True,
            'ORIGINAL_SOURCE_ACQUISITION_NOT_CHECKED')
    require(len(actual['occurrences']) == 1, 'EXACT_SINGLE_OCCURRENCE_REQUIRED')
    occurrence = actual['occurrences'][0]
    template = deepcopy(occurrence['native_request'])
    binding = semantic_projection._binding(template['frame'])
    require(actual['source']['raw_text'] == template['frame']['occurrence']['raw'] and
            actual['source']['sha256'] == binding['revision'] and
            actual['source']['source_id'] == binding['source'], 'EXACT_SOURCE_REQUIRED')
    inventory = build_inventory()
    designations, relations = runtime._native_ledger(inventory)
    require(template['designations'] == designations and template['relations'] == relations,
            'ORIGINAL_TEMPLATE_INVENTORY_DIFFERS')
    require(actual['inventory_sha256'] == meta['source_inventory_sha256'], 'SOURCE_INVENTORY_DIFFERS')
    require(template['frame']['convention'] == 'linguistic', 'EXACT_CONVENTION_REQUIRED')
    nodes, witnesses = profile['nodes'], profile['witnesses']
    receipts = {key: _current_receipt(engine, node) for key, node in nodes.items()}
    bindings = []; known = {}
    full_graph = engine.graph_snapshot(tuple(nodes.values()))

    def add(witness_id, atom, conversion, source_relation_id=None):
        witness = witnesses[witness_id]; node = witness['node']
        receipt, data = _current_receipt(engine, node)
        evidence = engine.ledger.records.get(witness_id)
        eligible = bool(evidence is not None and evidence.kind == 'FACT' and
                        evidence.node == node and evidence.source == witness['source'] and
                        evidence.source_revision == witness['source_revision'] and
                        engine.ledger.valid(EvidenceRef(evidence.id, evidence.revision)))
        if evidence is not None:
            require(evidence.node == node and evidence.kind == 'FACT' and
                    evidence.source == witness['source'] and
                    evidence.source_revision == witness['source_revision'],
                    'CURRENT_WITNESS_IDENTITY_DIFFERS')
        supports = data['positive_supports'] if eligible else []
        require(not eligible or bool(supports), 'LIVE_FACT_WITHOUT_OWNER_SUPPORT')
        # These mapped targets are INPUT nodes. Each signed direction must
        # resolve to the real source witness of that direction, not merely
        # appear in a descriptive negative-support field.
        opposite = semantic_projection.opposite(atom)
        polarity_provenance = []
        for direction, families, target_node, signed in (
                ('positive', supports, node, atom),
                ('negative', data['negative_supports'], node.opposite(), opposite)):
            source_refs = []
            for family in families:
                for ref in family:
                    e = engine.ledger.records[ref['id']]
                    installed = witnesses.get(e.id)
                    require(installed is not None and e.kind == 'FACT' and
                            e.node == target_node == installed['node'] and
                            e.source == installed['source'] and
                            e.source_revision == installed['source_revision'] and
                            engine.ledger.valid(EvidenceRef(ref['id'],ref['revision'])),
                            'SIGNED_SUPPORT_SOURCE_IDENTITY_DIFFERS')
                    source_refs.append({'ref':deepcopy(ref),'source_binding':deepcopy(installed['source_binding'])})
            if families:
                # Reuse the exact atom produced by the original source owner,
                # including its used/excludes conversion. The current Ledger
                # alone determines whether that atom is retained now.
                matches=[a for a in template['known'] if wire(a)==wire(signed)]
                require(len(matches)==1,'ORIGINAL_OWNER_SIGNED_CONVERSION_REQUIRED')
                known[wire(signed)]=deepcopy(matches[0])
            polarity_provenance.append({'direction_relative_to_original_node':direction,
                                       'signed_atom':deepcopy(signed),'support_families':deepcopy(families),
                                       'current_source_refs':source_refs})
        bindings.append({'witness_id': witness_id, 'original_node': node_data(node),
               'node_scope': node.scope, 'signed_scope': atom['scope'],
               'signed_atom': deepcopy(atom), 'bridge_law': BRIDGE,
               'bridge_law_admitted': False, 'conversion': conversion,
               'source_relation_id': source_relation_id,
               'source_binding': deepcopy(witness['source_binding']),
               'evidence_record': _evidence_data(evidence) if evidence else None,
               'current': eligible, 'owner_receipt': data,
               'all_positive_support_families': supports,
               'all_negative_support_families': data['negative_supports'],
               'polarity_provenance':polarity_provenance})

    scope = template['frame']['occurrence']['context']
    designated = {d['id']: d for d in designations}
    for identity, witness in witnesses.items():
        sb = witness['source_binding']; kind = sb['kind']
        if kind == 'source_designation_report':
            rec = sb['record']; d = designated[rec['designation_id']]
            require(witness['node'].atom.args[1] == d['sense'] == rec['sense_id'],
                    'DESIGNATION_SENSE_IDENTITY_DIFFERS')
            add(identity, runtime._known('established', scope=scope, designation=d),
                'ORIGINAL_NATIVE_LEDGER_EXACT_DESIGNATION_PROJECTION')
        elif kind == 'source_relation_report':
            rec = sb['record']
            require(witness['node'].atom.args[1] == rec['relation_id'], 'RELATION_ID_DIFFERS')
            rows = [r for r in relations if r['designation']['id'] == rec['designation_id'] and
                    r['target_sense'] == rec['target_sense_id'] and r['kind'] == rec['kind']]
            require(len(rows) == 1, 'UNIQUE_SOURCE_RELATION_PROJECTION_REQUIRED')
            add(identity, runtime._known('related', scope=scope, relation=rows[0]),
                'ORIGINAL_NATIVE_LEDGER_EXACT_RELATION_PROJECTION', rec['relation_id'])
        elif kind == 'native_checked_usage':
            p = sb['premise']
            require(sb['native_checked'] is True and p in actual['acquired_premises'] and
                    sb['native_request_sha256'] == digest(template) and
                    sb['native_result_sha256'] == digest(occurrence['native_result']),
                    'SOURCE_PREMISE_REPLAY_BINDING_DIFFERS')
            require(witness['node'].atom.args[1] == p['sense_id'] and
                    witness['node'].atom.positive is p['positive'], 'USAGE_POLARITY_OR_SENSE_DIFFERS')
            add(identity, runtime._known('used', scope=scope, frame=template['frame'],
                                        sense=p['sense_id'], positive=p['positive']),
                'EXACT_SOURCE_FRAME_SENSE_AND_POLARITY')
            # The SAME source EvidenceRef supports used-negative and excludes-positive.
            for d in designations:
                if d['sense'] == p['sense_id'] and any(c['designation'] == d for c in template['proposed']):
                    add(identity, runtime._known('excludes', scope=scope, frame=template['frame'],
                                                designation=d, positive=not p['positive']),
                        'ORIGINAL_RUNTIME_EXPLICIT_USED_TO_EXCLUDES_OPPOSITE_POLARITY')

    request = deepcopy(template); request['known'] = list(known.values())
    projection = semantic_projection.project_request(request)
    from .signed_support import check_for_owner
    checked_support = check_for_owner(request)
    require([r['candidate'] for r in projection['candidate_traces']] == template['proposed'],
            'OWNER_ALTERNATIVES_CHANGED')
    source_clean = receipts['surface'][0].value.uncontested
    convention_clean = receipts['convention'][0].value.uncontested
    candidates = []
    for index, trace in enumerate(projection['candidate_traces']):
        candidate = trace['candidate']; sense = candidate['intended_sense']
        target_key = 'judgment:' + sense
        require(target_key in receipts, 'CANDIDATE_WITHOUT_EXISTING_OWNER_JUDGMENT')
        judgment, data = receipts[target_key]
        eligible = bool(trace['ready'] and source_clean and convention_clean and judgment.value.uncontested)
        candidates.append({'index': index, 'candidate': deepcopy(candidate),
                           'signed_guard_ready_diagnostic': trace['ready'],
                           'owner_judgment_receipt': data,
                           'surface_receipt': receipts['surface'][1],
                           'convention_receipt': receipts['convention'][1],
                           'owner_witness_completion': engine.completion_report(nodes[target_key]),
                           'proposed_local_ready': eligible, 'semantic_license': False})
    unknown = []
    for atom in template['known']:
        if wire(atom) in known: continue
        matching = [r for r in bindings if any(wire(p['signed_atom']) == wire(atom)
                                              for p in r['polarity_provenance'])]
        unknown.append({'atom': deepcopy(atom),
                        'reason': 'SOURCE_WITNESS_NOT_CURRENT' if matching else 'NO_INSTALLED_FACT_WITNESS',
                        'required_by_candidate_indices': [i for i, t in enumerate(projection['candidate_traces'])
                            if any(wire(g['atom']) == wire(atom) for g in t['guards'])]})
    require(before == _snapshot(profile) and source_identity == wire(profile_identity(profile)),
            'OWNER_CHANGED_DURING_PROJECTION')
    return {'schema': 'nabt.signed-support.typed-owner-diagnostic.v1',
            'status': 'CHECKED_CONDITIONAL_DIAGNOSTIC_NOT_ADOPTED',
            'replay_mode': 'HISTORICAL_REQUEST_REPLAY',
            'independent_owner_request': independent,
            'source_identity_sha256': hashlib.sha256(source_identity.encode()).hexdigest(),
            'current_scenario_snapshot': before,
            'original_native_request': template, 'request': request,
            'source_binding': binding, 'bindings': bindings,
            'unknown_original_premises': unknown,
            'all_owner_node_and_relation_supports': full_graph,
            'projection': projection, 'signed_support': checked_support,
            'candidate_gates': candidates,
            'gap_scopes': {'projection_missing_atoms': 'ATOM_SET_COMPLETION_FOR_FIXED_CANDIDATE_GUARDS',
                           'owner_witness_completion': 'EXISTING_FDE_FACT_RULE_SUPPORT_COMPLETION',
                           'atom_count_equals_witness_count': False,
                           'cross_model_minimum_equivalence_proved': False},
            'open_obligations': ['BRIDGE_LAW_ADOPTION',
                                 'INDEPENDENT_CURRENT_OWNER_IDENTITY_REVISION',
                                 'WHOLE_PYTHON_LEAN_REFINEMENT', 'EXTERNAL_PREMISE_TRUTH'],
            'verified_semantic_values': None, 'ntp_admission': False, 'semantic_license': False,
            'bridge_law_admitted': False, 'current_state_admission': False,
            'grammar_license': False, 'world_truth': False}

