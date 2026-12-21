"""Internal differential check. Pipe the CSV emitted by lean --run Roles.lean.

Exercises each installed exception template and each fact order on representatives
of all four equality patterns, under every available remove/restore snapshot.
No CSV row grants authority to a client. The owner independently builds its
ledger, tokens, proof layers and verdict from source text and withdrawals.
"""
import csv
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
from tools.grammar_catalog.fiber116 import SCOPE, _ledger, evaluate  # noqa: E402

HEADER = ['declared', 'u', 'v', 'mask', 'status', 'seed', 'wave1', 'wave2', 'wave3']
ALL = ('condition', 'context', 'exception', 'identity', 'query', 'rule', 'singleton', 'text')
BARE = ('condition', 'exception', 'query', 'rule', 'text')
ATOMS = ('law', 'target', 'condition_fact', 'exception_fact', 'query_bound',
         'condition_matches', 'clearance', '!grant', 'grant')


def require(test, detail):
    if not test:
        raise ValueError(detail)


def layer_masks(stages):
    require(1 <= len(stages) <= 4, 'Unexpected derivation height')
    masks = []
    seen = set()
    for i, items in enumerate(stages):
        require(items == sorted(set(items)) and not seen.intersection(items),
                'Unordered, duplicated or repeated atoms')
        require(i == 0 or items, 'Unexpected idle wave')
        seen.update(items)
        masks.append(sum(1 << ATOMS.index(a) for a in items))
    return masks + [0] * (4 - len(masks))


def compare(stream):
    book = _ledger()
    require(len(book['rules']) == 6 and len(book['names']) == 18, 'Changed frame inventory')
    rows = csv.reader(stream, strict=True)
    require(next(rows, None) == HEADER, 'Missing Lean header')
    counts = dict(lean_rows=0, owner_replays=0, declared=0, unscoped=0)
    for d, u, v in product(range(2), repeat=3):
        keys = ALL if d else BARE
        # Distinguish three names when neither fact concerns the target.
        q, other, third = book['names'][:3]
        a = q if u else other
        b = q if v else third
        texts = []
        for verb, positive, exc in book['rules']:
            rule = f'{verb} {positive} إِلَّا {exc[:-1]}َ'
            facts = [f'{positive} {a}', f'{exc} {b}']
            question = f'{q}، هَلْ {verb}؟'
            scope = SCOPE if d else ''
            canonical = scope + '. '.join([rule, *facts, question])
            backwards = scope + '. '.join([rule, *reversed(facts), question])
            texts.extend([(canonical, [5, 7, 8]), (backwards, [7, 5, 8])])
        for mask in range(1 << len(keys)):
            row = next(rows, None)
            key = [str(z) for z in (d, u, v, mask)]
            require(row and len(row) == len(HEADER) and row[:4] == key,
                    ('Missing or out-of-order Lean row', key))
            counts['lean_rows'] += 1
            live = [k for j, k in enumerate(keys) if mask & (1 << j)]
            cut = [k for k in keys if k not in live]
            for text, positions in texts:
                answer = evaluate(text, cut)
                proof = answer['proof']
                got = [answer['status'], *map(str, layer_masks(proof['stages']))]
                require(got == row[4:], ('Verdict or stage mismatch', key, text, got, row))
                require(proof['live'] == live and proof['withdrawn'] == cut, 'Witness alignment')
                require(answer['binding']['roles'] == positions, 'Fact permutation')
                require(answer['binding']['scope_supplied'] is bool(d), 'Scope')
                require(answer['chosen'] is None and answer['neural_selection_permitted'] is False,
                        'Neural authority')
                if cut or not d:
                    require(answer['advisory'] is None, 'Stale observation')
                counts['owner_replays'] += 1
                counts['declared' if d else 'unscoped'] += 1
    require(next(rows, None) is None, 'Unexpected trailing row')
    return counts


if __name__ == '__main__':
    print(json.dumps(compare(sys.stdin), sort_keys=True))
