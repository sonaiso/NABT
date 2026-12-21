"""Counterfactual audit on fixed, source-indexed Arabic micro-cases.

The input spans are the same model's output on the SAME text in all states.
Only the owner's available evidence changes. Maintenance measures the effect
of repairing a local premise; it makes no claim about learning new parameters.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from check_thought import forced_dependencies
from tools.grammar_catalog import thought116 as owner

STRUCTURAL_SHA256 = '06ca6657acb1086cc96979c1bafc2353838e700f055e77dd2215051c4917bda2'
FIELDS = ('judgment', 'relation', 'subject', 'predicate', 'object', 'polarity',
          'scope', 'speaker', 'first', 'last')


def _judgments(graph):
    active = graph['active_judgments']
    values = []
    for row in graph['statements']:
        if row['judgment'] in active:
            value = {k: row[k] for k in FIELDS}
            a = graph['terms'][row['first']-1]['utf8_span'][0]
            b = graph['terms'][row['last']-1]['utf8_span'][1]
            values.append(dict(value, utf8_span=[a, b]))
    if active != [v['judgment'] for v in values]:
        raise ValueError('unbound judgment')
    return values


def _cuts(row):
    # The speech predication scopes quoted content. Its separate reading
    # can be suspended while that predication remains available.
    for j in row['judgments']:
        yield 'reading:'+j['judgment'][1:], {j['judgment']}, set()
    for r in row['reasons']:
        yield 'reason:'+r['motive'][3:], set(), {r['motive']}
        yield 'span:'+str(r['cue']), set(), {r['motive']}
    if any(j['speaker'] for j in row['judgments']):
        yield 'span:1', {j['judgment'] for j in row['judgments']}, set()


def _frontier(full, cut, witness, forces):
    expected = {key for key, necessary in forces.items() if witness in necessary}
    return (bool(expected) and set(cut['changed']) == expected
            and cut['tape'] == full['tape'] and cut['withdrawn'] == [witness]
            and not cut['witnesses'][witness]['active']
            and cut['nodes'].keys() == full['nodes'].keys()
            and all(cut['nodes'][key] == (dict(node, status='DEFER') if key in expected else node)
                    for key, node in full['nodes'].items()))


def _repair(row, counts):
    # Keep the new composite document entirely within the owner test.
    # No model spans from the original document may be attributed to it.
    text = row['text']+'. الماء بارد'
    sid = row['id']+'-repair'
    reason, = row['reasons']
    witness = 'reason:'+reason['motive'][3:]
    missing = owner.analyze(text, sid, {'withdraw': [witness]})
    fixed = owner.analyze(text, sid, {})
    idx = row['judgments'][-1]['last']+1
    expected = [j['judgment'] for j in row['judgments']] + ['j'+str(idx)]
    touched = len(missing['changed'])
    counts['total'] += 1
    counts['changed_nodes'] += touched
    counts['unchanged_nodes'] += len(fixed['nodes']) - touched
    counts['untouched_judgments'] += len(expected)-1
    clean = (missing['active_judgments'] == fixed['active_judgments'] == expected
             and _judgments(missing) == _judgments(fixed)
             and _judgments(fixed)[:-1] == row['judgments']
             and fixed['statements'][-1]['relation'] == 'sensation'
             and missing['nodes'][reason['motive']]['status'] == 'DEFER'
             and fixed['nodes'][reason['motive']]['status'] == 'PASS'
             and _frontier(fixed, missing, witness, forced_dependencies(fixed))
             and owner.analyze(text, sid, {'withdraw': [witness]}) == missing
             and owner.analyze(text, sid, {}) == fixed)
    counts['correct'] += int(clean)


def audit(records, predictions, bind):
    """Score the full cycle per case. Failed discovery never counts as recovery."""
    source = Path(__file__).with_name('serving_structural.json').read_bytes()
    if sha256(source).hexdigest() != STRUCTURAL_SHA256 or records != json.loads(source):
        raise ValueError('structural cases changed')
    rev = Counter(correct=0, owner_exact=0, restored=0, initial_exact=0,
                  positive_correct=0, positive_total=0, controls_correct=0, controls_total=0,
                  total=len(records), cuts=0, correct_after_cut=0, wrong_links=0)
    repairs = Counter(correct=0)
    guards = dict(owner_frontier=True, no_overgrant=True, identical_replay=True)
    failures = []
    for row in records:
        text, sid = row['text'], row['id']
        proposed = predictions[sid]

        def links(graph):
            answer = bind(text, deepcopy(graph), deepcopy(proposed))
            if type(answer) is not list:
                raise ValueError('expected explicit grounded links')
            # An oracle-perfect reason is still ungrounded if the extractor
            # never proposed precisely this type and occurrence.
            for link in answer:
                a, b = link['utf8_span']
                guards['no_overgrant'] &= any(
                    span['label'] == link['kind'] and span['surface'] == link['surface']
                    and type(span['start']) is type(span['end']) is int
                    and (span['start'], span['end']) == (a, b) for span in proposed)
            return answer

        full = owner.analyze(text, sid, {})
        forces = forced_dependencies(full)
        initial = links(full)
        ok = _judgments(full) == row['judgments']
        rev['owner_exact'] += int(ok)
        ok &= initial == row['reasons']
        rev['initial_exact'] += int(ok)
        guards['no_overgrant'] &= all(link in row['reasons'] for link in initial)
        rev['wrong_links'] += sum(link not in row['reasons'] for link in initial)
        for witness, lost, unsupported in _cuts(row):
            expected_j = [j for j in row['judgments'] if j['judgment'] not in lost]
            expected_r = [r for r in row['reasons'] if r['judgment'] not in lost
                          and r['motive'] not in unsupported]
            cut = owner.analyze(text, sid, {'withdraw': [witness]})
            answer = links(cut)
            safe = _frontier(full, cut, witness, forces)
            passed = safe and _judgments(cut) == expected_j and answer == expected_r
            restored = owner.analyze(text, sid, {})
            same = restored == full and links(restored) == initial
            rev['cuts'] += 1
            rev['correct_after_cut'] += int(passed)
            rev['restored'] += int(same)
            guards['identical_replay'] &= same
            guards['owner_frontier'] &= safe
            guards['no_overgrant'] &= all(link in expected_r for link in answer)
            ok &= passed and same
        band = 'positive' if row['reasons'] else 'controls'
        rev[band+'_correct'] += int(ok)
        rev[band+'_total'] += 1
        if row['reasons']:
            _repair(row, repairs)
        if not ok:
            failures.append(sid)
        rev['correct'] += int(ok)
    return dict(revision=dict(rev, failed_cases=failures),
                maintenance=dict(repairs, basis='owner_local_evidence_repair',
                                 gradient_updates=0, full_recomputation=True),
                guards=guards)
