"""Replay the retained research mask certificate; never infer source authenticity."""
import json
from pathlib import Path
p=Path(__file__).with_name("joint_frontiers.json")
def check():
    d=json.loads(p.read_text());rows=d["rows"]
    if len(rows)!=387 or len({tuple(r["ids"]) for r in rows})!=387:raise ValueError("identity count")
    if sum(r["n"] for r in rows)!=7291 or sum(r["reported_roles"] for r in rows)!=801:raise ValueError("source report counts")
    impossible=0;count=0
    for r in rows:
        c=r["differences"];f=r["minimal_masks"]
        if any(type(m) is not int or not 0<=m<128 for m in c+f):raise ValueError("invalid mask")
        good=[m for m in range(128) if all(m&x for x in c)]
        expected=[m for m in good if not any(n!=m and n&m==n for n in good)]
        if sorted(f)!=expected:raise ValueError("not exhaustive minimum by inclusion")
        count+=len(f);impossible+=not len(f)
    if (count,impossible)!=(1906,18):raise ValueError("frontier coverage mismatch")
    return {"identities":387,"frontiers":count,"impossible":impossible,"source_authority":False}
if __name__=="__main__":print(check())
