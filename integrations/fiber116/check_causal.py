"""Internal finite cross-check of one decision table and installed revision exercises."""
import argparse
from itertools import product, combinations
from math import isfinite, tanh
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog.causal_audit import analyze, _linguistic
from tools.grammar_catalog import causal_cases, transition_gates
from tools.grammar_catalog.causal_revision import Fold
from tools.grammar_catalog.causal_cases import TEXTS
from tools.grammar_catalog.causal_policy import Goal, Path as Route, Witness, evaluate


def check_table(lean):
    data = subprocess.check_output(
        [lean, '-j1', '-DwarningAsError=true', '--run', '../integrations/fiber116/CausalPolicy.lean'],
        cwd=ROOT / 'formal', text=True)
    rows = json.loads(data)
    tested = set()
    for row in rows:
        if len(row) != 5 or any(type(x) is not bool for x in row) or tuple(row[:4]) in tested:
            raise ValueError('Malformed Lean row')
        tested.add(tuple(row[:4]))
        sources = [Witness(str(i), 'p' if i < 2 else 'b', 'probe', '', i % 2 == 0)
                   for i in range(4)]
        goal = Goal('x', 5, (Route(('p',), ('b',)),))
        cuts = [str(i) for i in range(4) if not row[i]]
        if (evaluate(sources, [goal], cuts)['goals']['x']['status'] == 'PASS') != row[4]:
            raise ValueError('Lean and Python disagree')
    if tested != set(product((True, False), repeat=4)):
        raise ValueError('Incomplete Lean table')
    return len(tested)


def presence_table(lean):
    out = subprocess.check_output(
        [lean, '-j1', '-DwarningAsError=true', '--run',
         '../integrations/fiber116/RevisionEquivalence.lean'], cwd=ROOT / 'formal', text=True)
    print(out.rstrip(), file=sys.stderr)
    expected, = [json.loads(row.split('=', 1)[1]) for row in out.splitlines()
                 if row.startswith('presence=')]
    if len(expected) != 4 or not all(type(x) is bool for x in expected):
        raise ValueError('Malformed presence table')
    # Independent stdlib replay of the frozen experimental head. Never loaded by the gateway.
    head = json.loads(Path(__file__).with_name('revision_paths.json').read_bytes())['route_head']
    def vector(xs, n):
        if len(xs) != n or not all(type(x) is float and isfinite(x) for x in xs):
            raise ValueError('Malformed presence weights')
        return xs
    center, scale = vector(head['center'], 2), vector(head['scale'], 2)
    if min(scale) <= 0 or len(head['W']) != 2:
        raise ValueError('Invalid scaler or layer width')
    w = [vector(row, 16) for row in head['W']]
    b, v, c = vector(head['b'], 16), vector(head['v'], 16), vector(head['c'], 1)
    for row, value in zip(product((0, 1), repeat=2), expected, strict=True):
        x = [(row[i] - center[i])/scale[i] for i in range(2)]
        z = c[0] + sum(v[j]*tanh(b[j]+sum(x[i]*w[i][j] for i in range(2))) for j in range(16))
        if not isfinite(z) or (z >= 0) != value:
            raise ValueError('Frozen head disagrees with Lean')
    return len(expected)


def projections():
    ledgers = []
    for name, text in TEXTS.items():
        w, g, _, _ = _linguistic(text, 'sample', ())
        extra, checks = causal_cases.dossier(name)
        ledgers.append((w + extra, g + checks))
    for profile in transition_gates.PROFILES:
        ledgers.append((transition_gates.inventory(profile), transition_gates.graph()))
    states = decisions = 0
    for w, g in ledgers:
        diagram = Fold(w, g)
        for n in range(3):
            for cuts in combinations([i.name for i in w], n):
                results = evaluate(w, g, cuts)
                states += 1
                for key, item in results['goals'].items():
                    if diagram.read(key, cuts) != item['status']:
                        raise ValueError('Fold changed the outcome')
                    decisions += 1
    return dict(ledgers=len(ledgers), states=states, decisions=decisions)


def revisions():
    totals = dict(dossiers=len(TEXTS), replays=0, changed=0, unchanged=0)
    for key, text in TEXTS.items():
        start = analyze(text, 'sample', dict(dossier=key))
        for witness in start['assumptions']:
            name = witness['name']
            revised = analyze(text, 'sample', dict(dossier=key, withdraw=[name]))
            any_change = False
            for label, before in start['goals'].items():
                after = revised['goals'][label]
                if any(name in s for s in after['supports']):
                    raise ValueError('Removed witness reused')
                for support in before['supports']:
                    if name not in support and not any(set(s) <= set(support) for s in after['supports']):
                        raise ValueError('Independent path lost')
                any_change |= before['status'] != after['status']
            totals['changed' if any_change else 'unchanged'] += 1
            restored = analyze(text, 'sample', dict(dossier=key, withdraw=[]))
            if restored != start:
                raise ValueError('Incomplete replay')
            totals['replays'] += 1
    return totals


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--lean', default='lean')
    args = parser.parse_args()
    print(json.dumps(dict(table_rows=check_table(args.lean), presence=presence_table(args.lean),
                          projection=projections(), **revisions()), sort_keys=True))
