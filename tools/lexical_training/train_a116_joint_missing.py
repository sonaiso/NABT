"""Deterministic small proposal head fit on declared FDE premise availability.

Not a JAIS/ALLaM checkpoint, a linguistic parser, or an admission owner.
Training and holdout masks are disjoint. The exact FDE oracle remains external.
"""
import argparse
import itertools
import json
import math
from pathlib import Path

PATH = Path(__file__).parent / "data/a116_joint_missing_v1.json"
N = 5
MASKS = list(itertools.product((0,1), repeat=N))
TRAIN = [x for x in MASKS if sum(x)%2==0]
TEST = [x for x in MASKS if sum(x)%2==1]

def sig(z):
    return 1.0/(1.0+math.exp(-z))

def forward(w, x):
    return [sig(row[-1]+sum(a*b for a,b in zip(row[:-1],x))) for row in w]

def metrics(w, masks):
    p=[forward(w,x) for x in masks]
    target=[[1-a for a in x] for x in masks]
    return {"masks":len(masks),
            "exact_masks":sum([int(a>=0.5) for a in row]==y for row,y in zip(p,target)),
            "brier":round(sum((a-b)**2 for row,y in zip(p,target) for a,b in zip(row,y))/(N*len(masks)),12)}

def train():
    base=[[0.0]*(N+1) for _ in range(N)]
    w=[r[:] for r in base]
    for _ in range(600):
        g=[[0.0]*(N+1) for _ in range(N)]
        for x in TRAIN:
            p=forward(w,x)
            for i,z in enumerate(p):
                err=z-(1-x[i])
                for j,a in enumerate(x):g[i][j]+=err*a
                g[i][-1]+=err
        for i in range(N):
            for j in range(N+1):w[i][j]-=0.4*g[i][j]/len(TRAIN)
    w=[[round(a,12) for a in row] for row in w]
    test=metrics(w,TEST)
    if test["exact_masks"]!=len(TEST) or metrics(w,MASKS)["exact_masks"]!=len(MASKS) or not test["brier"]<metrics(base,TEST)["brier"]:
        raise ValueError("Proposal promotion gate failed")
    return {"schema":"nabt.a116-joint-missing-head.v1","weights":w,"initial_weights":base,
            "input_order":["identity","entry","mode","trace","rule"],
            "fit":{"epochs":600,"learning_rate":0.4,"train_masks":len(TRAIN),"test_masks":len(TEST),
                   "changed_parameters":sum(a!=b for x,y in zip(w,base) for a,b in zip(x,y)),
                   "baseline_test":metrics(base,TEST),"trained_test":test,"all_masks":metrics(w,MASKS)},
            "authority":"PROPOSAL_ONLY","pretrained_llm_modified":False}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    a=p.parse_args();m=train()
    if a.check:
        expected=json.loads(PATH.read_text())
        if m!=expected:raise ValueError("Frozen proposal weights differ from training replay")
    else:PATH.write_text(json.dumps(m,indent=2)+"\n")
    print(json.dumps(m["fit"],sort_keys=True))
if __name__=="__main__":main()
