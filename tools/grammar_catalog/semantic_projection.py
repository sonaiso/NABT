"""Internal projection over NABT's installed LinguisticTruth owner.

No parser, source database, proof registry or native verifier is introduced.
`project_request` is a conditional pure calculation, never external admission.
`run_source_request` obtains fresh evidence from the original owner; external
consumers must still use the sole NTP boundary with an independent request.
"""
from copy import deepcopy
from hashlib import sha256
from tools.linguistic_truth import calculus as owner
from nabt.cognitive_fde.core import Atom, Node, Stage, EvidenceRef, Ledger
from nabt.cognitive_fde.fde import FDEValue

SCHEMA = 'nabt.lafz-semantic-projection.v1'
CEILING = 'CONDITIONAL_SOURCE_USE_NOT_WORLD_TRUTH'

def opposite(atom):
    return {**atom, 'positive': not atom['positive']}

def _binding(frame):
    occurrence = frame['occurrence']
    raw = occurrence['raw'].encode('utf-8', 'strict')
    start, end = occurrence['start_byte'], occurrence['end_byte']
    if not 0 <= start < end <= len(raw):
        raise ValueError('INVALID_OCCURRENCE_SPAN')
    raw[:start].decode('utf-8', 'strict'); raw[start:end].decode('utf-8', 'strict')
    if occurrence['revision'] != sha256(raw).hexdigest():
        raise ValueError('SOURCE_REVISION_DIFFERS')
    return {'source': occurrence['source'], 'revision': occurrence['revision'],
            'span': [start, end], 'surface': raw[start:end].decode(),
            'time': occurrence['time'], 'referent': occurrence['referent'],
            'context': occurrence['context'], 'convention': frame['convention']}

def _used(frame, sense, positive):
    return {'value': {'kind': 'used', 'frame': frame, 'sense': sense},
            'positive': positive, 'scope': frame['occurrence']['context']}

def project_request(request):
    """Preserve original finite alternatives; add only a scoped uniqueness guard.

    Known atoms are explicit model premises. This entry neither authenticates
    them nor claims actual speaker intent, general Arabic closure or native replay.
    """
    request = deepcopy(request)
    checked = owner.evaluate_request(request)
    binding = _binding(request['frame'])
    result = {'schema': SCHEMA, 'authority': 'INTERNAL_CONDITIONAL_PROJECTION_NOT_NTP_ADMISSION',
              'ceiling': CEILING, 'binding': binding, 'owner_result': checked,
              'native_checked': False, 'grammar_path_certified': False,
              'speaker_intent_in_world_established': False, 'world_truth_established': False,
              'all_arabic_complete': False, 'sense_claims': [], 'candidate_traces': []}
    if checked['status'] != 'CHECKED':
        return {**result, 'status': checked['status']}
    if checked['complete_proposal'] is not True:
        return {**result, 'status': 'DEFER_SCOPE_NOT_CLOSED'}
    keys = {owner.canonical_json(atom) for atom in request['known']}
    for row in checked['rows']:
        selected = row['candidate']
        requirements = [r['atom'] for r in owner.guard_requirements(request['frame'], selected)]
        rivals = []
        for other in request['proposed']:
            if other['intended_sense'] != selected['intended_sense']:
                rival = _used(request['frame'], other['intended_sense'], False)
                requirements.append(rival); rivals.append(other['intended_sense'])
        # Deduplicate only exact obligations; preserve all original candidate rows.
        requirements = list({owner.canonical_json(a): a for a in requirements}.values())
        states = []
        for atom in requirements:
            p = owner.canonical_json(atom) in keys
            n = owner.canonical_json(opposite(atom)) in keys
            states.append({'atom': atom, 'fde': FDEValue(p, n).name,
                           'positive': p, 'negative': n})
        blocked = [s['atom'] for s in states if s['negative']]
        missing = [s['atom'] for s in states if not s['positive']]
        ready = row['verdict'] == 'SUPPORTED_PREMISES' and not missing and not blocked
        trace = {'candidate': selected, 'owner_verdict': row['verdict'],
                 'all_alternatives_retained': True, 'rival_senses': rivals,
                 'guards': states, 'ready': ready, 'blocked_atoms': blocked,
                 'missing_atoms': missing, 'add_only_minimal_completion': None if blocked else missing,
                 'completion_scope': 'EXACT_CONJUNCTION_OF_THIS_FIXED_CANDIDATE_GUARDS_ONLY'}
        result['candidate_traces'].append(trace)
        if ready:
            claim = {'frame': deepcopy(request['frame']), 'sense_id': selected['intended_sense'],
                     'candidate': selected, 'ceiling': CEILING}
            result['sense_claims'].append(claim)
    senses = {c['sense_id'] for c in result['sense_claims']}
    if len(senses) > 1:
        raise RuntimeError('OWNER_UNIQUENESS_INVARIANT_BROKEN')
    if any(any(g['fde'] == 'B' for g in t['guards']) for t in result['candidate_traces']):
        result['status'] = 'CONFLICT'
    elif senses:
        result['status'] = 'CONDITIONAL_UNIQUE_SENSE'
    else:
        result['status'] = 'DEFER'
    return result

def known_from_ledger(ledger, atom_bindings):
    """Reuse the installed revision/review ledger; no second lifecycle policy.

    This is internal: atom_bindings are owner-installed exact typed obligations,
    not public client-supplied review grants or claims of source truth. The list
    is a current snapshot, not a durable receipt; consumers must replay after
    any ledger change rather than reassert cached known atoms as fresh evidence.
    """
    if not isinstance(ledger, Ledger):
        raise ValueError('INSTALLED_LEDGER_REQUIRED')
    version = ledger.version
    known = []
    for identity, atom in deepcopy(tuple(atom_bindings.items())):
        owner._atom(atom)
        e = ledger.records.get(identity)
        node = Node(Stage.INPUT, Atom(owner.canonical_json(atom['value']), (), atom['positive']), atom['scope'])
        if e is not None and e.kind == 'FACT' and e.node == node and ledger.valid(EvidenceRef(e.id, e.revision)):
            known.append(deepcopy(atom))
    if ledger.version != version:
        raise ValueError('LEDGER_CHANGED_DURING_PROJECTION')
    return known

def _occurrence_residuals(projected, *, occurrence_ref, trace_ref):
    """Occurrence-local diagnostics; a refuted rival is not a global gap.

    Keep each original candidate row, including duplicates. A conflicting guard
    remains reportable even when a clean local claim exists in the same trace.
    """
    residuals = []
    unresolved = not projected['sense_claims']
    binding = projected['binding']
    for ci, candidate in enumerate(projected['candidate_traces']):
        conflicts = [g['atom'] for g in candidate['guards'] if g['fde'] == 'B']
        if not conflicts and (not unresolved or candidate['ready']):
            continue
        missing, blocked = candidate['missing_atoms'], candidate['blocked_atoms']
        if not missing and not blocked:
            continue
        reason = ('CONFLICTING_SIGNED_PREMISES' if conflicts else
                  'REFUTED_SIGNED_PREMISES' if blocked else 'MISSING_SIGNED_PREMISES')
        residuals.append({'reason': reason, 'occurrence_ref': occurrence_ref,
            'trace_ref': trace_ref+'/candidate_traces/'+str(ci),
            'sense_id': candidate['candidate']['intended_sense'],
            'source_id': binding['source'], 'source_sha256': binding['revision'],
            'scope': binding['context'], 'byte_span': list(binding['span']),
            'missing_atoms': deepcopy(missing), 'blocked_atoms': deepcopy(blocked),
            'conflicted_atoms': deepcopy(conflicts),
            'add_only_minimal_completion': deepcopy(candidate['add_only_minimal_completion']),
            'completion_scope': candidate['completion_scope'],
            'diagnostic_scope': 'THIS_OCCURRENCE_AND_FIXED_CANDIDATE_ONLY',
            'grammar_license_inferred': False})
    if unresolved and not projected['candidate_traces']:
        residuals.append({'reason': 'OWNER_OCCURRENCE_NOT_READY',
            'projection_status': projected['status'], 'occurrence_ref': occurrence_ref,
            'trace_ref': trace_ref, 'source_id': binding['source'],
            'source_sha256': binding['revision'], 'scope': binding['context'],
            'byte_span': list(binding['span']),
            'diagnostic_scope': 'THIS_OCCURRENCE_ONLY', 'grammar_license_inferred': False})
    return residuals


def assess_from_owner(raw_utf8, source_id, usage_result, *, raw_projection=None, projection_request=None):
    """Internal adapter after fresh owner execution, not report authentication.

    The public NTP client cannot supply the owner report or its native flags.
    Bare source/occurrence binding establishes no grammar or meaning authority.
    """
    if type(raw_utf8) is not bytes or type(source_id) is not str or not source_id:
        raise ValueError('EXACT_RAW_SOURCE_REQUIRED')
    text = raw_utf8.decode('utf-8', 'strict'); revision = sha256(raw_utf8).hexdigest()
    original = deepcopy(usage_result)
    if original.get('source') != {'id': source_id, 'text': text, 'sha256': revision}:
        raise ValueError('OWNER_SOURCE_BINDING_DIFFERS')
    report = original['owner_report']
    report_digest = sha256(owner.canonical_json(report).encode()).hexdigest()
    if original.get('owner_report_sha256') != report_digest:
        raise ValueError('OWNER_REPORT_DIGEST_DIFFERS')
    projection_verified = False
    if raw_projection is not None or projection_request is not None:
        from nabt import lafz_raw_cells
        if type(projection_request) is not dict or projection_request.get('source_id') != source_id:
            raise ValueError('INDEPENDENT_PROJECTION_REQUEST_REQUIRED')
        if not lafz_raw_cells.verify_receipt(raw_projection, raw_utf8, **projection_request):
            raise ValueError('RAW_PROJECTION_REPLAY_DIFFERS')
        projection_verified = True
    output = {'schema': SCHEMA, 'owner_bridge_report': original,
              'owner_bridge_report_sha256': sha256(owner.canonical_json(original).encode()).hexdigest(),
              'status': 'DEFER', 'owner_status': original['status'],
              'sense_claims': [], 'projection_traces': [],
              'unlinked_source_claims': [], 'Residuals': [],
              'raw_projection_replayed': projection_verified,
              'raw_projection': deepcopy(raw_projection),
              'NoInheritanceBeforeClosure': 'GRAMMAR_LICENSE_NOT_ESTABLISHED_BY_ENCODING',
              'ceiling': CEILING, 'world_truth_established': False,
              'speaker_intent_in_world_established': False, 'grammar_path_certified': False,
              'native_checked': report.get('native_checked') is True,
              'external_admission': 'REQUIRES_NTP_INDEPENDENT_REQUEST_REPLAY'}
    if (report.get('native_checked') is not True or report.get('acquisition_scan_complete') is not True
            or report.get('context', {}).get('profile_id') is None):
        output['status'] = original['status']
        output['Residuals'] = [{'reason': original.get('reason', 'OWNER_WITNESS_OR_CONVENTION_UNAVAILABLE')}]
        return output
    if report.get('source') != {'source_id': source_id, 'raw_text': text,
                                'sha256': revision, 'bytes': len(raw_utf8)}:
        raise ValueError('OWNER_RAW_SOURCE_DIFFERS')
    for oi, occurrence in enumerate(report['occurrences']):
        req = occurrence['native_request']
        if req['frame']['occurrence']['source'] != source_id or req['frame']['occurrence']['raw'] != text:
            raise ValueError('NONLOCAL_OWNER_OCCURRENCE')
        projected = project_request(req)
        if owner.canonical_json(occurrence['native_result']) != owner.canonical_json(projected['owner_result']):
            raise ValueError('OWNER_NATIVE_RESPONSE_DIFFERS')
        if ([row['candidate'] for row in occurrence['candidates']] !=
                [row['candidate'] for row in projected['owner_result']['rows']]):
            raise ValueError('OWNER_CANDIDATE_INVENTORY_DIFFERS')
        output['projection_traces'].append(projected)
        trace_ref = '/projection_traces/'+str(len(output['projection_traces'])-1)
        occurrence_ref = '/owner_bridge_report/owner_report/occurrences/'+str(oi)
        output['Residuals'].extend(_occurrence_residuals(projected,
            occurrence_ref=occurrence_ref, trace_ref=trace_ref))
        ready_rows = [ci for ci, row in enumerate(projected['candidate_traces']) if row['ready']]
        for claim_index, claim in enumerate(projected['sense_claims']):
            pointers = {'/owner_report/occurrences/'+str(oi)+'/candidates/'+str(ci)
                        for ci,row in enumerate(occurrence['candidates']) if row['candidate'] == claim['candidate']}
            alignment_gaps = []
            exact_application_found = False
            for ai, app in enumerate(original['applications']):
                if not (app['accepted'] is True and app['frame'] == claim['frame']
                        and app['owner_result_ref'] in pointers and app['owner_report_sha256'] == report_digest
                        and app['source_id'] == source_id and app['source_sha256'] == revision):
                    continue
                alignment = app.get('identity_alignment', {}).get('status')
                span = claim['frame']['occurrence']
                if alignment == 'SCOPED_EDITORIAL_ALIGNMENT':
                    alignment_gaps.append({'reason': 'MISSING_EXACT_OWNER_SENSE_ALIGNMENT',
                        'occurrence_ref': occurrence_ref,
                        'trace_ref': trace_ref+'/candidate_traces/'+str(ready_rows[claim_index]),
                        'claim_ref': trace_ref+'/sense_claims/'+str(claim_index),
                        'application_ref': '/owner_bridge_report/applications/'+str(ai),
                        'owner_candidate_ref': '/owner_bridge_report'+app['owner_result_ref'],
                        'sense_id': claim['sense_id'], 'source_id': source_id,
                        'source_sha256': revision, 'scope': span['context'],
                        'byte_span': [span['start_byte'], span['end_byte']],
                        'alignment_status': alignment,
                        'required_alignment_status': 'EXACT_EXISTING_OWNER_ID',
                        'diagnostic_scope': 'THIS_OCCURRENCE_AND_OWNER_APPLICATION_ONLY',
                        'grammar_license_inferred': False})
                    continue
                if (alignment == 'EXACT_EXISTING_OWNER_ID'
                        and app['concept_reference']['owner']['sense_id'] == claim['sense_id']):
                    exact_application_found = True
                    matches = ([o for o in raw_projection['occurrences']
                        if o['byte_start'] == span['start_byte'] and o['byte_end'] == span['end_byte']
                        and o['source_text'].encode('utf-8') == raw_utf8[span['start_byte']:span['end_byte']]]
                        if projection_verified else [])
                    if len(matches) == 1 and matches[0]['status'] == 'PROJECTED_LOCAL':
                        output['sense_claims'].append({**claim, 'raw_occurrence_key': matches[0]['key'],
                            'carrier_link_status': 'EXACT_ENCODING_OCCURRENCE_ONLY'})
                    else:
                        output['unlinked_source_claims'].append(claim)
                        output['Residuals'].append({'sense_id': claim['sense_id'],
                            'byte_span': [span['start_byte'], span['end_byte']],
                            'reason': 'MISSING_EXACT_PROJECTED_OCCURRENCE',
                            'grammar_license_inferred': False})
                    break
            if not exact_application_found:
                output['Residuals'].extend(alignment_gaps)
    if (original['status'] == 'CONFLICT' or
            any(p['status'] == 'CONFLICT' for p in output['projection_traces'])):
        output['status'] = 'CONFLICT'
    elif output['sense_claims']:
        output['status'] = 'SCOPED_SOURCE_SENSE_CLAIMS'
    return output


def run_source_request(request):
    """Fresh original owner; exact cell linkage still needs a projection request."""
    from tools.grammar_catalog import usage_witness
    original = usage_witness.run(request)
    return assess_from_owner(original['source']['text'].encode('utf-8'), original['source']['id'], original)
