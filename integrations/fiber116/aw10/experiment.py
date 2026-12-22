"""Reproduce measurements from the small frozen arrays, with no network or GPU."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
import numpy as np
from reader import D, read, load, labels, kernel, fit, LINKS, unpack, predict
from tape import terms, bare
from open_arabic import metrics
from allam_probe import tasks, signature


def write(name,obj):
    (D/name).write_text(json.dumps(obj,ensure_ascii=False,indent=1)+'\n',encoding='utf8')


def old_system(pack):
    with np.load(D/'observed.npz',allow_pickle=False) as arr:
        w = dict(arr)
    assert str(w['digest']) == sha256((D/'stimuli.json').read_bytes().strip()).hexdigest()
    h = np.tanh(w['x'] @ w['projection']+w['bias'])
    classes = pack['classes']
    n = len(pack['data']['train'])
    a = np.column_stack([h,np.ones(len(h))])
    scores, head_results = [], {}
    for j,k in enumerate(classes):
        y = h @ w[k]+w[k+'_bias']
        assert np.array_equal(y.argmax(1),w['reference'][:,j])
        est,_,rank,_ = np.linalg.lstsq(a[:n],y[:n],rcond=None)
        y_hat = a[n:] @ est
        head_results[k] = dict(rank=int(rank),columns=a.shape[1],
            max_test_logit_error=float(abs(y_hat-y[n:]).max()),
            test_top1_equal=int((y_hat.argmax(1)==y[n:].argmax(1)).sum()),
            max_parameter_error=float(abs(est-np.vstack([w[k],w[k+'_bias']])).max()))
        scores.append(y)
    impact = np.mean(abs(h[:n]),0)*np.mean(abs(w['factor']),1)
    top = np.argsort(-impact)[:4]
    rand = np.random.default_rng(116).choice(np.setdiff1d(np.arange(h.shape[1]),top),4,replace=False)
    def drop(ix):
        # Remove full contribution of the chosen coordinates, then restore.
        delta = h[n:,ix] @ w['factor'][ix]
        y = scores[0][n:]
        return dict(indices=ix.tolist(),flips=int(((y-delta).argmax(1)!=y.argmax(1)).sum()),
                    recovered=int(((y-delta+delta).argmax(1)==y.argmax(1)).sum()))
    return unpack(np.hstack(scores)[n:],classes),dict(train=n,test=len(h)-n,
            matched_native_predictions=len(h),heads=head_results,top=drop(top),random=drop(rand))


def compare(y,a,b):
    wins = sum(u!=r and v==r for r,u,v in zip(y,a,b))
    losses = sum(u==r and v!=r for r,u,v in zip(y,a,b))
    d = wins+losses
    return dict(wins=wins,losses=losses,unchanged_accuracy=len(y)-d,
                exact_two_sided_p=min(1.,2*sum(math.comb(d,j) for j in range(min(wins,losses)+1))/2**d))


def fields(rows,pred):
    keys = ['factor','relation','governor','dependent']
    return {**{k:sum(p[k]==r[k] for p,r in zip(pred,rows)) for k in keys},
            'joint':sum(all(p[k]==r[k] for k in keys) for p,r in zip(pred,rows))}


def first(t):
    ts = terms(t)
    return bare(ts[0][0]) if ts else ''


def shortcuts(train,test,k):
    bank = defaultdict(Counter)
    total = Counter()
    for r in train:
        total[r[k]] += 1
        bank[first(r['text'])][r[k]] += 1
    majority = total.most_common(1)[0][0]
    return {'majority':sum(r[k]==majority for r in test),
            'opener':sum((bank[first(r['text'])] or total).most_common(1)[0][0]==r[k] for r in test)}


def primitive(t):
    return ''.join(c for c in bare(t) if c.isalnum())


def run_factors(pack):
    data = pack['data']
    sets = {k:v for k,v in data.items() if k!='train'}
    old,reverse = old_system(pack)
    texts = [r['text'] for rows in sets.values() for r in rows]
    new = predict(texts,'factor')
    support,classes,_ = load('factor')
    x = data['train']
    y = labels(x,classes)
    modes = {}
    for mode in ['bits','bag','full']:
        source = support[:len(x)]
        aa = fit(kernel(source,source,mode),y)
        modes[mode] = unpack(kernel(texts,source,mode) @ aa,classes)
    start,results,cases = 0,{},{}
    seen = set(map(primitive,support))
    schemas = read('schemas.json')
    for key,rows in sets.items():
        ii = slice(start,start+len(rows))
        before,after,owner = old[ii],new[ii],pack['authored'][ii]
        start += len(rows)
        gold = [r['factor'] for r in rows]
        correct = [len(ps)==1 and ps[0]==[r['factor'],r['relation']] for ps,r in zip(owner,rows)]
        results[key] = dict(n=len(rows), normalized_seen=sum(primitive(r['text']) in seen for r in rows),
            native=fields(rows,before),new=fields(rows,after),
            shortcuts=shortcuts(x,rows,'factor'),
            unaugmented={k:fields(rows,v[ii]) for k,v in modes.items()},
            authored=dict(covered=sum(bool(p) for p in owner),unique_correct_pair=sum(correct),
                          ambiguous=sum(len(p)>1 for p in owner)),
            paired_factor=compare(gold,[r['factor'] for r in before],[r['factor'] for r in after]))
        if key in ['fresh','raw']:
            recs = []
            for r,p,q in zip(rows,before,after):
                s = schemas[str(r['factor'])]
                recs.append(dict(id=s['id'],group=s['group'],text=r['text'],
                             expected=[r[k] for k in classes],native=[p[k] for k in classes],
                             updated=[q[k] for k in classes]))
            cases[key] = recs
    assert start==len(old)==len(new)==len(pack['authored'])
    stripped = [r['text'].rstrip('.،!؟') for r in sets['fresh']]
    results['fresh_without_terminal_punctuation'] = fields(sets['fresh'],predict(stripped,'factor'))
    write('by_factor.json',dict(columns=list(classes),**cases))
    return {'splits':results,'reconstruction':reverse}


def rate(rows,pred):
    return sum(x==r['style'] for x,r in zip(pred,rows))


def speech():
    rows = read('speech.json')
    tr,te = [[r for r in rows if r['split']==s] for s in ('train','test')]
    assert not set(primitive(r['text']) for r in tr)&set(primitive(r['text']) for r in te)
    support,classes,a = load('style')
    texts = [r['text'] for r in te]
    masked = [r['text'].replace(r['cues'][0],'',1).strip() for r in te]
    assert all(u!=v for u,v in zip(texts,masked))
    restored = []
    for t,r in zip(texts,te):
        i = t.index(r['cues'][0])
        u,v = t[:i],t[i+len(r['cues'][0]):]
        restored.append(u+r['cues'][0]+v)
    pred = predict(texts,'style')
    removed = predict(masked,'style')
    assert predict(restored,'style')==pred
    expected = np.array([[k in r['relations'] for k in LINKS] for r in te],dtype=np.int8)
    guess = np.array([[bool(r[k]) for k in LINKS] for r in pred],dtype=np.int8)
    base = np.tile(np.mean([[k in r['relations'] for k in LINKS] for r in tr],axis=0)>.5,(len(te),1))
    modes = {}
    for mode in ['bits','bag','full']:
        coeff = fit(kernel(support,support,mode),labels(tr,classes))
        out = unpack(kernel(texts,support,mode) @ coeff,classes)
        modes[mode] = rate(te,[p['style'] for p in out])
    # Binary khabar/insha evaluated separately. Also retain the two side recalls.
    y = [r['style']=='khabar' for r in te]
    z = [r['style']=='khabar' for r in pred]
    res = dict(train=len(tr),test=len(te),style=rate(te,[p['style'] for p in pred]),
        style_controls=shortcuts(tr,te,'style'),modes=modes,
        khabar_recovered=sum(u and v for u,v in zip(y,z)),khabar_n=sum(y),
        insha_recovered=sum(not u and not v for u,v in zip(y,z)),insha_n=len(te)-sum(y),
        cue_removed_consistency=rate(te,[p['style'] for p in removed]),
        style_flips=sum(p['style']!=q['style'] for p,q in zip(pred,removed)),restored=len(te),
        links=metrics(expected,guess),links_majority=metrics(expected,base.astype(np.int8)))
    write('by_style.json',[dict(id=r['id'],text=r['text'],style=r['style'],links=r['relations'],
          full=p,removed=q,masked=t) for r,p,q,t in zip(te,pred,removed,masked)])
    return res


def probes():
    archive = np.load(D/'kernel.npz',allow_pickle=False)
    result = {}
    for k,(tr,te) in tasks().items():
        raw = [bare(r['text']) for r in tr+te]
        assert signature(raw)==str(archive[k+'_digest'])
        classes = {k:sorted({r[k] for r in tr})}
        n = len(tr)
        target = labels(tr,classes)
        gold = [r[k] for r in te]
        surface = kernel(raw,raw[:n])
        neural = archive[k+'_full'].astype(float)
        def evaluate(g):
            return unpack(g[n:] @ fit(g[:n],target),classes)
        full = evaluate(neural)
        m = dict(train=n,test=len(te),normalized_test_overlap=len(set(raw[:n])&set(raw[n:])),
                 a116=sum(r[k]==y for r,y in zip(evaluate(surface),gold)),
                 allam=sum(r[k]==y for r,y in zip(full,gold)),
                 mixed=sum(r[k]==y for r,y in zip(evaluate((neural+surface)*.5),gold)))
        coeff = fit(neural[:n],target)
        for key in ['top','random']:
            def counterfactual(sfx):
                return unpack(archive[k+'_'+key+sfx].astype(float) @ coeff,classes)
            alt,rest = counterfactual(''),counterfactual('_restored')
            m[key] = dict(flips=sum(u!=v for u,v in zip(alt,full)),
                          correct=sum(r[k]==y for r,y in zip(alt,gold)),
                          restored=sum(r==u for r,u in zip(rest,full)))
        result[k] = m
    return result


def run():
    pack = read('stimuli.json')
    report = dict(authority='NONE',speech=speech(),**run_factors(pack))
    if (D/'kernel.npz').exists():
        report['pinned_base_probe'] = probes()
    write('results.json',report)
    print(json.dumps({k:(v['native']['factor'],v['new']['factor']) for k,v in
        report['splits'].items() if 'native' in v}))
    print('style',report['speech']['style'],'/42')
    print(report.get('pinned_base_probe','no checkpoint matrix'))


if __name__=='__main__':
    run()
