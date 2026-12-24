"""Frozen prospective panel. Batch forward for a contrast-channel audit only."""
import json, hashlib, sys, itertools, math
from pathlib import Path
import numpy as np
from tools.grammar_catalog import sanad116 as p, sanad_allam as net
ROOT=Path(__file__).resolve().parent
CANDIDATE='b832780dcf8c1ac2766315426c3ef68647820f99285b65b3466e9cf6c51f18cf'
PANEL='8e29ab550faf11bd471055a7c5661fea0a9ef3f6f31fdd626d431912d6c7e2c0'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def check(base,asset,output):
    panel=ROOT/'fresh_sanad.json'
    assert sha(panel)==PANEL and sha(asset)==CANDIDATE
    data=json.loads(panel.read_text())
    assert len(data)==45 and len(set(q['text'] for q in data))==45
    policy=json.loads(p.read_asset('contrast.json'))
    old=net.array_asset('projection.npz')
    with np.load(asset,allow_pickle=False)as pack:new=dict(pack)
    texts=[q['text']for q in data]
    raw=net.Checkpoint(base.resolve()).forward(texts)
    _,ctx=net.forward(raw['x'],net.fp(raw['z']),raw['norm'],net.array_asset('adapted.npz'))
    for i,r in enumerate(data):
        t=r['text'];terms=net.chars(t)
        focus=p.segment(t)
        features=p.sparse(t,terms,net.encode)
        assert features and focus and not any(q in t for q in '?؟«»"')
        cpu=p.logits(features,policy)
        a,b=raw['words'][i:i+2]
        x=p.neural_features(np,ctx[-1][a:b],focus,terms)
        def state(proj):
            z=x@proj['W']+proj['B']
            assert np.isfinite(z).all()
            return p.state([u+policy['neural_multiplier']*round(float(v)*policy['unit']) for u,v in zip(cpu,z,strict=True)])
        before=state(old);trial=state(new)
        after=before if trial=='SUFFICIENT' and before!='SUFFICIENT' else trial
        assert after!='SUFFICIENT' or before==after
        r.update(surface=p.state(cpu),before=before,unguarded=trial,after=after)
    groups={k:[t for t in data if t['group']==k] for k in sorted({r['group'] for r in data})}
    assert len(groups)==15 and all(set(t['label']for t in g)==set(p.LABELS3)for g in groups.values())
    def metrics(k):
        return dict(correct=sum(r[k]==r['label']for r in data),triples=sum(all(t[k]==t['label']for t in g)for g in groups.values()),
             false_sufficient=sum(r[k]=='SUFFICIENT' and r['label']!='SUFFICIENT'for r in data),
             blocked_as_sufficient=sum(r[k]=='SUFFICIENT' and r['label']=='BLOCKED'for r in data),
             per_class=[sum(r[k]==r['label']==label for r in data)for label in p.LABELS3])
    result={k:metrics(k) for k in ['surface','before','unguarded','after']}
    diffs=[sum(int(t['after']==t['label'])-int(t['before']==t['label']) for t in g)for g in groups.values()]
    result['paired_group_p']=sum(abs(sum(a*b for a,b in zip(diffs,signs)))>=abs(sum(diffs))for signs in itertools.product((-1,1),repeat=len(diffs)))/2**len(diffs)
    output.write_text(json.dumps(dict(panel=PANEL,head=CANDIDATE,metrics=result,rows=data),ensure_ascii=False,indent=2)+'\n')
    print(result)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    check(*map(Path,sys.argv[1:]))
