"""Reverse engineer short, falsifiable conditions on predictions (not an owner)."""
from collections import defaultdict, Counter
from itertools import combinations
from pathlib import Path
import json
import numpy as np
from tape import bits, bare, terms
from reader import read, load, predict, D


def atoms(text):
    # A clause is a set of prerequisites over one immutable occurrence.
    found = defaultdict(list)
    quoted = text.startswith('«') and text.endswith('»')
    found['quote='+str(int(quoted))].append([0,len(text.encode())])
    tt = terms(text)
    for i,(word,span) in enumerate(tt):
        for v in dict.fromkeys((word,bare(word))):
            if not v:
                continue
            for kind,u in [('word',v),('prefix',v[:2]),('suffix',v[-2:])]:
                found[kind+'='+bits(u)].append(span)
            if i==0:
                found['first='+bits(v)].append(span)
                found['head='+bits(v[0])].append(span)
        if i==len(tt)-1:
            found['end='+bits(word[-1])].append(span)
    return {k:[list(x) for x in sorted(set(map(tuple,v)))] for k,v in found.items()}


def learn(texts, targets):
    hits, groups = defaultdict(int),defaultdict(int)
    for i,(t,y) in enumerate(zip(texts,targets,strict=True)):
        groups[y] |= 1<<i
        for a in atoms(t):
            hits[a] |= 1<<i
    # Exact finite search: minimum number of atoms subject to zero teacher
    # counterexamples and support >=2. Then prefer coverage, fewer bits, text order.
    candidates = defaultdict(list)
    viable = sorted(k for k,v in hits.items() if v.bit_count()>=2)
    def record(keys,hit):
        if hit.bit_count()<2:
            return
        y = targets[(hit & -hit).bit_length()-1]
        if hit & ~groups[y]==0:
            candidates[y].append((keys,hit))
    for key in viable:
        record((key,),hits[key])
    for a,b in combinations(viable,2):
        record((a,b),hits[a]&hits[b])
    rules = []
    for y,pairs in candidates.items():
        remaining = groups[y]
        for keys,hit in sorted(pairs,key=lambda p:(len(p[0]),-p[1].bit_count(),sum(map(len,p[0])),p[0])):
            if hit & remaining:
                rules.append(dict(out=y,requires=list(keys),support=hit.bit_count(),
                                  training_ids=[i for i in range(len(texts)) if hit>>i & 1]))
                remaining &= ~hit
                if not remaining:
                    break
    return rules


def apply(rules, observations):
    out = defaultdict(list)
    for j,row in enumerate(rules):
        if all(a in observations for a in row['requires']):
            out[row['out']].append(j)
    return dict(out)


def assess(rows, field, teacher, rules):
    counts = Counter(n=len(rows))
    logs = []
    for row,y in zip(rows,teacher,strict=True):
        live = atoms(row['text'])
        candidates = apply(rules,live)
        if len(candidates)==1:
            counts['unique']+=1
            counts['unique_correct']+=int(row[field] in candidates)
            counts['unique_teacher_agreement']+=int(y in candidates)
        else:
            counts['ambiguous' if candidates else 'deferred']+=1
        counts['contains_gold']+=int(row[field] in candidates)
        # Hit every path for a candidate, not just the first witness.
        for alt,paths in candidates.items():
            family = [set(rules[i]['requires']) for i in paths]
            removed = set()
            while family:
                freq = Counter(x for p in family for x in p)
                atom = min(freq,key=lambda x:(-freq[x],x))
                removed.add(atom)
                family = [p for p in family if atom not in p]
            # Inclusion minimal cut, not a global minimum over all subsets.
            for atom in sorted(removed):
                if all((removed-{atom}).intersection(rules[i]['requires']) for i in paths):
                    removed.remove(atom)
            surviving = {k:v for k,v in live.items() if k not in removed}
            after = apply(rules,surviving)
            assert alt not in after and set(after)<=set(candidates)
            assert all(alt in apply(rules,{**surviving,k:live[k]}) for k in removed)
            assert apply(rules,{**surviving,**{k:live[k] for k in removed}})==candidates
            counts['candidate_replays']+=1
            counts['other_lost']+=len(candidates)-1-len(after)
            if len(logs)<4:
                logs.append(dict(text=row['text'],candidate=alt,paths=paths,
                         withdrawn={k:live[k] for k in sorted(removed)},after=list(after)))
    return dict(counts),logs


def main():
    packet = read('stimuli.json')
    data = packet['data']
    active = list(data.values())
    governor = packet['classes']['factor']
    with np.load(D/'observed.npz') as mat:
        pred = [governor[v] for v in mat['reference'][:,0]]
    tr = data['train']
    speech = read('speech.json')
    styles = [r for side in ('train','test') for r in speech if r['split']==side]
    sp = [p['style'] for p in predict([r['text'] for r in styles],'style')]
    output = {}
    for field,sets,teacher in [('factor',data,pred),('style',dict(train=styles[:84],test=styles[84:]),sp)]:
        train = sets['train']
        rules = learn([r['text'] for r in train],teacher[:len(train)])
        for rule in rules:
            assert set(teacher[i] for i in rule['training_ids'])=={rule['out']}
        info = dict(paths=len(rules),outputs=len({r['out'] for r in rules}),
                    teacher_outputs=len(set(teacher[:len(train)])),splits={})
        p = 0
        for name,rows in sets.items():
            result,logs = assess(rows,field,teacher[p:p+len(rows)],rules)
            p += len(rows)
            info['splits'][name]=result
            if name in ['test','fresh']:
                info['examples']=logs
        assert p==len(teacher)
        output[field]=info
        (D/(field+'_rules.json')).write_text(json.dumps(rules,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    (D/'distilled.json').write_text(json.dumps(output,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    for k,info in output.items():
        print(k, info['outputs'],info['paths'],info['splits']['test' if k=='style' else 'fresh'])


if __name__=='__main__':
    main()
