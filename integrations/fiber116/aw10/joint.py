"""Follow-up on independently predicted but incompatible labels. Research only."""
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json
import numpy as np

import reader
import distill
import open_arabic
import transfer_force
from gates import MATRIX, SCHEMAS
from tape import terms

KEYS = ('factor','relation','dependent','governor')


def train():
    groups = defaultdict(list)
    for i,row in enumerate(reader.read('stimuli.json')['data']['train']):
        groups[tuple(row[k] for k in KEYS)].append(i)
    forms = [dict(zip(KEYS,t),train=ids) for t,ids in sorted(groups.items())]
    (reader.D/'coupling.json').write_text(json.dumps(forms,ensure_ascii=False,indent=1)+'\n',encoding='utf8')


def project(texts):
    support,classes,a = reader.load('factor')
    outputs = reader.kernel(texts,support) @ a
    base = reader.unpack(outputs,classes)
    patterns = reader.read('coupling.json')
    columns = {}
    offset = 0
    for k,values in classes.items():
        columns[k]={v:offset+i for i,v in enumerate(values)}
        offset+=len(values)
    results = []
    for text,z,p in zip(texts,outputs,base):
        ts = terms(text)
        candidates = []
        for idx,row in enumerate(patterns):
            if row['factor']!=p['factor'] or max(row['governor'],row['dependent'])>len(ts):
                continue
            score = sum(float(z[columns[k][row[k]]]) for k in KEYS[1:])
            candidates.append(dict(values={k:row[k] for k in KEYS},score=score,pattern=idx))
        candidates.sort(key=lambda c:-c['score'])
        tie = len(candidates)>1 and candidates[0]['score']==candidates[1]['score']
        top = candidates[0]['values'] if candidates and not tie else None
        results.append(dict(independent=p,observed_tuple=any(p==c['values'] for c in candidates),
                            reranked=top,candidates=candidates))
    return results


def trace(t,criterion):
    # Reference questions are attached, never silently satisfied by a label.
    if criterion not in MATRIX:
        raise ValueError('Select an explicit criterion from 01 to 15')
    result = reader.diagnostic(t)
    result['coupling'] = project([t])[0]
    from relative import relocate
    weights = {v['pattern']:v for v in reader.read('offsets.json')}
    result['relative'] = relocate(t,result['coupling'],weights)
    result['source_sha256'] = sha256(t.encode()).hexdigest()
    observed = distill.atoms(t)
    ids = set()
    for field in ['factor','style']:
        rules = reader.read(field+'_rules.json')
        out = distill.apply(rules,observed)
        result[field]['induced_paths'] = [dict(id=i,proposal=k,requires={a:observed[a] for a in rules[i]['requires']})
                                         for k,paths in out.items() for i in paths]
        if field=='factor':
            ids.update(out)
            ids.add(result[field]['proposed'][field])
    result['grammatical_hypotheses'] = [
        dict(id=g,name=SCHEMAS[str(g)]['name'],
             role_options=[{k:r[k] for k in ('role','effect','signs')} for r in SCHEMAS[str(g)]['roles']],
             pending=SCHEMAS[str(g)]['conditions'],veto_questions=SCHEMAS[str(g)]['blockers'])
        for g in sorted(i for i in ids if i)]
    result['criterion'] = {k:MATRIX[criterion][k] for k in ['id','title','requirements']}
    result['links_ud_proxy']=open_arabic.predict(t)
    with np.load(transfer_force.WEIGHTS,allow_pickle=False) as model:
        result['question_mark_proxy']=transfer_force.infer(t,model)
    result['state']='awaitEvidence'
    result['licensed']=False
    return result


def evaluate():
    data = reader.read('stimuli.json')['data']
    out = {}
    for name,rows in data.items():
        if name=='train':
            continue
        cases = project([r['text'] for r in rows])
        def hit(p,r):
            return bool(p) and all(p[k]==r[k] for k in KEYS)
        def count(field):
            return sum(hit(p[field],r) for p,r in zip(cases,rows))
        out[name]=dict(n=len(cases),outside_observed=sum(not p['observed_tuple'] for p in cases),
             before=count('independent'),after=count('reranked'),
             missing=sum(p['reranked'] is None for p in cases),
             lost=sum(hit(p['independent'],r) and not hit(p['reranked'],r) for p,r in zip(cases,rows)))
    path = reader.D/'joint_results.json'
    path.write_text(json.dumps(out,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    print(out)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--fit',action='store_true')
    parser.add_argument('--text')
    parser.add_argument('--criterion')
    args = parser.parse_args()
    if args.fit:
        train()
        evaluate()
    if args.text:
        print(json.dumps(trace(args.text,args.criterion),ensure_ascii=False,indent=1))
