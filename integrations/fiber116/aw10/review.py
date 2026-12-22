"""Create independently ordered, unlabelled review sheets. No human judgement implied."""
import csv
import argparse
from pathlib import Path
from random import Random
from hashlib import sha256
from collections import Counter
from reader import read

FIELDS = ['id','text','factor','governor','dependent','relation','style','isnad','tadmin','taqyid','alternatives','note']


def corpus():
    texts = [s['example'] for s in read('schemas.json').values()]
    texts += [r['text'] for f in ('blind','prospective') for r in read(f+'.json')]
    texts += [r['text'] for r in read('speech.json') if r['split']=='test']
    data = {sha256(t.encode()).hexdigest()[:16]:t for t in texts}
    assert len(data)==len(texts)==194
    return data


def create(folder):
    folder.mkdir(parents=True,exist_ok=True)
    for i in [1,2]:
        rows = list(corpus().items())
        Random(116+i).shuffle(rows)
        with (folder/('review'+str(i)+'.csv')).open('x',encoding='utf-8-sig',newline='') as out:
            w=csv.DictWriter(out,fieldnames=FIELDS)
            w.writeheader()
            for uid,t in rows:
                w.writerow(dict(id=uid,text=t))


def load_sheet(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        data=list(csv.DictReader(f))
    if len(data)!=len(corpus()) or {r['id']:r['text'] for r in data}!=corpus():
        raise ValueError('Duplicate/changed rows or identifiers')
    return {r['id']:r for r in data}


def agreement(a,b):
    for k in FIELDS[2:-2]:
        pairs=[(a[i][k].strip(),b[i][k].strip()) for i in a if a[i][k].strip() and b[i][k].strip()]
        n=len(pairs)
        if n==0:
            print(k,'no paired annotations')
            continue
        ca,cb=[Counter(c) for c in zip(*pairs)]
        pe=sum(ca[x]*cb[x] for x in ca)/n**2
        po=sum(x==y for x,y in pairs)/n
        print(k,'paired',n,'agreement',po,'kappa',(po-pe)/(1-pe) if pe<1 else None)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--create',type=Path)
    cli.add_argument('--compare',type=Path,nargs=2)
    args=cli.parse_args()
    if args.create:
        create(args.create)
    if args.compare:
        agreement(*map(load_sheet,args.compare))
