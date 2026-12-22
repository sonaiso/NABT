"""Exploratory question-marker transfer after inspecting an earlier reader's errors.

fit/verify take PADT train, PUD test, PADT test in that order. Training uses
only the first file; predict takes one string. No speech-act authorization.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import unicodedata

import numpy as np

from open_arabic import features, WIDTH, PINS as SOURCE_PINS
from pud_force import bare, terms, opener, score, strip_terminal, PINS, OPENERS

D = Path(__file__).resolve().parent
WEIGHTS = D / "transfer_force.npz"
REPORT = D / "transfer_force.json"
CUT = 0.5
CLEAR = OPENERS - {"ما", "من", "أي"}


def read(path, pin):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f"Unexpected data for {path}")
    texts = [line[len("# text = "):].rstrip() for line in raw.decode("utf8").splitlines()
             if line.startswith("# text = ")]
    return [strip_terminal(t) for t in texts], np.array([t.endswith(("?", "؟")) for t in texts])


def tokens(t):
    # Strip all punctuation, including internal question marks, before both
    # channels. No gold annotation, document ID or editorial segmentation.
    s = bare(" ".join("".join(" " if unicodedata.category(c).startswith("P") else c
                                for c in t).split()))
    if not s:
        return np.empty(0,dtype=int), np.empty(0,dtype=float)
    words = s.split()
    first = words[0]
    prefix = first[1:] if first[:1] in {"ف","و"} and first[1:] in OPENERS else first
    coarse = np.array([prefix in CLEAR, prefix in OPENERS - CLEAR,
                       any(v in CLEAR for v in words[1:])],dtype=float)
    i, v = features(s)
    j, w = features(" ".join(words[:2]))
    return (np.r_[i,j+WIDTH,2*WIDTH+np.arange(3)],
            np.r_[v/np.linalg.norm(v),w/np.linalg.norm(w),coarse])


def train(texts, y):
    from scipy.sparse import csr_matrix
    from sklearn.linear_model import LogisticRegression
    col, val, ptr = [],[],[0]
    for text in texts:
        ii, vv = tokens(text)
        col.append(ii); val.append(vv); ptr.append(ptr[-1]+len(ii))
    x = csr_matrix((np.concatenate(val),np.concatenate(col),ptr),shape=(len(y),2*WIDTH+3))
    fit = LogisticRegression(C=2.,solver="liblinear",class_weight="balanced",
                             random_state=116,tol=1e-7,max_iter=2000).fit(x,y)
    np.savez_compressed(WEIGHTS, weight=fit.coef_[0], bias=fit.intercept_[0],
                        cut=np.array(CUT), version=np.array(1))


def infer(text,m):
    t=strip_terminal(text)
    ids,vals=tokens(t)
    margin=float(vals @ m["weight"][ids] + m["bias"])
    is_question=margin>=0
    covered=bool(len(ids) and abs(margin)>=float(m["cut"]) and is_question==opener(t))
    return dict(authority="NONE",proxy_question=is_question,margin=margin,
                selective=("question" if is_question else "other") if covered else "defer")


def panel(name,path,training,model,previous):
    ts,y=read(path,PINS[name])
    output=[infer(t,model) for t in ts]
    all_pred=np.array([v["proxy_question"] for v in output])
    covered=np.array([v["selective"]!="defer" for v in output])
    overlap=np.array([t in training for t in ts])
    old=previous["reports"][name]
    assert old["source_sha256"]==PINS[name] and old["questions"]==int(sum(y))
    assert old["opener"]==score(y,[opener(t) for t in ts])
    def compare(mask):
        if not mask.any():return None
        v=mask&covered
        tp=int(sum(y&v&all_pred));fp=int(sum(~y&v&all_pred))
        tn=int(sum(~y&v&~all_pred));fn=int(sum(y&v&~all_pred))
        pos=int(sum(mask&y))
        return dict(n=int(mask.sum()),positives=pos,
             fixed_reader=score(y[mask],all_pred[mask]),
             conservative=dict(coverage=float(v.sum()/mask.sum()), covered=int(v.sum()),
                deferred=int((mask&~covered).sum()),deferred_questions=int((mask&y&~covered).sum()),
                tp=tp,fp=fp,tn=tn,fn=fn,
                precision=tp/(tp+fp) if tp+fp else None,
                recall_all_positives=tp/pos if pos else None,
                selective_accuracy=(tp+tn)/int(v.sum()) if v.any() else None))
    return dict(sha256=PINS[name],prior_style=old["model"],opener=old["opener"],
                all=compare(np.ones(len(y),bool)),train_overlap_after_strip=compare(overlap),
                excluding_overlap_after_strip=compare(~overlap))


def run(args):
    ts,y=read(args.train,SOURCE_PINS[0])
    if args.mode=="fit":train(ts,y)
    with np.load(WEIGHTS,allow_pickle=False) as m:
        model=dict(m)
    assert float(model["cut"])==CUT and int(model["version"])==1
    prev=json.loads((D/"pud_force.json").read_text())
    res=dict(schema="awamil.exploratory-marker.v1",authority="NONE",
        text_ar="تجربة لاحقة بعد الاطلاع على إخفاق القارئ السابق. الهدف علامة الاستفهام الختامية، ولا تكفي لتعيين قصد المتكلم. لم تعتمد العتبة على نتائج مجموعتي الاختبار.",
        method="Single class-balanced logistic C=2 on unmarked A116 2–5 grams of full text and first two words, with opener features. Cut 0. Conservative output requires |margin|>=0.5 plus agreement with the previous opener rule. Recall denominator includes deferred positives.",
        train_sha256=SOURCE_PINS[0],train_n=len(ts),train_positive=int(sum(y)),
        train_empty_after_stripping=ts.count(""),train_distinct=len(set(ts)),
        prior_report_sha256=sha256((D/"pud_force.json").read_bytes()).hexdigest(),
        panels={k:panel(k,getattr(args,k),set(ts),model,prev) for k in PINS})
    if args.mode=="fit":
        REPORT.write_text(json.dumps(res,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    elif res!=json.loads(REPORT.read_text()):
        raise RuntimeError("Saved diagnostic did not reproduce")
    for k,v in res["panels"].items():
        print(k,v["all"],"overlap",v["train_overlap_after_strip"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest="mode",required=True)
    for name in ("fit","verify"):
        p=subs.add_parser(name)
        for file in ("train","pud","padt"):p.add_argument(file)
    subs.add_parser("predict").add_argument("text")
    args=cli.parse_args()
    if args.mode=="predict":
        with np.load(WEIGHTS,allow_pickle=False) as model:print(json.dumps(infer(args.text,model)))
    else:run(args)
