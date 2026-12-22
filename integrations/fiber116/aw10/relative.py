"""Finite learned offsets. Each path remains anchored to one training tuple."""
from collections import Counter
import json
import os
from tape import terms,bare
from reader import D,read
from joint import project, KEYS
from experiment import primitive, fields, write


def train():
    tr = read('stimuli.json')['data']['train']
    weights = []
    for j,c in enumerate(read('coupling.json')):
        g,d = c['governor'],c['dependent']
        if not g or not d:
            continue
        counts = Counter(terms(tr[i]['text'])[g-1][0] for i in c['train'])
        affix = os.path.commonprefix([bare(w) for w in counts]) if g==d and len(counts)>1 else ''
        weights.append(dict(pattern=j,delta=d-g,anchors=dict(counts),prefix=affix))
    write('offsets.json',weights)


def relocate(text,proposal,weights):
    # Anchor before applying an offset. Avoid selecting between equal matches.
    p = proposal['reranked']
    fallback = dict(after=p,rule='unchanged',options=[])
    if not p or not p['governor']:
        return fallback
    pattern = proposal['candidates'][0]['pattern']
    law = weights.get(pattern)
    if law is None:
        return fallback
    tt = terms(text)
    options = []
    for i,(word,span) in enumerate(tt,1):
        j = i+law['delta']
        if not 1<=j<=len(tt):
            continue
        exact = word in law['anchors']
        raw = any(bare(w)==bare(word) for w in law['anchors'])
        prefix = bool(law['prefix']) and bare(word).startswith(law['prefix'])
        if not (exact or raw or prefix):
            continue
        options.append(dict(strength=3 if exact else 2 if raw else 1,
                      cue_token=span,target_token=tt[j-1][1],
                      values=dict(p,governor=i,dependent=j)))
    if not options:
        return fallback
    best = max(o['strength'] for o in options)
    top = [o for o in options if o['strength']==best]
    return dict(after=top[0]['values'] if len(top)==1 else None,
                rule='relative' if len(top)==1 else 'ambiguous',options=options)


def evaluate():
    weights = {v['pattern']:v for v in read('offsets.json')}
    results={}
    used = {primitive(r['text']) for v in read('stimuli.json')['data'].values() for r in v}
    for source in ['blind','prospective']:
        rows = read(source+'.json')
        assert len({primitive(r['text']) for r in rows}-used)==len(rows)
        used.update(primitive(r['text']) for r in rows)
        for r in rows:
            assert r['factor'] in range(1,101) and 0<=r['governor']<=len(terms(r['text']))
            assert 1<=r['dependent']<=len(terms(r['text']))
        for kind,func in [('written',str),('bare',bare)]:
            ts = [func(r['text']) for r in rows]
            base = project(ts)
            prev = [b['reranked'] or dict.fromkeys(KEYS) for b in base]
            paths = [relocate(t,b,weights) for t,b in zip(ts,base)]
            curr = [p['after'] or dict.fromkeys(KEYS) for p in paths]
            def ok(r,p):
                return all(r[k]==p[k] for k in KEYS)
            result = dict(n=len(rows),independent=fields(rows,[r['independent'] for r in base]),
                      before=fields(rows,prev),after=fields(rows,curr),
                      gained=sum(ok(r,b) and not ok(r,a) for r,a,b in zip(rows,prev,curr)),
                      lost=sum(ok(r,a) and not ok(r,b) for r,a,b in zip(rows,prev,curr)),
                      ambiguous=sum(p['rule']=='ambiguous' for p in paths))
            print(source,kind,result['before']['joint'],result['after']['joint'],result['lost'])
            results[source+'_'+kind] = dict(**result,paths=paths)
    write('relative_results.json',results)


if __name__=='__main__':
    import sys
    if '--fit' in sys.argv:
        train()
    if '--evaluate' in sys.argv:
        evaluate()
