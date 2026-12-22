"""SLGE v1, lexical span proposals over the existing lossless Fiber116 tape.

Detected terminology can request review. It neither supplies testimony to
usul_ledger nor changes an existing owner or its complete alternatives.
"""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from unicodedata import normalize

from .operations import exact_terms

ROOT = Path(__file__).resolve().parents[2] / 'integrations/fiber116/slge'
MATRIX = ROOT / 'matrix.json'
MODEL = ROOT / 'readout.json'
MATRIX_PIN = 'ffeffb3cebd7ecd98f68ffe45289e35a00541f1b23417651985c4e5cf07a05d8'
MODEL_PIN = '940c1b37a933d553d5261c826682abcb14d2aa072fb9cd06bb473da762ea6a55'
# Remove vowel marks only for cue lookup. Never strip hamza or modify source offsets.
_MARKS = str.maketrans('', '', 'ًٌٍَُِّْـ')


def spelling(s):
    return normalize('NFC', s).translate(_MARKS)


def route(states):
    """Four states of one candidate route, with no client-side assertion path."""
    if type(states) not in (list, tuple) or not states or any(type(s) is not int or s not in {-1, 0, 1, 2} for s in states):
        raise ValueError('Invalid or empty evidence')
    if 2 in states:
        return 'CONFLICT'
    if -1 in states:
        return 'REFUTED_ROUTE'
    return 'PENDING' if 0 in states else 'SUPPORTED_ROUTE'


@lru_cache(maxsize=1)
def _load(matrix, model):
    if sha256(matrix).hexdigest() != MATRIX_PIN or sha256(model).hexdigest() != MODEL_PIN:
        raise ValueError('Unrecognized SLGE input')
    rows = {r['id']: r for r in json.loads(matrix)}
    trained = json.loads(model)
    if trained['matrix'] != MATRIX_PIN or trained['schema'] != 'nabt.slge15.cues.v1':
        raise ValueError('Unmatched SLGE training scope')
    return rows, trained['weights']


def windows(text, terms):
    raw = text.encode()
    for i, term in enumerate(terms):
        start = end = term['utf8_span'][0]
        words = []
        for t in terms[i:i + 4]:
            left, right = t['utf8_span']
            if words and not raw[end:left].decode().isspace():
                break
            end = right
            words.append(spelling(t['surface']))
            yield start, end, ' '.join(words)


def proposals(text, terms, weights):
    """Keep every supported occurrence, including overlapping and tied cues."""
    raw = text.encode()
    hits = []
    for left, right, phrase in windows(text, terms):
        for code, weight in weights.get(phrase, {}).items():
            if len(hits) >= 48:
                raise OverflowError('Span capacity')
            hits.append(dict(criterion=code, weight=weight, utf8_span=[left, right],
                             surface=raw[left:right].decode()))
    return hits


def observe(surface):
    from .fiber116_open import decode
    base = dict(schema='nabt.slge15.v1', authority='NONE', chosen=None, exhaustive=False,
                source_sha256=surface['source_sha256'], world_truth=None,
                neural_selection_permitted=False, candidates=[], occurrences=[])
    if surface['status'] != 'SURFACE_ONLY':
        return dict(base, status='DEFER', reason=surface['reason'])
    if surface['mark_review_utf8'] or not surface['scopes']['balanced']:
        return dict(base, status='DEFER', reason='SOURCE_REVIEW')
    text = decode(surface['tape'])
    if base['source_sha256'] != sha256(text.encode()).hexdigest():
        raise ValueError('Detached SLGE source')
    terms = exact_terms(text)
    if len(terms) > 128:
        return dict(base, status='DEFER', reason='RESOURCE_LIMIT')
    try:
        if any(p.is_symlink() or p.resolve().parent != ROOT or p.stat().st_size > 100000
               for p in (MATRIX, MODEL)):
            raise ValueError('Noncanonical SLGE path')
        rows, weights = _load(MATRIX.read_bytes(), MODEL.read_bytes())
        hits = proposals(text, terms, weights)
    except OverflowError:
        return dict(base, status='DEFER', reason='RESOURCE_LIMIT')
    except (OSError, ValueError):
        return dict(base, status='DEFER', reason='MODEL_UNAVAILABLE')
    # Preserve the entire lexical review and isolate the learned recommendation.
    from . import sanad116
    base['sanad'] = sanad116.review(text, terms)
    base.update(model_sha256=MODEL_PIN, matrix_sha256=MATRIX_PIN, occurrences=hits)
    for key in sorted({r['criterion'] for r in hits}):
        item = rows[key]
        pending = list(item['requirements'])
        base['candidates'].append(dict(criterion=key, title=item['title'], goal=item['goal'],
            route=route([0] * len(pending)), pending=pending,
            occurrence_indices=[i for i, r in enumerate(hits) if r['criterion'] == key]))
    return dict(base, status='REVIEW_ONLY' if hits else 'DEFER')
