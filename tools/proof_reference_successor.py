"""Exact v9 inverse for the compiled-proof selector and two lineage readers.

The current 111-file runtime, oracle scores and workflow commands stay pinned.
Only the three reviewed text files can be inverted to the archived v8 bytes.
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIOR = 'evidence/lafz_binary_bridge_v2/oracle_dependency_freeze_v8.json'
PRIOR_SHA = '78effbd4055d7965f7be6f2acd15313f337943fe6e65a02fef219992f597b5f6'
ARCHIVE = 'evidence/fde_evidence_rank_v1/proof_selector_lineage.json'
ARCHIVE_SHA = '657011fd583c002f40abd5e2dbd7b036c5ad760650d207962c321b4241371ba6'
SELECTOR = 'integrations/current_proof_references.mk'
PATHS = frozenset((SELECTOR, 'tools/ci_budget_successor.py', 'tools/interpretive_links_regression.py'))


def _read(path):
    full = ROOT / path
    if full.resolve() != full or not full.is_file():
        raise ValueError('Missing or redirected proof selector dependency')
    return full.read_bytes()


def _pinned(path, expected):
    raw = _read(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError('Unexpected selector migration bytes for ' + path)
    return json.loads(raw)


def predecessor_bytes(name, raw):
    if name not in PATHS:
        return raw
    archive = _pinned(ARCHIVE, ARCHIVE_SHA)
    if set(archive) != PATHS or type(raw) is not bytes or sha256(raw).hexdigest() != archive[name]['after']:
        raise ValueError('Unapproved proof selector successor or rollback: ' + name)
    prior = archive[name]['before'].encode('utf-8')
    rows = _pinned(PRIOR, PRIOR_SHA)['files']
    if {'path': name, 'bytes': len(prior), 'sha256': sha256(prior).hexdigest()} not in rows:
        raise ValueError('Unrecognized selector predecessor')
    if name == SELECTOR:
        old = b'NABT_PROOF_REFERENCE_DIR ?= evidence/lafz_binary_bridge_v2/integration\n'
        new = b'NABT_PROOF_REFERENCE_DIR ?= evidence/fde_evidence_rank_v1/integration\n'
        if prior.count(old) != 1 or prior.replace(old, new, 1) != raw:
            raise ValueError('Only the compiled proof reference directory may change')
    return prior


def dependencies():
    """Re-establish every v8 row, including both modified migration readers."""
    prior = _pinned(PRIOR, PRIOR_SHA)
    names = set()
    for row in prior['files']:
        name = row['path']
        data = predecessor_bytes(name, _read(name))
        if row != {'path': name, 'bytes': len(data), 'sha256': sha256(data).hexdigest()}:
            raise ValueError('Retained v8 dependency changed: ' + name)
        names.add(name)
    return names | {PRIOR, ARCHIVE, 'tools/proof_reference_successor.py', 'tests/test_proof_reference_successor.py'}
