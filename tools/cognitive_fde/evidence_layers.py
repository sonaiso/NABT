"""Read-only residuals over the installed A116-to-judgment curriculum.

The measurement contract supplies obligations, never occurrence testimony.
Minimality here is set inclusion for conjunctive gates, not minimum witness cost.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from nabt import alphabet, codec, phonological_modes
from nabt.cognitive_fde.core import Rejected, digest
from .evidence_law import VERSION, assess

_ROOT = Path(__file__).resolve().parents[2]
_STAGES = 'evidence/learning_completion_v1/stages.json'
_FRAMEWORK = 'evidence/cognitive_curriculum_v1/learning_framework.json'
_PINS = {
    _STAGES: '479767c5564f280f1831c864a1f3e7074526fd2a8fd12cd7e6f7358b2a759375',
    _FRAMEWORK: '6accc863edde5918292d37f2a738884abbdc46e7cb8a1b1cf114e4ab5718437a',
}
_AUDIO = ('independent_inventory', 'domain_coverage', 'occurrence_identity',
          'time_alignment', 'independent_quantity', 'independent_boundaries',
          'lean_preservation', 'runtime_conformance', 'ntp_replay')


def _source(name):
    path = _ROOT / name
    if path.resolve() != path or not path.is_file():
        raise Rejected('Missing or redirected curriculum contract')
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != _PINS[name]:
        raise Rejected('Changed curriculum contract')
    return json.loads(raw)


def _observations():
    """Recheck bounded owners. Neither observation licenses the whole stage."""
    cells = range(alphabet.ALPHABET_SIZE)
    passed = sum(codec.unpack_cells(codec.pack_cells([i])) == (i,) for i in cells)
    symbolic = phonological_modes.replay_policy()
    return {
        'L02': dict(alphabet=alphabet.ALPHABET_ID, singleton_roundtrips=passed,
                    total=len(cells), scope='FRAMED_CELL_IDENTITY_ONLY'),
        'L03': dict(law_id=symbolic['law_id'], sha256=phonological_modes.POLICY_SHA256,
                    source_spans_replayed=len(symbolic['passages']),
                    scope='SYMBOLIC_ONLY', annotation_status=symbolic['annotation_status']),
    }


def _gate(stage, obligations, prior, pool=()):
    sid = stage['id']
    parents = stage['prerequisites']
    blocked = [p for p in parents if not prior[p]['licensed']]
    local = {'objective:' + key for key in stage['objective_ids']}
    local.update('owner:' + o['id'] for o in obligations if sid in o['stage_ids'])
    if sid == 'L03':
        local.update('audio:' + key for key in _AUDIO)
    required = frozenset(sid + ':' + key for key in local)
    claim = digest([VERSION, _PINS, sid, sorted(required)])
    decision = assess(required, pool, proposer='installed:curriculum',
                      record_hash=claim, previous=not blocked)
    # A DAG may reach the same open prerequisite through several parents.
    # Expand each once. A child cannot discharge its parent's local atoms.
    missing = set(decision['missing'])
    for p in blocked:
        missing.update(prior[p]['minimal_missing'])
    if decision['tie']:
        missing.add(sid + ':resolve_tie')
    if not decision['can_adopt']:
        missing.add(sid + ':independent_adoption')
    licensed = (not blocked and not missing and decision['action'] == 'CERTAIN'
                and decision['can_adopt'] is True)
    return dict(id=sid, label_ar=stage['label_ar'], prerequisites=parents,
                objective_ids=stage['objective_ids'], blocked_by=blocked,
                claim_hash=claim, assessment=decision, action=decision['action'],
                minimal_missing=sorted(missing), licensed=licensed)


def curriculum_report():
    """No request fields, model outputs or labels are accepted as witnesses."""
    contract = _source(_STAGES)
    objectives = [o['id'] for o in _source(_FRAMEWORK)['objectives']]
    mapped = [o for s in contract['stages'] for o in s['objective_ids']]
    if sorted(mapped) != sorted(objectives) or len(set(mapped)) != len(mapped):
        raise Rejected('Curriculum objectives are not partitioned by stage')
    rows = {}
    for stage in contract['stages']:
        # completion_criteria has no full-path owner adapter for this domain.
        # Supplying a policy, output score or source path as evidence would be unsound.
        rows[stage['id']] = _gate(stage, contract['full_path_obligations'], rows)
    return dict(schema='nabt.evidence-curriculum.v1', law=VERSION,
                authority='OBLIGATION_INVENTORY_ONLY', source_sha256=dict(_PINS),
                owner_status='MISSING_FULL_PATH_OWNER_ADAPTER',
                measurement=contract['default_measurement_status'],
                stage_count=len(rows), objective_count=len(objectives),
                residual_unit='DISTINCT_CONJUNCTIVE_GATES', stages=list(rows.values()),
                observations=_observations(), independent_audio_licensed=rows['L03']['licensed'],
                root_pattern_licensed=rows['L05']['licensed'], weights_promoted=False)
