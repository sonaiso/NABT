"""Fiber116 owner. Only a verified NTP receipt may leave the gateway.

Rules are conditional interpretations of authored frames. The neural column
is an observation of the exact canonical prompt, never an evidence key.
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
PIN = 'ffc9f80736bba51c93ee7fe48f6b549736e8cdd22e66219561c220a9c609c40d'
SCOPE = 'لِكُلِّ صِفَةٍ شَخْصٌ وَاحِدٌ وَالْأَسْمَاءُ مُتَمَايِزَةٌ. '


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
        if (model['profile'] != 'fiber116.roles.v1' or not model['cache']
                or not re.fullmatch('[a-f0-9]{64}', model['weights_sha256'])
                or any(not re.fullmatch('[a-f0-9]{64}', k) or len(v) != 3 or
                       any(type(score) is not int for score in v)
                       for k, v in model['cache'].items())):
            raise ValueError('Invalid pinned proposal table')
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


def _observation(binding, book, withdraw):
    if not binding or not binding['scope_supplied'] or withdraw or not book['model']:
        return None
    model = book['model']
    key = sha256(binding['canonical'].encode()).hexdigest()
    if key not in model['cache']:
        return None
    direct, match, block = model['cache'][key]
    # The two premises are decoded separately. A tie carries no proposed sign.
    def sign(score):
        return score > 0 if score else None
    composed = match > 0 and block < 0 if match and block else None
    return dict(schema='nabt.fiber116.observation.v1', source='PINNED_FORWARD_REPLAY',
                canonical_sha256=key, weights_sha256=model['weights_sha256'],
                score_micro=dict(direct=direct, condition=match, exception=block),
                proposed=dict(condition=sign(match), exception=sign(block),
                              composed=composed, direct=sign(direct)),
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
                advisory=_observation(binding,book,withdraw))

