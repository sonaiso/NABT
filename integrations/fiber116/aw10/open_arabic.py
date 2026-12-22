"""Diagnostic only: learn three sentence-level UD proxies from # text, never Vform.

No approval or action authority. The CLI is a local replay interface.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

try:
    from tools.grammar_catalog.fiber116_open import encode
except ModuleNotFoundError as exc:
    if exc.name not in {"tools", "tools.grammar_catalog", "tools.grammar_catalog.fiber116_open", "nabt", "nabt.alphabet"}:
        raise
    if __package__:
        from .tape import encode
    else:
        from tape import encode

D = Path(__file__).resolve().parent
WEIGHTS = D / "open_arabic.npz"
RESULTS = D / "open_arabic.json"
PINS = (
    "f17d622ec46e34d0839551dbe1ec879eaa48d168f3c06e566674c34462d0fe61",
    "a6d574a46815f6d6e7fa2e92944a2bbde0acaad5013010d92a99f1ef711ce17b",
)
NAMES = ("isnad", "tadmin", "taqyid")
LABELS = ({"nsubj","csubj"}, {"ccomp","acl"}, {"amod","nmod"})
WIDTH = 16384
OFF = {"cell":1, "mask":117, "scalar":233}


def read_ud(path, pin):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f"Unexpected input {path} (SHA256 mismatch)")
    texts, labels = [], []
    for sentence in raw.decode("utf-8").strip().split("\n\n"):
        lines = sentence.splitlines()
        originals = [line[len("# text = "):] for line in lines if line.startswith("# text = ")]
        if len(originals) != 1 or not originals[0]:
            raise ValueError("Expected exactly one raw # text field")
        deps=set()
        for line in lines:
            if not line or line.startswith("#"):
                continue
            columns=line.split("\t")
            if columns[0].isdecimal():
                deps.add(columns[7].split(":")[0])
        if not deps:
            raise ValueError("Missing basic edges")
        texts.append(originals[0])
        labels.append([bool(deps & group) for group in LABELS])
    return texts, np.array(labels, dtype=np.int8)


def features(text):
    """Sparse unsigned 2-5-grams across all raw symbols, including boundaries."""
    if not isinstance(text,str) or not text.strip():
        raise ValueError("Non-empty Arabic text required")
    # Typed integer tape: masked carriers and scalar punctuation stay distinct.
    seq = np.array([0x130000] + [OFF[k]+v for k,v in encode(text)] + [0x130001],dtype=np.uint64)
    state = seq.copy()
    keys = []
    for n in range(2, min(len(seq),5)+1):
        state = state[:-1]*np.uint64(16777619) ^ seq[n-1:]
        mix = (state ^ (state >> np.uint64(17)) ^ np.uint64(104729*n))*np.uint64(11400714819323198485)
        keys.append(mix >> np.uint64(50))
    ix, count = np.unique(np.concatenate(keys),return_counts=True)
    return ix.astype(np.int32), 1+np.log(count)


def score(text,model):
    idx,values=features(text)
    values*=model["idf"][idx]
    norm=np.linalg.norm(values)
    length=(np.log1p(len(text))-model["mean"])/model["std"]
    return (values/norm) @ model["w"][idx] + length*model["len_w"]+model["bias"]


def predict(text,path=WEIGHTS):
    with np.load(path,allow_pickle=False) as m:
        if int(m["version"])!=1 or m["w"].shape!=(WIDTH,3):
            raise ValueError("Invalid reader")
        margins=score(text,m)
    return dict(authority="NONE",schema="awamil.raw-proxies.v1",outputs={
        name:{"margin":float(v),"present":bool(v>=0)} for name,v in zip(NAMES,margins)
    })


def metrics(y, pred):
    if not len(y):
        return None
    out={}
    for k,name in enumerate(NAMES):
        tn,fp,fn,tp=map(int,np.bincount(2*y[:,k]+pred[:,k],minlength=4))
        def div(x,y):
            return x/y if y else 0.0
        p=div(2*tp,2*tp+fp+fn)
        n=div(2*tn,2*tn+fp+fn)
        out[name]=dict(tn=tn,fp=fp,fn=fn,tp=tp,positive_f1=p,negative_f1=n,
             sensitivity=div(tp,tp+fn),specificity=div(tn,tn+fp),macro_f1=(p+n)/2)
    return dict(n=len(y),mean_macro_f1=float(np.mean([obj["macro_f1"] for obj in out.values()])),
        joint_exact=int((pred==y).all(axis=1).sum()),by_relation=out)


def fit(texts, y):
    from scipy.sparse import csr_matrix,hstack
    from sklearn.linear_model import LogisticRegression

    ix,values=[],[]
    ptr=[0]
    for t in texts:
        i,v=features(t)
        ix.append(i); values.append(v);ptr.append(ptr[-1]+len(i))
    X=csr_matrix((np.concatenate(values),np.concatenate(ix),np.array(ptr)),shape=(len(texts),WIDTH))
    idf=np.log((1+len(texts))/(1+np.asarray(X.getnnz(0))))+1
    X.data*=idf[X.indices]
    X.data/=np.repeat(np.sqrt(X.multiply(X).sum(axis=1).A1),np.diff(X.indptr))
    length=np.log1p([len(t) for t in texts])
    mu,sd=length.mean(),length.std()
    z=((length-mu)/sd)[:,None]
    def learn(matrix):
        out=[]
        for j in range(3):
            model=LogisticRegression(class_weight="balanced",solver="liblinear",C=4.0,random_state=116,
                tol=1e-7,max_iter=2000).fit(matrix,y[:,j])
            out.append(np.r_[model.coef_[0],model.intercept_])
        return np.stack(out,axis=1)
    all_coeffs=learn(hstack([X,z],format="csr"))
    return dict(version=1,mean=mu,std=sd,idf=idf,w=all_coeffs[:-2],len_w=all_coeffs[-2],
                bias=all_coeffs[-1],majority=(2*y.sum(0)>=len(y)).astype(np.int8),baseline=learn(z))


def experiment(path1,path2,train):
    texts,labels=read_ud(path1,PINS[0])
    if train:
        model=fit(texts,labels)
        np.savez_compressed(WEIGHTS,**model)
    with np.load(WEIGHTS,allow_pickle=False) as weights:
        model=dict(weights)
    # No held-out data enter training, standardization, IDF, or class weighting.
    tests,truth=read_ud(path2,PINS[1])
    assert len(texts)==6075 and len(tests)==1000
    seen=set(texts); counts=Counter(tests)
    overlap=np.array([t in seen for t in tests])
    exact=np.array([counts[t]>1 for t in tests])
    z=(np.log1p([len(t) for t in tests])-model["mean"])/model["std"]
    preds={"majority":np.tile(model["majority"],(len(tests),1)),
           "length":z[:,None]*model["baseline"][0]+model["baseline"][1]>=0,
           "cv116_length":np.stack([score(t,model) for t in tests])>=0}
    subsets={"all":np.ones(len(tests),dtype=bool),"overlap_train":overlap,
             "no_overlap_train":~overlap,"repeated_test":exact}
    result=dict(schema="awamil.raw-proxies.v1",authority="NONE",pins=PINS,
           train_n=len(texts),train_distinct=len(seen),train_positive=dict(zip(NAMES,map(int,labels.sum(0)))),
           test_n=len(tests),test_distinct=len(counts),test_overlap_rows=int(overlap.sum()),
           repeated_test_rows=int(exact.sum()),subsets={
           part:{name:metrics(truth[mask],p[mask]) for name,p in preds.items()} for part,mask in subsets.items()})
    if train:
        RESULTS.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    elif json.loads(RESULTS.read_text())!=json.loads(json.dumps(result)):
        raise RuntimeError("Evaluation no longer matches the archived scores.")
    print(json.dumps({k:(v["mean_macro_f1"],v["joint_exact"]) for k,v in result["subsets"]["all"].items()}))
    print("test overlap",int(overlap.sum()),"repeated",int(exact.sum()))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    commands=cli.add_subparsers(dest="mode",required=True)
    commands.add_parser("predict").add_argument("text")
    for cmd in ("fit","verify"):
        run=commands.add_parser(cmd)
        run.add_argument("padt_train")
        run.add_argument("pud_test")
    args=cli.parse_args()
    if args.mode=="predict":
        print(json.dumps(predict(args.text),ensure_ascii=False))
    else:
        experiment(args.padt_train,args.pud_test,args.mode=="fit")
