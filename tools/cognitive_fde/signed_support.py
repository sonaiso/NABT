"""Conditional certificate over the installed meaning owner and exact signed atoms.

The native checker validates the finite request. It cannot authenticate premises,
prove raw Arabic interpretation, or admit current state without the NTP owner.
"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tools.grammar_catalog import semantic_projection as current
from tools.evidence_lifecycle_v1 import ResourceLimit
owner = current.owner
ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 1048576

def propose(request):
    original = current.project_request(deepcopy(request))
    if original['owner_result']['complete_proposal'] is not True:
        raise ValueError('EXACT_CLOSED_OWNER_PROPOSAL_REQUIRED')
    traces = original['candidate_traces']
    requirements = [{'role':'premise','atom':g['atom']} for row in traces for g in row['guards']]
    # Reuse the installed local judgment numbering. Its value alone is NOT a
    # support identity: scope and polarity must remain part of the key.
    encoded_requirements, encoded_known = owner._encode_symbols(requirements, request['known'])
    raw = deepcopy(request['known']) + [r['atom'] for r in requirements]
    encoded = encoded_known + [r['atom'] for r in encoded_requirements]
    raw += [current.opposite(a) for a in raw]
    encoded += [{**a,'positive':not a['positive']} for a in encoded]
    table=[];seen={}
    for a,e in zip(raw,encoded,strict=True):
        key=(e['value'],e['positive'],e['scope'])
        if key not in seen:
            seen[key]=len(table);table.append(a)
    positions={owner.canonical_json(a):i for i,a in enumerate(table)}
    def ids(atoms):return [positions[owner.canonical_json(a)] for a in atoms]
    rows=[]
    for trace in traces:
        rows.append({'candidate':deepcopy(trace['candidate']),
            'required_atoms':[deepcopy(g['atom']) for g in trace['guards']],
            'required_support':ids([g['atom'] for g in trace['guards']]),
            'missing_support':ids(trace['missing_atoms']),
            'blocked_support':ids(trace['blocked_atoms']),
            'add_only_support':None if trace['add_only_minimal_completion'] is None else ids(trace['add_only_minimal_completion']),
            'ready':trace['ready']})
    return {'table':table,'known_support':ids(request['known']),'rows':rows}

def verify(request, certificate):
    """Internal native check against an independently retained owner request."""
    wire = owner.canonical_json({'schema': 'nabt.signed-support.request.v1', 'request': request, 'certificate': certificate}) + '\n'
    if len(wire.encode('utf-8')) > MAX_BYTES:
        raise ResourceLimit('Signed support request exceeds one MiB')
    try:
        result = subprocess.run([str(ROOT / 'formal/.lake/build/bin/linguisticTruth')],
                                input=wire, text=True, capture_output=True, timeout=60, check=False)
    except subprocess.TimeoutExpired as error:
        raise ResourceLimit('Signed support native timeout') from error
    except FileNotFoundError as error:
        raise ValueError('Required installed linguisticTruth checker is unavailable') from error
    if result.returncode:
        raise ValueError('Signed support native check failed: ' + result.stderr[-1024:])
    checked = json.loads(result.stdout)
    if type(checked) is not dict:
        raise ValueError('Signed support native response must be an object')
    if checked.get('status') == 'RESOURCE_LIMIT':
        raise ResourceLimit('Signed support native budget exceeded')
    if type(checked.get('accepted')) is not bool:
        raise ValueError('Signed support native checker did not return a decision')
    accepted = checked['accepted']
    expected = {
        'schema': 'nabt.signed-support.checked-output.v2',
        'status': 'CHECKED_CONDITIONAL_CERTIFICATE',
        'accepted': accepted,
        'candidate_count': len(request['proposed']),
        'row_count': len(certificate['rows']),
        'verified': {'ready': [r['ready'] for r in certificate['rows']],
                     'add_only_available': [r['add_only_support'] is not None for r in certificate['rows']]}
                    if accepted else None,
        'scope': 'FINITE_TYPED_REQUEST_CERTIFICATE_NOT_GENERAL_PYTHON_REFINEMENT',
        'ledger_freshness_verified': False, 'raw_source_binding_verified': False,
        'world_truth': False, 'ntp_admission': False,
    }
    if owner.canonical_json(checked) != owner.canonical_json(expected):
        raise ValueError('Signed support native response contract differs')
    return checked

def check_for_owner(request):
    certificate = propose(request)
    checked = verify(request, certificate)
    if not checked['accepted']:
        raise ValueError('Installed signed support proposal rejected by Lean')
    return {'certificate': certificate, 'checked': checked}
