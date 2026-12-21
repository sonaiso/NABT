"""Fiber116 owner. Only a verified NTP receipt may leave the gateway.

Rules are conditional interpretations of authored frames. A learned bit
comparison on source occurrences supplies proposals, never evidence keys.
"""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from nabt.codec import encode_cells, decode_number, pack_cells, unpack_cells
from nabt.machine import Machine
from .fiber116_algebra import compute
from .fiber116_styles import analyze

LAW = 'nabt.fiber116.v1'
DATA = Path(__file__).with_name('data') / 'fiber116_v1.json'
PIN = 'b8e7f7f7248d4f0fe3bdb509c10e1c29aef6edb8deb616dd1e33ff36fd0d9837'
SCOPE = 'لِكُلِّ صِفَةٍ شَخْصٌ وَاحِدٌ وَالْأَسْمَاءُ مُتَمَايِزَةٌ. '
TREE = 'fiber116.tree.v2'
_SIGNS = {'and': (False, False, False, True), 'eq': (True, False, False, True),
          'not': (True, False)}


def _signs(row, width):
    if (type(row) is not list or len(row) != width or
            any(type(m) is not int or m == 0 for m in row)):
        raise ValueError('Expected nonzero integer margins')
    return tuple(m > 0 for m in row)


def _cell_bits(index, row):
    bits = _signs(row, 7)
    # Checking each image against its own ID also rules out permutations.
    if sum(bit << (6 - j) for j, bit in enumerate(bits)) != index:
        raise ValueError('Wrong seven-bit A116 image')
    return bits


def _validate_tree(model):
    if (type(model) is not dict or set(model) != {'profile', 'weights_sha256', 'cells', 'gates'}
            or model['profile'] != TREE or type(model['weights_sha256']) is not str
            or not re.fullmatch('[a-f0-9]{64}', model['weights_sha256'])
            or type(model['cells']) is not list or len(model['cells']) != 116
            or type(model['gates']) is not dict or model['gates'].keys() != _SIGNS.keys()):
        raise ValueError('Invalid compiled proposal tree')
    for i, row in enumerate(model['cells']):
        _cell_bits(i, row)
    for name, expected in _SIGNS.items():
        if _signs(model['gates'][name], len(expected)) != expected:
            raise ValueError('Incorrect learned truth table')


def _digits(projection):
    """Exact linear readout from 68 BF16 embedding coordinates per piece."""
    def scale(word):
        exponent = ((word >> 7) & 255) - 127
        if not (-27 <= exponent <= -1):
            raise ValueError('Out-of-domain BF16 coordinate')
        return (-1 if word & 32768 else 1) * ((128 + (word & 127)) << (exponent + 27))

    dual = list(map(int, projection['dual']))
    divisor = int(projection['divisor'])
    if len(dual) != 68 or divisor <= 0:
        raise ValueError('Invalid projection')
    linear = {int(token): sum(scale(z) * w for z, w in zip(row, dual, strict=True))
              for token, row in projection['coordinates'].items()}
    digits = []
    for ids in projection['tokens']:
        if len(ids) not in (1, 2):
            raise ValueError('Out-of-domain tokenization')
        numerator = sum(linear[t] for t in ids) * (2 // len(ids))
        digit, remainder = divmod(numerator, divisor)
        if remainder or digit != len(digits) + 1:
            raise ValueError('Cell recovery failed')
        digits.append(digit)
    if len(digits) != 116:
        raise ValueError('Incomplete A116 projection')
    return tuple(digits)


@lru_cache(maxsize=1)
def _book(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('Changed Fiber116 scope')
    book = json.loads(raw)
    if book['version'] != LAW:
        raise ValueError('Wrong law')
    book['digits'] = _digits(book['projection'])
    machine = Machine('wasl')
    for cells in book['forms'].values():
        if not machine.analyse(cells).licensed:
            raise ValueError('Unlicensed A116 tape')
    model = book['model']
    if model is not None:
        _validate_tree(model)
    return book


def _ledger():
    if DATA.is_symlink() or DATA.resolve().parent != Path(__file__).resolve().parent / 'data':
        raise ValueError('Escaped owner ledger')
    return _book(DATA.read_bytes())


def _record(text, book):
    declared = text.startswith(SCOPE)
    value = text[len(SCOPE):] if declared else text
    parts = value.split('. ')
    if len(parts) != 4:
        return None
    rule, left, right, question = parts
    patterns = [r for r in book['rules'] if rule == f'{r[0]} {r[1]} إِلَّا {r[2][:-1]}َ']
    if len(patterns) != 1:
        return None
    verb, positive, exception = patterns[0]
    facts = [p.split(' ') for p in (left, right)]
    if any(len(x) != 2 for x in facts):
        return None
    if {p[0] for p in facts} != {positive, exception}:
        return None
    q = question.partition('،')[0]
    if question != f'{q}، هَلْ {verb}؟':
        return None
    by_role = dict(facts)
    a, b = by_role[positive], by_role[exception]
    if not {a,b,q} <= set(book['names']):
        return None
    canonical = '. '.join([rule, f'{positive} {a}', f'{exception} {b}', question])
    positions = []
    for token in re.finditer(r'[^\s.،؟]+', value):
        w = token.group()
        # Every occurrence owns its tape. No public object can mutate the pinned book.
        cells = list(book['forms'][w])
        packed = pack_cells(cells)
        n = 0
        for cell in cells:
            n = n * 116 + book['digits'][cell]
        if n != encode_cells(cells) or tuple(cells) != decode_number(n) or tuple(cells) != unpack_cells(packed):
            raise ValueError('Unreplayable A116')
        offset = len(SCOPE) if declared else 0
        positions.append(dict(word=w, span=[token.start()+offset,token.end()+offset],
                              cells=cells, address=str(n), packed_hex=packed.hex()))
    ci, ei = (5,7) if facts[0][0] == positive else (7,5)
    # Preserve original occurrences and compare both exact surfaces and cell identities.
    def same(i, j):
        return (positions[i]['address'] == positions[j]['address'] and
                positions[i]['word'] == positions[j]['word'] and
                positions[i]['packed_hex'] == positions[j]['packed_hex'])
    u, v = same(ci,8), same(ei,8)
    def step(head, requires, needs):
        return dict(head=head, requires=requires, needs=needs, blockers=[])
    rules = [step('query_bound', ['law','target'], ['rule']),
             step('condition_matches', ['query_bound','condition_fact'], ['identity','context']),
             step('clearance', ['query_bound','exception_fact'], ['identity','singleton','context'])]
    # Do not infer distinctness from the mere absence of a match.
    if not u:
        rules.pop(1)
    if v:
        rules = [r for r in rules if r['head'] != 'clearance']
        rules.append(step('!grant', ['query_bound','exception_fact'], ['identity','context']))
    rules.append(step('grant', ['condition_matches','clearance'], []))
    scope = 'Conditional entailment of the stated rule. Names are local to this roster.'
    plan = dict(kind='استثناء مع سؤال', goal='grant', scope=scope,
                readings=[dict(action=verb, condition=positive, exception=exception, A=a,B=b,Q=q,
                               spans=[positions[i]['span'] for i in (ci,ei,8)], world_truth=None)],
                facts=[['law','text'],['target','query'],['condition_fact','condition'],
                       ['exception_fact','exception']],
                vocabulary=['text','rule','condition','exception','query','identity','singleton','context'],
                present=['rule']+(['identity','singleton','context'] if declared else []), rules=rules)
    return plan, dict(occurrences=positions, form_mode='wasl_per_word', roles=[ci,ei,8],
                      projection='ALLaM_BF16_68_EXACT', projection_source=book['projection']['source'],
                      scope_supplied=declared, canonical=canonical)


def _observation(binding, book, withdraw, text):
    """Run the compiled circuit solely on source slots. No verdict is an input."""
    if not binding or not binding['scope_supplied'] or withdraw or book['model'] is None:
        return None
    model = book['model']
    gates = model['gates']
    margins = []

    def gate(name, left, right=None):
        index = int(left) if right is None else 2 * int(left) + int(right)
        score = gates[name][index]
        if type(score) is not int or not score or (score > 0) != _SIGNS[name][index]:
            raise ValueError('Inconsistent gate margin')
        margins.append(abs(score))
        return score > 0

    slots, tapes = {}, {}
    for key, index in zip('ABQ', binding['roles'], strict=True):
        occ = binding['occurrences'][index]
        cells = occ['cells']
        if (not cells or text[slice(*occ['span'])] != occ['word'] or
                cells != book['forms'][occ['word']] or pack_cells(cells).hex() != occ['packed_hex']
                or str(encode_cells(cells)) != occ['address']):
            raise ValueError('Inconsistent proposal occurrence')
        tape = []
        for cell in cells:
            row = model['cells'][cell]
            tape.extend(_cell_bits(cell, row))
            margins.extend(map(abs, row))
        tapes[key] = tape
        slots[key] = dict(occurrence=index, span=list(occ['span']), address=occ['address'],
                          cell_count=len(cells))

    def compare(key):
        left, right = tapes[key], tapes['Q']
        same_length = len(left) == len(right)
        matched, differing_bits = same_length, []
        if same_length:
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                equal = gate('eq', a, b)
                if not equal:
                    differing_bits.append(i)
                matched = gate('and', matched, equal)
        # Independent consistency check only. A spelling collision is not
        # permission to infer that two distinct names denote the same person.
        words = binding['occurrences']
        if matched != (words[slots[key]['occurrence']]['word'] == words[slots['Q']['occurrence']]['word']):
            raise ValueError('Conflicting spelling and bit comparison')
        return dict(slots=[key, 'Q'], same_length=same_length,
                    tested_bits=len(left) if same_length else 0,
                    differing_bits=differing_bits, matched=matched)

    condition, exception = compare('A'), compare('B')
    match, block = condition['matched'], exception['matched']
    clear = gate('not', block)
    composed = gate('and', match, clear)
    # Candidate dependencies for these fixed rules, independent of the
    # owner's exhaustive search for the minimum support of its actual verdict.
    support = ['context', 'exception', 'identity', 'query', 'rule', 'text']
    if composed:
        support += ['condition', 'singleton']
    tree = dict(slots=slots, condition=condition, exception=exception,
                blocker=dict(input='exception', active=block),
                grant=dict(inputs=['condition', 'not_exception'], not_exception=clear, active=composed))
    return dict(schema='nabt.fiber116.observation.v2', source='COMPILED_BIT_TREE',
                profile=model['profile'], weights_sha256=model['weights_sha256'],
                source_sha256=sha256(text.encode()).hexdigest(),
                canonical_sha256=sha256(binding['canonical'].encode()).hexdigest(),
                proposed=dict(condition=match, exception=block, composed=composed), tree=tree,
                min_abs_margin=min(margins),
                minimum_support=sorted(support) if composed or block else None,
                authority='NONE', chosen=None)


def evaluate(text, withdraw):
    if type(text) is not str or not text.strip() or len(text.encode()) > 8192:
        raise ValueError('Invalid source')
    if (type(withdraw) is not list or len(withdraw)>32 or
            any(type(k) is not str or not k.strip() or len(k.encode())>128 for k in withdraw)
            or len(set(withdraw)) != len(withdraw)):
        raise ValueError('Invalid withdrawal')
    book = _ledger()
    result = dict(law=LAW, source_sha256=sha256(text.encode()).hexdigest(),
                  authority='SCOPED_RULES_ONLY', neural_selection_permitted=False,
                  complete_arabic=False, world_truth=None, chosen=None)
    frame = _record(text, book)
    plan, binding = frame if frame else (analyze(text), None)
    if plan is None:
        if withdraw:
            raise ValueError('No evidence in the unrecognized frame')
        return dict(result, status='DEFER', reason='UNSUPPORTED_FRAME', readings=[], advisory=None)
    compiled = compute(plan, withdraw)
    return dict(result, status=compiled['status'], scope=plan['scope'], kind=plan['kind'],
                readings=plan['readings'], readings_are_candidates=True, binding=binding,
                facts=plan['facts'], rules=plan['rules'], goal=plan['goal'], proof=compiled,
                advisory=_observation(binding,book,withdraw,text))

