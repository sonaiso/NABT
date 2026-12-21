"""Replay the declared comparison. No label is sent to a neural model."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import subprocess
import sys

from masdar_sources import audit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'src')]
from tools.grammar_catalog import masdar_matrix as m, relational, role_forms


def check_policy(lean):
    output = subprocess.check_output([lean, '-j1', '-DwarningAsError=true', '--run',
                                      '../integrations/fiber116/MasdarPolicy.lean'],
                                     cwd=ROOT/'formal', text=True)
    seen = set()
    for line in output.splitlines():
        *xs, value = line.split('\t')
        if len(xs) != 5 or not set(xs) <= {'0','1'}:
            raise ValueError('Invalid Lean table')
        flags = tuple(x == '1' for x in xs)
        if flags in seen or value != m.decide(*flags):
            raise ValueError(('Lean/Python disagreement', flags, value))
        seen.add(flags)
    if seen != set(product((False,True),repeat=5)):
        raise ValueError('Incomplete policy')
    return len(seen)


def assess(rows):
    original = [r for r in rows if not r['id'].startswith('X')]
    local = audit(ROOT, [(r['verb'],r['noun']) for r in original])
    if any(item['source_failures'] for item in local):
        raise ValueError('Missing or changed local edition')
    shapes = []
    # Unextended field, same bounded chunks and order as pre-change replay.
    for i in range(0,len(original),14):
        block = original[i:i+14]
        report = relational.analyze({'text':' '.join(r['noun'] for r in block)})
        if report['owner_failures']:
            raise ValueError(report['owner_failures'])
        shapes.extend(report['shape_occurrences'])
    checks = []
    for r, prior, source in zip(original,shapes,local,strict=True):
        word = r['noun']
        if word != prior['surface']:
            raise ValueError('Mismatched occurrence')
        frames = [v['entry'] for v in role_forms.candidates(word)
                  if v['category']=='مصدر' and v['root']==r['root']]
        patterns = [x for x in prior['all_pattern_candidates'] if x.startswith('grammar.masdar.')]
        support = m.support_id(r)
        def replay(cut):
            out = m.analyze(r['verb'] + ' ' + word, 'matrix',
                            dict(verb=1,noun=2,withdraw=cut))
            if out['chosen'] is not None or out['context_status']!='DEFER':
                raise ValueError('Context silently resolved')
            return next(c for c in out['reference_candidates'] if c['case_id']==support)
        active = replay([])
        if replay([support])['status']!='DEFER' or active != replay([]):
            raise ValueError(('Withdrawal or restoration failed',support))
        checks.append(dict(id=r['id'], prior_shape_ids=patterns, prior_lexical_frames=frames,
                           local_source=source, matches_default=active['matches_default'],
                           status=active['status'], restored=True))
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--lean', default='lean')
    parser.add_argument('--emit', action='store_true')
    args = parser.parse_args()
    truth_table = check_policy(args.lean)
    rows = m.inventory()['cases']
    checks = assess(rows)
    stats = dict(positions=len(checks), groups=len({x['id'].split('.')[0] for x in checks}),
                 prior_shapes=sum(bool(x['prior_shape_ids']) for x in checks),
                 prior_frames=sum(bool(x['prior_lexical_frames']) for x in checks),
                 local=Counter(x['local_source']['status'] for x in checks),
                 hypotheses=sum(x['matches_default'] for x in checks),
                 status=Counter(x['status'] for x in checks), restored=sum(x['restored'] for x in checks),
                 extra=Counter(m.assessment(r,rows,set())['status'] for r in rows if r['id'].startswith('X')),
                 lean_states=truth_table, human_adjudication=False, independent_accuracy=False)
    result = json.dumps(dict(inventory_sha256=m.PIN, summary=stats, results=checks),
                        sort_keys=True,indent=2,ensure_ascii=False)+'\n'
    if args.emit:
        sys.stdout.write(result)
    elif result != (HERE/'masdar_results.json').read_text(encoding='utf8'):
        raise ValueError('Published results differ')
    else:
        print(json.dumps(stats,sort_keys=True))


if __name__ == '__main__':
    main()
