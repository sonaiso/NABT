"""Research readouts. Raw Unicode enters the feature path, never proof or test labels."""
from __future__ import annotations
import json
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
import numpy as np
from tape import bare, bits, terms

D = Path(__file__).resolve().parent
LINKS = ['isnad','tadmin','taqyid']
REG = .12


def read(name):
    return json.loads((D/name).read_bytes())


def design():
    source = read('stimuli.json')
    base = source['data']['train']
    speech = [r for r in read('speech.json') if r['split']=='train']
    return {'factor':(base + [dict(r,text=bare(r['text'])) for r in base], source['classes']),
            'style':(speech,{'style':sorted({r['style'] for r in speech}),
                             **{k:[False,True] for k in LINKS}})}


def labels(rows, classes):
    def truth(r,k):
        return k in r['relations'] if k in LINKS else r[k]
    return np.asarray([[truth(r,k)==v for k,vs in classes.items() for v in vs] for r in rows],
                      dtype=np.float64)


@lru_cache(maxsize=6400)
def features(t,mode='full'):
    """Two channels: aligned typed code groups and deliberately unaligned bit windows."""
    tt = terms(t)
    x = Counter()
    def put(k,v=1.):
        x[k] += v
    if mode in ('full','bits'):
        stream = bits(t)
        for n in (9,15):
            for i in range(0,len(stream)-n+1,3):
                put(('b',stream[i:i+n]),.14)
        put(('start',stream[:18]),.5)
    if mode != 'bits':
        put(('len',len(tt)),.75)
        for p in '«»؟':
            if p in t:
                put(('p',p),4.)
        for i,(word,_) in enumerate(tt):
            for ch,u in enumerate(dict.fromkeys([word,bare(word)])):
                code = bits(u)
                put(('w',code),3.5)
                if mode != 'bag':
                    put(('slot',i,code),1.6)
                    if i == 0:
                        put(('first',code),2.5)
                for n in (1,2):
                    head,tail = bits(u[:n]),bits(u[-n:])
                    put(('h',head),.7)
                    put(('e',tail),.55)
                    if mode != 'bag':
                        put(('pre',i,head),.68)
                        put(('post',i,tail),.55)
                for j in range(len(u)-1):
                    put(('bigram',bits(u[j:j+2])),.45)
    den = math.sqrt(sum(v*v for v in x.values())) or 1.
    return {k:v/den for k,v in x.items()}


def product(xs,ys):
    # Vocabulary is fixed by support rows. Test-only features enter the L2 norm only.
    keys = {}
    try:
        from scipy.sparse import csr_matrix
    except ImportError:
        return np.array([[sum(v*y.get(k,0.) for k,v in x.items()) for y in ys] for x in xs])
    def sparse(rows,fit):
        data,indices,indptr = [],[],[0]
        for row in rows:
            for key,value in row.items():
                col = keys.setdefault(key,len(keys)) if fit else keys.get(key)
                if col is not None:
                    indices.append(col)
                    data.append(value)
            indptr.append(len(data))
        return csr_matrix((data,indices,indptr),shape=(len(rows),len(keys)))
    b = sparse(ys,True)
    return (sparse(xs,False) @ b.T).toarray()


def kernel(texts, support, mode='full'):
    return product([features(t,mode) for t in texts],[features(t,mode) for t in support])


def fit(gram, targets):
    return np.linalg.solve(gram + REG*np.eye(len(gram)),targets)


def train():
    store = {}
    for key,(rows,classes) in design().items():
        xs = [r['text'] for r in rows]
        alpha = fit(kernel(xs,xs),labels(rows,classes))
        scale = np.maximum(np.max(abs(alpha),axis=0),1.e-10)/32767
        store[key+'_q'] = np.rint(alpha/scale).astype('<i2')
        store[key+'_s'] = scale
        store[key+'_support'] = np.array(xs)
        store[key+'_classes'] = json.dumps(classes,ensure_ascii=False)
    np.savez_compressed(D/'weights.npz',**store)


def unpack(scores, classes):
    out = []
    for row in scores:
        p,r = 0,{}
        for k,vs in classes.items():
            a = row[p:p+len(vs)]
            r[k] = vs[int(a.argmax())] if (a==a.max()).sum()==1 else None
            p += len(vs)
        out.append(r)
    return out


def load(key):
    with np.load(D/'weights.npz',allow_pickle=False) as z:
        return (z[key+'_support'].tolist(),json.loads(str(z[key+'_classes'])),
                z[key+'_q']*z[key+'_s'])


def predict(texts, key):
    support,classes,a = load(key)
    return unpack(kernel(texts,support) @ a,classes)


def explain(text, key):
    support,classes,a = load(key)
    f = features(text)
    similarities = product([f],[features(t) for t in support])[0]
    row = similarities @ a
    answers = unpack([row],classes)[0]
    width = len(classes[key])
    winner, second = np.argsort(-row[:width],kind='stable')[:2]
    delta = a[:,winner]-a[:,second]
    # Exact linear decomposition of rank-1 minus rank-2 margin on this tape.
    attr = {k:0. for k in f}
    for s,d in zip(support,delta):
        for k,v in features(s).items():
            if k in f:
                attr[k] += v*f[k]*d
    margin = float(row[winner]-row[second])
    assert abs(sum(attr.values())-margin)<1.e-7
    result = dict(proposed=answers, runner_up=classes[key][second],margin=margin,
                  notable_terms=[(k,float(attr[k])) for k in sorted(attr,key=lambda k:-abs(attr[k]))[:6]])
    if key=='factor':
        tt = terms(text)
        for field in ('governor','dependent'):
            j = answers[field]
            result[field+'_token_utf8'] = tt[j-1][1] if j and j<=len(tt) else None
    return result


def diagnostic(text):
    if not 0<len(text.encode())<=1024 or not terms(text) or len(terms(text))>12:
        raise ValueError('Diagnostic limited to 1–12 tokens and 1024 bytes')
    return {'authority':'NONE','text':text,'tape_bits':bits(text),
            **{key:explain(text,key) for key in ('factor','style')}}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--train',action='store_true')
    parser.add_argument('--text')
    args = parser.parse_args()
    if args.train:
        train()
    if args.text:
        print(json.dumps(diagnostic(args.text),ensure_ascii=False,indent=2))
