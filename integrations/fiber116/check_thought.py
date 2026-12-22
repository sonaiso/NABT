"""Developer cross-check. No PyTorch, model files or trust in neural labels needed."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(HERE)]
from tools.grammar_catalog import thought116 as t
from verify_need_spans import check, key, score

CASES = [
    'قالت سلمى «أشرب الماء بسبب العطش. ارتويت»',
    'أشرب الماء بسبب العطش. لم أرتو',
    'أخاف من أبي، أعني أنني أخاف على أبي',
    'أشرب الماء. أشرب اللبن',
    'أعانق أبي بسبب الشوق. تواصلت',
    'أهرب بسبب الخطر. نجوت',
    'أسجد بدافع التعظيم. خشعت',
    'آكل الخبز بسبب الجوع. شبعت',
    'الماء بارد', 'العدل قيمة', 'أريد الخشوع', 'أريد الشبع',
]


def lean_table(lean, module, count):
    source = (HERE / (module+'.lean')).read_text()
    names = re.findall(r'^theorem (\w+)', source, re.M)
    lines = subprocess.check_output(
        [lean, '-j1', '-DwarningAsError=true', '--run', '../integrations/fiber116/'+module+'.lean'],
        cwd=ROOT / 'formal', text=True).splitlines()
    check(len(set(names)) == len(names) == len(lines)-1 == count, 'missing proof audit')
    for name, audit in zip(names, lines[:-1], strict=True):
        title = "'"+module+'.'+name+"' "
        check(audit.startswith(title) and audit[len(title):] in (
            'does not depend on any axioms', 'depends on axioms: [propext]',
            'depends on axioms: [propext, Quot.sound]'), 'unexpected dependency '+audit)
    return json.loads(lines[-1])


def tables(lean):
    rows = lean_table(lean, 'Thought116', 30)['rows']
    expected = product(range(10), range(10), range(10), *((False, True),)*5)
    totals = Counter()
    for row, case in zip(rows, expected, strict=True):
        g, l, r, either, a, b, support, oppose, ok = row
        check(all(v == w and type(v) is type(w)
                  for v, w in zip(row[:-1], case, strict=True)), 'gate input mismatch')
        check(t.gate(g, [(l,a), (r,b)], either, support, oppose) is ok, 'gate mismatch')
        totals['or' if either else 'and'] += ok
    pairs = lean_table(lean, 'Motivation', 11)
    actions = {k[0] for k in t.lex.GOAL}
    check(len(pairs) == 24 and {(r,o) for r,o,_ in pairs} ==
          set(product(actions, t.lex.MOTIVES)), 'goal cases')
    for r,o,x in pairs:
        check(t.lex.GOAL.get((r,o), (None,None))[1] == x, 'goal mismatch')
    return dict(theorems=41, gate_inputs=len(rows), pass_by_mode=dict(totals), goal_pairs=len(pairs))


def forced_dependencies(graph):
    # Independent static oracle on these clean examples. A conjunction loses
    # every single dependency. Alternatives lose only shared dependencies.
    forces = {}
    for name, v in sorted(graph['nodes'].items(), key=lambda kv: kv[1]['grade']):
        check(v['status'] == 'PASS' and not v['opposed'], 'nonclean fixture')
        deps = [forces[c] for c in v['children']]
        required = (set.intersection(*deps) if v['alternative'] else set().union(*deps))
        forces[name] = required | {w for w in (v['witness'],v['clearance']) if w}
    return forces


def interventions():
    total = changes = root_changes = 0
    for line in CASES:
        ref = t.analyze(line, 'audit', {})
        check(ref['roots'] and not ref['residuals'], 'incomplete exercise')
        necessary = forced_dependencies(ref)
        for w in ref['witnesses']:
            changed = t.analyze(line, 'audit', {'withdraw':[w]})
            check(set(changed['changed']) == {n for n,deps in necessary.items() if w in deps},
                  'wrong invalidation frontier')
            check(changed['tape'] == ref['tape'] and not changed['witnesses'][w]['active'],
                  'withdrawal edited archive')
            check(all(changed['nodes'][n]['status'] == 'DEFER' for n in changed['changed']),
                  'loss of support was turned into a determination')
            check(t.analyze(line, 'audit', {}) == ref, 'replay difference')
            total += 1
            changes += len(changed['changed'])
            root_changes += int(ref['active_roots'] != changed['active_roots'])
    return dict(examples=len(CASES), single_withdrawals=total, identical_returns=total,
                affected_nodes=changes, changed_root_sets=root_changes)


def gold_spans(sample):
    raw = sample['text'].encode()
    values = set()
    for label, word in sample['cues']:
        matched, = re.finditer(rb'(?<!\S)'+re.escape(word.encode())+rb'(?!\S)', raw)
        values.add((label, *matched.span()))
    return values


def probe(sample, pred):
    text, sid = sample['text'], sample['id']
    doc = t.analyze(text, sid, {})
    check(doc['source_sha256'] == pred['source_sha256'], 'wrong model source')
    terms = doc['terms']
    totals = Counter(sentences=1, has_judgment=int(bool(doc['active_judgments'])))
    gold = gold_spans(sample)
    for arm in ('frozen','tuned'):
        guessed = key(text.encode(), pred[arm])
        for group, cells in [('tp',gold & guessed), ('fp',guessed-gold), ('fn',gold-guessed)]:
            totals[arm+'_'+group] += len(cells)
    totals['changed_predictions'] = int(pred['frozen'] != pred['tuned'])
    trace = []
    # The model merely points at text. Remove the corresponding *textual*
    # premise as a counterfactual test. Never inject the proposed role.
    for span in pred['tuned']:
        a, b = span['start'], span['end']
        indices = [i for i,w in enumerate(terms,1) if a <= w['utf8_span'][0]
                   and w['utf8_span'][1] <= b]
        check(indices and terms[indices[0]-1]['utf8_span'][0] == a and
              terms[indices[-1]-1]['utf8_span'][1] == b, 'unaligned word')
        cuts = ['span:'+str(i) for i in indices]
        label = span['label']
        node = doc['nodes'].get('c'+str(indices[0]))
        agree = bool(len(indices)==1 and node and t.lex.CUE_TYPES.get(node['data']['kind']) == label)
        delta = t.analyze(text, sid, {'withdraw': cuts})
        check(all('w'+str(i) in delta['changed'] for i in indices), 'missed occurrence')
        check(t.analyze(text, sid, {}) == doc, 'failed span return')
        lost = sorted(set(doc['active_roots']) - set(delta['active_roots']))
        totals['span_replays'] += 1
        totals['type_agreement'] += agree
        totals['agreement_affecting_roots'] += int(agree and bool(lost))
        totals['any_root_effect'] += int(bool(lost))
        trace.append(dict(id=sid, proposal=span, cuts=cuts, matches_lexicon=agree,
                          correct=(label, a, b) in gold, lost_on_source_cut=lost))
    return totals, trace


def neural():
    run = HERE / 'needs_run'
    benchmark = {d['id']:d for d in json.loads((HERE/'needs116.json').read_bytes())}
    predictions = (run/'predictions.json').read_bytes()
    report = json.loads((run/'metrics.json').read_bytes())
    check(sha256(predictions).hexdigest() == report['predictions_sha256'], 'different predictions')
    pairs = [(benchmark[p['id']],p) for p in json.loads(predictions) if p['split']=='test']
    challenge = (run/'challenge.json').read_bytes()
    check(sha256(challenge).hexdigest() ==
          '2f1de194329dc8ec9634fc26dc1fbab0f0405bdb7c35505e99265c4c5c2ee568', 'changed challenge')
    extra = json.loads((HERE/'needs_challenge.json').read_bytes())
    check(not {d['text'] for d in extra} & {d['text'] for d in benchmark.values()}, 'overlap')
    pairs += list(zip(extra, json.loads(challenge), strict=True))
    totals = {s:Counter() for s in ('test','negative','link')}
    trace = []
    for record, p in pairs:
        result, probes = probe(record,p)
        totals[record['split']].update(result)
        trace.extend(probes)
    for s,c in totals.items():
        for arm in ('frozen','tuned'):
            counts = [c.pop(arm+'_'+k) for k in ('tp','fp','fn')]
            c[arm] = score(counts) if s != 'negative' else dict(false_positives=counts[1])
    check(totals['test']['tuned'] == report['splits']['test']['methods']['tuned']['micro'],
          'different test score')
    return dict(totals), trace



def composed(path):
    samples = json.loads(path.read_bytes())
    counts = Counter(total=len(samples))
    bad = []
    fields = ('relation','subject','predicate','object','polarity')
    for x in samples:
        d = t.analyze(x['text'], x['id'], {})
        rows = d['statements']
        counts['explicit'] += x['motive'] is not None
        if len(rows) != 1 or len(d['active_judgments']) != 1:
            counts['deferred'] += 1
            bad.append((x['id'],'deferred'))
            continue
        r = rows[0]
        m = d['nodes'][r['motive']]['data'] if r['motive'] else {}
        core = all(r[f] == x[f] for f in fields)
        linked = (x['motive'], x['cue']) == (m.get('kind'), m.get('cue'))
        counts['core'] += int(core)
        counts['joint'] += int(core and linked)
        counts['explicit_joint'] += int(x['motive'] is not None and core and linked)
        if not core or not linked:
            bad.append((x['id'],'roles' if not core else 'reason'))
        if linked and x['cue'] is not None:
            without = t.analyze(x['text'],x['id'],{'withdraw':['span:'+str(x['cue'])]})
            check(without['nodes'][r['motive']]['status']=='DEFER' and
                  r['judgment'] in without['active_judgments'], 'reason erased core')
            check(d == t.analyze(x['text'],x['id'],{}), 'failed joint replay')
    return dict(counts, errors=bad, sha256=sha256(path.read_bytes()).hexdigest())



def fresh_motives():
    # Only the nine explicit reason *positions* are annotated for this
    # question. Counting every other keyword as a false positive is invalid.
    samples = json.loads((HERE/'needs_fresh.json').read_bytes())
    observed = (HERE/'needs_run'/'fresh.json').read_bytes()
    check(sha256(observed).hexdigest() ==
          '3a57925a3bdcdf7625fc17b0ef3a2a54a6f862028ac9862d32b099915ed97a30',
          'changed fresh prediction')
    observations = json.loads(observed)
    counts = Counter(clauses=len(samples))
    cases = []
    for number, (x, p) in enumerate(zip(samples, observations, strict=True), 1):
        raw, sid = x['text'], x['id']
        check(p['source_sha256'] == sha256(raw.encode()).hexdigest() and
              p['id'] == number and p['authority'] == 'NONE', 'different observation')
        spans = {arm: key(raw.encode(),p[arm]) for arm in ('frozen','tuned')}
        counts['changed_predictions'] += int(spans['frozen'] != spans['tuned'])
        if x['cue'] is None:
            continue
        counts['explicit'] += 1
        doc = t.analyze(raw,sid,{})
        start,end = doc['terms'][x['cue']-1]['utf8_span']
        cue = (x['motive'], start, end)
        for arm, proposals in spans.items():
            counts[arm+'_exact_cue'] += int(cue in proposals)
        proposed = cue in spans['tuned']
        rows = doc['statements']
        matched = False
        if len(rows)==1 and rows[0]['motive']:
            row = rows[0]
            why = doc['nodes'][row['motive']]
            matched = (all(x[k] == row[k] for k in
                           ('relation','subject','predicate','object','polarity'))
                       and why['data']['kind'] == x['motive'] and why['data']['cue'] == x['cue']
                       and why['status'] == 'PASS' and row['judgment'] in doc['active_judgments'])
        counts['tree'] += int(matched)
        if matched and proposed:
            delta = t.analyze(raw,sid,{'withdraw':['span:'+str(x['cue'])]})
            check(delta['nodes'][row['motive']]['status'] == 'DEFER' and
                  row['judgment'] in delta['active_judgments'] and
                  (not row.get('goal') or delta['nodes'][row['goal']]['status']=='DEFER')
                  and t.analyze(raw,sid,{}) == doc, 'joint proposal recovery failed')
            counts['joint_replays'] += 1
        cases.append(dict(id=sid, cue=proposed, tree=matched))
    return dict(counts, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lean', default='lean')
    parser.add_argument('--trace', type=Path, help='optional new file for individual source cuts')
    args = parser.parse_args()
    results = tables(args.lean)
    results['withdrawals'] = interventions()
    results['fresh_explicit'] = fresh_motives()
    results['observations'], trace = neural()
    results['composition'] = {name: composed(HERE/('needs_'+name+'.json'))
                              for name in ('minimal','fresh')}
    check(results['composition']['fresh']['sha256'] ==
          '90c5df39edcfdefebc673003180371e4d471c6b56962db25962bcd8b470b862b'
          and results['composition']['fresh']['joint'] >= 22
          and results['fresh_explicit']['joint_replays'] >= 5,
          'new tree regression or changed holdout')
    if args.trace:
        with args.trace.open('x') as f:
            json.dump(trace, f, ensure_ascii=False, indent=2)
    print(json.dumps(results, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
