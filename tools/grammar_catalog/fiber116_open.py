"""Lossless surface ledger for unrestricted spellings within the NTP byte budget.

The exact owner is evaluated separately. Four-way masks are possibilities in
the alphabet, not word licences. Raw role scores cannot alter the proof.
"""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

from nabt.alphabet import ALPHABET_ID, CARRIERS, HARAKAT, cell_id, cell_parts


def encode(text):
    """An ordered tape with three disjoint block types. Nothing is normalized."""
    blocks = []
    pos = 0
    while pos < len(text):
        c = text[pos]
        pos += 1
        if c not in CARRIERS:
            blocks.append(['scalar', ord(c)])
        elif pos < len(text) and text[pos] in HARAKAT:
            blocks.append(['cell', cell_id(c, HARAKAT.index(text[pos]))])
            pos += 1
        else:
            blocks.append(['mask', cell_id(c, 0)])
    return blocks


def decode(blocks):
    """Reject noncanonical aliases, including booleans disguised as integers."""
    chars = []
    if type(blocks) is not list or len(blocks) > 8192:
        raise ValueError('Invalid open tape')
    for item in blocks:
        if (type(item) is not list or len(item) != 2 or type(item[0]) is not str
                or type(item[1]) is not int):
            raise ValueError('Invalid open block')
        kind, n = item
        if kind == 'scalar' and 0 <= n <= 0x10ffff and not 0xd800 <= n <= 0xdfff:
            chars.append(chr(n))
        elif kind in ('cell', 'mask') and 0 <= n < 116:
            base, mark = cell_parts(n)
            chars.append(base)
            if kind == 'cell':
                chars.append(HARAKAT[mark])
        else:
            raise ValueError('Invalid open block value')
    text = ''.join(chars)
    if len(text.encode()) > 8192 or encode(text) != blocks:
        raise ValueError('Noncanonical open tape')
    return text


def _scopes(text):
    """Literal guillemets only. Never assign a speaker by punctuation."""
    stack, spans, errors = [], [], []
    offset = 0
    for c in text:
        end = offset + len(c.encode())
        if c == '«':
            parent = stack[-1] if stack else None
            stack.append(len(spans))
            spans.append(dict(parent=parent, start=offset, end=None))
        elif c == '»':
            if stack:
                spans[stack.pop()]['end'] = end
            else:
                errors.append(offset)
        offset = end
    return dict(guillemets=spans, unmatched_end=errors, balanced=not stack and not errors)


def _uncertain_marks(text):
    # A direct cell can be followed by another mark. Its archive code is
    # reversible even though such a cluster cannot justify a unique reading.
    prev_base = False
    seen = set()
    issues = []
    offset = 0
    for c in text:
        if not unicodedata.category(c).startswith('M'):
            prev_base = c.isalpha()
            seen.clear()
        else:
            label = 'vowel' if c in HARAKAT or c in 'ًٌٍ' else c
            if not prev_base or label in seen:
                issues.append(offset)
            seen.add(label)
        offset += len(c.encode())
    return issues


REVIEW = Path(__file__).resolve().parents[2] / 'integrations/fiber116/lexical_review.json'
REVIEW_PIN = '59025dd0161552b99725ea0c8ecf8cd04715c04462e6244ba8b774c29f96b6a3'


@lru_cache(maxsize=1)
def _index(blob):
    if sha256(blob).hexdigest() != REVIEW_PIN:
        raise ValueError('Lexical review has changed')
    inventory = {}
    for row in json.loads(blob)['cases']:
        if row['alignment'] is not None:
            inventory.setdefault(row['target'], []).append(
                (row['id'], row['alignment'], row['left']['pos']))
    return inventory


def _lexical(text):
    # Surface lookup only. Contexts used by reviewers cannot become new evidence
    # about another occurrence. Do not assign even a sole recorded sense.
    from .operations import exact_terms
    terms = exact_terms(text)
    rows = []
    base = dict(scope='EXACT_SURFACE_TYPE_REFERENCES_ONLY', chosen=None, exhaustive=False,
                human_reviewed=False, occurrences=rows, terms=len(terms))
    if len(terms) > 128:
        return dict(base, status='DEFER', reason='RESOURCE_LIMIT')
    try:
        if REVIEW.is_symlink():
            raise ValueError('Unexpected review path')
        index = _index(REVIEW.read_bytes())
    except (OSError, ValueError):
        return dict(base, status='DEFER', reason='REVIEW_UNAVAILABLE')
    for term in terms:
        senses = index.get(term['surface'])
        if senses:
            rows.append(dict(utf8_span=term['utf8_span'], candidates=[
                dict(case_id=i, sense=s, pos=p) for i, s, p in senses]))
    return dict(base, status='REFERENCES_ONLY', review_sha256=REVIEW_PIN)


def observe(inputs):
    text = inputs['text']
    base = dict(schema='nabt.fiber116.open.v1', alphabet=ALPHABET_ID, authority='NONE',
                source_sha256=sha256(text.encode()).hexdigest(), complete_arabic=False,
                world_truth=None, chosen=None, neural_selection_permitted=False)
    if inputs.get('withdraw'):
        return dict(base, status='DEFER', reason='WITHDRAWAL')
    tape = encode(text)
    if decode(tape) != text:
        raise ValueError('Surface reconstruction failed')
    result = dict(base, status='SURFACE_ONLY', tape=tape, scopes=_scopes(text),
                  mark_review_utf8=_uncertain_marks(text),
                  utf8_bytes=len(text.encode()), lexical=_lexical(text), neural=None)
    if inputs.get('padt_research'):
        from . import fiber116_raw
        try:
            review = fiber116_raw.analyze(text)
            # The passive detector lost to the surface baseline. Its evaluation
            # remains reproducible offline. No score or vote goes to the client.
            for row in review['tokens']:
                row['scores'].pop('passive')
                row['roles'] = [r for r in row['roles'] if r != 'passive']
            result['neural'] = dict(review, excluded=['passive'], authority='NONE',
                                    usage='PADT_RESEARCH_ONLY')
        except OverflowError:
            result['neural'] = dict(status='DEFER', reason='RESOURCE_LIMIT')
        except (OSError, ValueError):
            result['neural'] = dict(status='DEFER', reason='MODEL_UNAVAILABLE')
    return result
