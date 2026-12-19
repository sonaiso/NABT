"""Offline PADT refit on Vform clusters, with frozen observation masks.

No POS, relation, root, lemma, head or other annotations are fed to the
scorer. Gold edges are a treebank proxy, not one's definition of Arabic
predication. Proposals cannot become licenses. Corpus files are not bundled.
"""
from pathlib import Path
from functools import lru_cache
from collections import Counter, defaultdict
from hashlib import sha256
from random import Random
import argparse
import json
import gzip
import unicodedata

PINS = {
    'train':'753c5a8f4fb43c7f990f790c53cfe07181a72bda1e0a81febff64384391805fb',
    'dev':'24098b7696c3934d42ea0344a11f92f50139083faa9d55437193c10fa1243cb0',
    'test':'d038b211a99d7a7ec54f4b13d55f54fc466ccabe9f6a09264288daefae7d6402'}
C = 'ابتثجحخدذرزسشصضطظعغفقكلمنهويء'
V = 'َُِْ'
G = ('ءها','عح','غخ','ق','ك','جشي','ض','ل','ن','ر','طدت','زسص','ظذث','ف','بمو')
MARKS = {'ً':0,'ٌ':1,'ٍ':2,'َ':0,'ُ':1,'ِ':2,'ْ':3}
SCHEMA='nabt.padt-a116-proposer.v1'
def require(ok,why):
    if not ok:
        raise ValueError(why)

def clusters(word):
    """Preserve byte evidence. A missing mark retains all four choices."""
    pieces=[]
    for c in word:
        if unicodedata.category(c).startswith('M') and pieces:
            pieces[-1]+=c
        else:
            pieces.append(c)
    return pieces

def mask(piece):
    c=piece[0]
    # These extra tags are kept out of the A116 candidate mask.
    base={'أ':'ء','إ':'ء','ؤ':'ء','ئ':'ء','آ':'ء','ٱ':'ا','ى':'ي','ة':'ه'}.get(c,c)
    marks=[MARKS[x] for x in piece[1:] if x in MARKS]
    if base not in C or len(marks)>1:
        return ()
    return tuple(4*C.index(base)+j for j in (marks or range(4)))

def encode(cells):
    addr=0
    for a in cells:
        require(type(a) is int and 0<=a<116,'A116')
        addr=116*addr+a+1
    return addr

def decode(n):
    require(type(n) is int and n>=0,'address')
    out=[]
    while n:
        n,c=divmod(n-1,116)
        out.append(c)
    return tuple(reversed(out))

@lru_cache(None)
def vectors(word):
    """Derived traits for proposals. No alignment is promoted."""
    ps=clusters(word)
    xs=tuple(mask(p) for p in ps)
    if not ps or not any(xs):
        k='D' if word.isnumeric() else 'SEP' if word in '،؟؛.,:؟!()«»' else 'OOV'
        return ('opaque:'+k,)*5
    token='.'.join(str(encode(x)) for x in xs)
    mark=''.join(str(a[0]%4) if len(a)==1 else '*' if a else 'x' for a in xs)
    base=''.join(C[a[0]//4] if a else '_' for a in xs)
    groups='.'.join(str(next((i for i,g in enumerate(G) if a in g),15)) for a in base)
    extras=''.join(c for c in word if c in 'إأآؤئٱةىًٌٍّ') or '-'
    return token,base,mark,groups,extras

def tokens(surfaces):
    v=[vectors(w) for w in surfaces]
    edge=('B',)*5
    for i,(a,b,m,g,e) in enumerate(v):
        left=v[i-1] if i else edge
        right=v[i+1] if i+1<len(v) else edge
        pos=str(min(i,9))
        atoms=a.split('.')
        basic=('w='+a,'b='+b,'m='+m,'g='+g,'o='+e,'L='+str(min(len(b),10)),
               '1='+atoms[0], '2='+'-'.join(atoms[:2]),'-1='+atoms[-1],'-2='+'-'.join(atoms[-2:]),
               '1m='+b[:1]+m,'-1m='+b[-1:]+m, '1b='+b[:1],'-1b='+b[-1:],
               'e='+m[-1:]+e,'beg='+b[:2],'end='+b[-2:],'tail='+m[-2:])
        context=('l='+left[0],'r='+right[0],'lm='+left[2],'rm='+right[2],
                 'lm+m='+left[2]+'/'+m,'m+rm='+m+'/'+right[2],
                 'lb+m='+left[1]+'/'+m, 'm+rb='+m+'/'+right[1],
                 'leftend='+left[2][-1:]+m[-1:],'rightend='+m[-1:]+right[2][-1:])
        yield basic+context+('i='+pos,'im='+pos+'/'+m,'ib='+pos+'/'+b,'eos='+str(i+1==len(v)),'bias')

def parse(directory,split):
    path=directory/(split+'.conllu')
    raw=path.read_bytes()
    require(sha256(raw).hexdigest()==PINS[split],'Different corpus version '+split)
    for block in raw.decode().strip().split('\n\n'):
        rows=[]
        uid=None
        for line in block.splitlines():
            if line.startswith('# sent_id = '): uid=line.split(' = ',1)[1]
            parts=line.split('\t')
            if parts[0].isdigit():
                _,_,_,pos,_,fts,head,rel,_,misc=parts
                v=next(s[6:] for s in misc.split('|') if s.startswith('Vform='))
                ft=dict(t.split('=',1) for t in fts.split('|') if '=' in t)
                rows.append((v,int(head)-1,rel,pos,ft))
        require(uid and rows and len([1 for t in rows if t[1]==-1])==1,'broken sentence')
        yield uid,rows

def gold(rows):
    """Smallest depth with an explicit UD subject. Preserve every tie."""
    edges=[]
    for i,(_,h,r,_,_) in enumerate(rows):
        if r.split(':')[0] not in ('nsubj','csubj') or h<0: continue
        k=h
        depth=0
        while rows[k][1]!=-1:
            k=rows[k][1]
            depth+=1
            require(depth<len(rows),'cycle')
        edges.append((depth,h,i))
    if not edges:return {(-1,-1)}
    first=min(edges)[0]
    return {(h,i) for d,h,i in edges if d==first}

def integer_features(features,index,learn):
    out=[]
    for row in features:
        if learn:
            out.append(tuple(index.setdefault(k,len(index)) for k in row))
        else:
            out.append(tuple(index[k] for k in row if k in index))
    return tuple(out)

def read_split(directory,split,index):
    data=[]
    for uid,rows in parse(directory,split):
        surfaces=[t[0] for t in rows]
        y=gold(rows)
        feats=integer_features(tokens(surfaces),index,split=='train')
        data.append((uid,surfaces,feats,y,[(t[3],t[4]) for t in rows]))
    return data

def score(weights,features):
    return sum(weights[f] for f in features)

def relation(x,y):
    d=y-x
    return 1+min(abs(d),10)+(11 if d<0 else 0)

def best(f,h,s,d):
    """Exact best ordered pair, or abstention. No gold edge at prediction."""
    hs=[score(h,row) for row in f]
    ss=[score(s,row) for row in f]
    result=(-1,-1)
    peak=d[0]
    # A skipped head cannot beat the best score under this bound.
    maxs=max(ss)+max(d[1:])
    for i,a in enumerate(hs):
        if a+maxs<=peak:continue
        for j,b in enumerate(ss):
            if i==j:continue
            value=a+b+d[relation(i,j)]
            if value>peak:
                peak=value
                result=(i,j)
    return result

def bump(f,pair,k,h,s,d):
    i,j=pair
    if i<0:
        d[0]+=k
        return
    for q in f[i]:h[q]+=k
    for q in f[j]:s[q]+=k
    d[relation(i,j)]+=k

def agreement(data,model,known=None,save=None):
    h,s,d=model
    t=Counter()
    report=[]
    for uid,words,f,y,g in data:
        i,j=pred=best(f,h,s,d)
        t['sentences']+=1
        t['exact_including_null']+=pred in y
        if i>=0:t['proposed']+=1
        if (-1,-1) not in y:
            t['has_edge']+=1
            t['exact']+=pred in y
            t['correct_head']+=any(i==x for x,z in y)
            t['first_word_head']+=any(x==0 for x,z in y)
            if known is not None and all(words[x] not in known for x,z in y):
                t['novel_predicate_forms']+=1
                t['novel_exact']+=pred in y
        else:
            t['no_explicit_pair']+=1
            t['correct_null']+=i<0
        if save:report.append([uid,list(pred),sorted(y)])
    if save:save.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')))
    return dict(t)

def refit(train,dev,n):
    h,s,d=[0]*n,[0]*n,[0]*23
    order=list(range(len(train)))
    rng=Random(116)
    trace=[]
    best_dev=-1
    for epoch in range(5):
        rng.shuffle(order)
        updates=0
        for at in order:
            _,_,f,y,_=train[at]
            p=best(f,h,s,d)
            if p not in y:
                z=min(y)
                bump(f,z,1,h,s,d)
                bump(f,p,-1,h,s,d)
                updates+=1
        perf=agreement(dev,(h,s,d))
        trace.append({'epoch':epoch+1,'updates':updates,'dev':perf})
        if perf['exact_including_null']>best_dev:
            selected=epoch+1
            best_dev=perf['exact_including_null']
            keep=(h[:],s[:],d[:])
    return keep,selected,trace

def auxiliary(train,test,n,trait):
    """Given an annotated verb position with this trait. No gold feature used."""
    def samples(split):
        for _,words,feats,_,extra in split:
            for word,f,(pos,ft) in zip(words,feats,extra):
                if pos in ('VERB','AUX') and trait in ft:
                    yield word,f,ft[trait]
    rows=list(samples(train)); counts=Counter(t for w,f,t in rows)
    choices=sorted(counts)
    common=counts.most_common(1)[0][0]
    weights={k:defaultdict(int) for k in choices}
    def predict(f):
        return max(choices,key=lambda k:sum(weights[k].get(j,0) for j in f))
    rng=Random(116)
    for epoch in range(3):
        rng.shuffle(rows)
        for word,f,target in rows:
            pred=predict(f)
            if target!=pred:
                for j in f:
                    weights[target][j]+=1
                    weights[pred][j]-=1
    by=Counter()
    for word,f,t in samples(test):
        pred=predict(f)
        by['gold.'+t]+=1;by['hit.'+t]+=t==pred
        by['n']+=1;by['correct']+=t==pred;by['majority']+=t==common
    return {k:{j:v for j,v in values.items() if v} for k,values in weights.items()},dict(by)

def run(directory,out):
    out.mkdir(exist_ok=True,parents=True)
    index={}
    train=read_split(directory,'train',index)
    dev=read_split(directory,'dev',index)
    test=read_split(directory,'test',index)
    seen={w for _,words,_,_,_ in train for w in words}
    model,epoch,trace=refit(train,dev,len(index))
    test_result=agreement(test,model,seen,out/'test_pairs.json')
    auxiliary_scores={}
    aux={}
    for field in ('Aspect','Voice','Person'):
        aux[field],auxiliary_scores[field]=auxiliary(train,test,len(index),field)
    # Sparse rows and their ordered keys fully recover the independent heads.
    keys=list(index)
    rows=[[i,u,v] for i,(u,v) in enumerate(zip(model[0],model[1])) if u or v]
    payload={'schema':SCHEMA,'pins':PINS,'authority':'NONE','keys':keys,'rows':rows,
             'distance':model[2],'auxiliary':aux}
    blob=json.dumps(payload,separators=(',',':'),ensure_ascii=False).encode()
    b=gzip.compress(blob,compresslevel=6,mtime=0)
    (out/'weights.json.gz').write_bytes(b)
    replay=json.loads(gzip.decompress(b))
    require(replay['keys']==keys and replay['schema']==SCHEMA,'changed features')
    h=[0]*len(keys);s=[0]*len(keys)
    for i,u,v in replay['rows']:h[i]=u;s[i]=v
    transferred=(h,s,replay['distance'])
    require(model==transferred and agreement(test,transferred,seen)==test_result,'replay')
    for k,v in aux.items():
        for label,body in v.items():
            require(body=={int(i):w for i,w in replay['auxiliary'][k][label].items()},'aux')
    metrics={'schema':SCHEMA,'authority':'NONE','train':len(train),'dev':len(dev),'test':test_result,
             'gold':'nearest explicit nsubj/csubj arc(s) to UD root; coordinates from 0; -1 means no such edge',
             'pins':PINS,'epoch':epoch,'trace':trace,'given_annotated_verb_position':auxiliary_scores,
             'feature_count':len(index),'nonzero_pair_rows':len(rows),'uncompressed_sha256':sha256(blob).hexdigest(),
             'weights_sha256':sha256(b).hexdigest(),'exact_integer_replay':True}
    (out/'metrics.json').write_text(json.dumps(metrics,indent=2,sort_keys=True)+'\n')
    print(test_result,auxiliary_scores,flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input',type=Path)
    ap.add_argument('output',type=Path)
    a=ap.parse_args()
    run(a.input,a.output)
