"""Frozen retrieval plan using only # text in the original PADT/PUD test files."""
import re
import hashlib

PINS = {'padt': 'd038b211a99d7a7ec54f4b13d55f54fc466ccabe9f6a09264288daefae7d6402',
        'pud': 'befc6dd18b5b8803644ae8208e2e5f52c0957a36437627c05110914ec42281a3'}
MARKERS = {
 'state': ('بدافع', 'بدوافع', 'لدوافع', 'خوفا من', 'خشية', 'رغبة في', 'حرصا على', 'طلبا', 'طمعا في', 'خوفا على', 'تفاديا', 'سعيا إلى', 'أملا في', 'سعيا الى', 'املا في', 'حرصاً على', 'خوفاً من', 'سعياً إلى', 'طلباً', 'طمعاً في', 'أملاً في', 'حبا في', 'تفادياً'),
 'purpose': ('من أجل', 'من اجل', 'بهدف', 'لأجل', 'لاجل', 'بغية', 'لكي', 'كي', 'لغاية', 'في سبيل', 'لتحقيق', 'للحصول على', 'للحفاظ على', 'لمنع', 'لحماية', 'لتجنب', 'لتفادي'),
 'cause_control': ('بسبب', 'نتيجة ل', 'بفعل'),
}
MARK = re.compile(r'(?<!\w)[وف]?(?:' + '|'.join('(?P<%s>%s)' % (k, '|'.join(sorted(v,key=len,reverse=True))) for k,v in MARKERS.items()) + r')(?!\w)')
ARM = re.compile(r'[^.,!?؛،؟:;…"«»()\n]*')
def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def rows(identifier,path):
    data = path.read_bytes()
    if digest(data) != PINS[identifier]:
        raise ValueError('unexpected UD corpus digest')
    seen = set()
    for block in data.decode('utf8').strip().split('\n\n'):
        sid, = re.findall('^# sent_id = (.*)$', block, re.M)
        text, = re.findall('^# text = (.*)$',block,re.M)
        if sid in seen or not text:
            raise ValueError('changed inventory')
        seen.add(sid)
        windows = []
        for match in MARK.finditer(text):
            suffix = ARM.match(text, match.end()).group()
            terms = list(re.finditer(r'\S+',suffix))[:8]
            end = match.end() + (terms[-1].end() if terms else 0)
            windows.append((match.lastgroup,match.start(),match.end(),end))
        yield sid,text,windows


# One post-retrieval machine reading of the full sentence per matched position.
# A code records an overt discourse function or target, never the actor's mind.
# Numeric keys are fixed by input digests, sentence order and marker position.
READINGS = {
    'padt': {
        'fear': [9, 10, 17, 24],
        'regulation': [1, 12, 28, 29, 30],
        'research': [2],
        'coordination': [4, 26, 38, 42, 43, 44],
        'resource': [5, 33, 34, 35, 37, 40],
        'rights': [13, 18, 19],
        'donation': [20, 21],
        'devotion': [22],
        'position': [23],
        'protection': [25, 31, 32, 41],
        'conflict': [39],
        'other_use': [11],
        'cause': [3, 6, 7, 8, 14, 15, 16, 27, 36, 45],
    },
    'pud': {
        'regulation': [5, 15, 28],
        'resource': [1, 36],
        'climate': [2, 3, 16],
        'protection': [4, 22],
        'health': [17],
        'dialogue': [6],
        'unspecified': [8],
        'performance': [18, 19, 20, 38, 42],
        'feedback': [25],
        'coordination': [27],
        'pretext': [30],
        'research': [35],
        'avoidance': [37],
        'attributed_purpose': [39, 40],
        'security': [41],
        'business': [43],
        'other_use': [10, 11, 13, 14, 26, 31, 32, 33],
        'cause': [7, 9, 12, 21, 23, 24, 29, 34, 44, 45, 46],
    },
}
# Supplemental hypotheses after reading, with no hidden cause asserted.
# Even a single candidate leaves the open-set option active.
HYPOTHESES = {
    'fear': ['survival'],
    'security': ['survival'],
    'devotion': ['reverence'],
    'health': ['organic', 'survival'],
    'protection': ['survival'],
    'donation': ['reverence', 'kin'],
    'dialogue': ['kin'],
    'attributed_purpose': [],  # distinct and potentially conflicting readings
}


def read_codes(source):
    codes = {}
    for role, indices in READINGS[source].items():
        for i in indices:
            if i in codes:
                raise ValueError('duplicate position')
            codes[i] = role
    return codes


def report(source, path, engine):
    from collections import Counter
    codes = read_codes(source)
    counts = Counter()
    uses = Counter()
    items = []
    for sid, text, ws in rows(source, path):
        counts['sentences'] += 1
        counts['sentences_with_marker'] += bool(ws)
        raw = text.encode('utf8')
        # Exercise the source path independently of the narrower clause budget.
        if engine.decode(engine.encode(text)) != text:
            raise ValueError('surface mismatch')
        counts['recovered_source'] += 1
        # Original text remains unmodified, including quotes and punctuation.
        terms = engine.exact_terms(text)
        capped = len(terms) > engine.MAX_TERMS or len(raw) > 2048
        counts['over_budget'] += capped
        counts['admitted'] += not capped
        active = []
        if not capped:
            result = engine.analyze(text, sid, {})
            if result['authority'] != 'NONE' or result['actual_motive'] is not None:
                raise ValueError('unexpected authority')
            active = [result['nodes'][r['motive']]['data']['cue'] for r in result['statements']
                      if r['motive'] and result['nodes'][r['motive']]['status'] == 'PASS']
            counts['with_active_judgment'] += bool(result['active_judgments'])
            counts['with_active_stated_motive'] += bool(active)
            counts['with_active_judgment_and_marker'] += bool(ws and result['active_judgments'])
            counts['admitted_with_marker'] += bool(ws)
        for family, a, b, d in ws:
            index = len(items) + 1
            role = codes.pop(index)
            target = family != 'cause_control'
            uses[family+'_'+('other' if role == 'other_use' else 'fear' if role == 'fear'
                            else 'cause' if role == 'cause' else 'goal')] += 1
            start, stop, end = [len(text[:i].encode()) for i in (a,b,d)]
            if raw[start:stop].decode() != text[a:b]:
                raise ValueError('marker offsets')
            hits = []
            for i, term in enumerate(terms, 1):
                lo, hi = term['utf8_span']
                if lo < start or hi > end:
                    continue
                typ = engine.lex.LEX.get(engine.lex.POINTED.get(term['surface'],term['surface']))
                if typ in engine.lex.MOTIVES:
                    hits.append([lo,hi,typ])
            linked = None if capped else any(
                start <= terms[i-1]['utf8_span'][0] < end for i in active)
            candidates = HYPOTHESES.get(role, [])
            if target:
                counts['state_or_goal_markers'] += 1
                counts['state_or_goal_with_lexeme'] += bool(hits)
                counts['state_or_goal_admitted'] += not capped
                counts['state_or_goal_linked'] += bool(linked)
                if role != 'other_use':
                    counts['interpreted'] += 1
                    counts['no_assigned_family'] += not candidates
                    counts['multiple_possible'] += len(candidates)>1
            items.append(dict(n=index, id=sid, sha256=digest(raw), range=[start,stop,end],
                              marker_class=family, textual_code=role, possible=candidates,
                              lexeme_hits=hits, active_link_in_window=linked))
    if codes:
        raise ValueError('missing occurrences')
    return dict(source_sha256=PINS[source], counts=dict(counts), readings=dict(uses),
                occurrences=items)


def main():
    import argparse
    import json
    from pathlib import Path
    from collections import Counter
    import sys
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('padt', type=Path)
    p.add_argument('pud', type=Path)
    p.add_argument('--root', type=Path, default=Path.cwd(), help='NABT checkout')
    args = p.parse_args()
    root = args.root.resolve()
    sys.path[:0] = [str(root), str(root/'src')]
    from tools.grammar_catalog import thought116 as engine
    if engine.lex.MOTIVES != {'organic','survival','kin','reverence'}:
        raise ValueError('different hypothesis inventory')
    items = {name:report(name,getattr(args,name),engine) for name in PINS}
    result = dict(schema='nabt.thought116.motives-ud-audit.v1',
                  engine={name:digest((root/'tools/grammar_catalog'/name).read_bytes())
                          for name in ('thought116.py','thought_lexicon.py')},
                  machine_reading=True, human_adjudication=False, exhaustive=False,
                  authority='NONE', actual_motive=None, other_possible=True,
                  counts=dict(sum((Counter(i['counts']) for i in items.values()), Counter())),
                  readings=dict(sum((Counter(i['readings']) for i in items.values()), Counter())),
                  samples=items)
    # Counter.__add__ discards zero counts. Preserve explicit zeros.
    for row in items.values():
        for k in row['counts']:
            result['counts'].setdefault(k,0)
    print(json.dumps(result, sort_keys=True, separators=(',',':')))


if __name__ == '__main__':
    main()
