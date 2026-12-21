"""Internal finite cross-check of one decision table and installed revision exercises."""
import argparse
from itertools import product
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog.causal_audit import analyze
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
    print(json.dumps(dict(table_rows=check_table(args.lean), **revisions()), sort_keys=True))
