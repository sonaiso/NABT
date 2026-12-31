"""Publish only typed synthetic aggregates. No PR events or untrusted command input."""
from __future__ import annotations
from datetime import date
from pathlib import Path
import argparse, json, os, re, subprocess, tempfile, time

HERE = Path(__file__).resolve().parent
ROOT = 'NABT_SMART_SYNTHETIC.json'
INBOX = 'evidence/smart106_synthetic'
CODE = ['ops/smart106/Journal.lean', 'ops/smart106/Equivalence.lean', 'ops/smart106/publish.py',
        '.github/workflows/smart106-synthetic.yml']
TARGET = 'refs/heads/main'
METRICS = {
  'controlled_field': 'eligible previous retained lost gained current',
  'factorial_test': 'press administrative educational families trials swapped unsafe missing',
  'learner': ('total before after lost gained negatives false_before false_after positives '
              'true_before true_after families whole_before whole_after parameters'),
}
def ensure(ok, message):
    if not ok: raise ValueError(message)

def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)

def decode(raw):
    def pairs(entries):
        d = dict(entries)
        ensure(len(d) == len(entries), 'duplicate key')
        return d
    return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs)

def validate(row):
    ensure(type(row) is dict and set(row)=={'id','parent','date','kind','metrics'}, 'record schema')
    for field in ('id','parent'):
        ensure(type(row[field]) is str and (field=='parent' and row[field]=='seed' or
               re.fullmatch(r'S106\.[0-9]{3,9}',row[field])), 'identifier')
    d = date.fromisoformat(row['date'])
    ensure(d.isoformat()==row['date'] and d>=date(2026,12,28), 'calendar')
    k, m = row['kind'], row['metrics']
    ensure(k in METRICS and type(m) is dict and set(m)==set(METRICS[k].split()), 'aggregate fields')
    ensure(all(type(x) is int and 0<=x<=10**9 for x in m.values()), 'invalid count')
    if k=='factorial_test':
        ensure(m['trials']==1440 and m['families']==120 and
               max(m[d] for d in ('press','administrative','educational'))<=40 and
               m['swapped']<=480 and m['unsafe']+m['missing']<=1440,'factorial totals')
    elif k=='controlled_field':
        ensure(0<m['eligible'] and m['previous']+m['gained']<=m['eligible'] and
               m['previous']==m['retained']+m['lost'] and m['current']==m['retained']+m['gained'],'retention totals')
    else:
        n=m['total']
        ensure(0<m['families']<=n and n%m['families']==0 and m['negatives']+m['positives']==n
               and m['parameters']>0 and m['lost']<=m['before'] and m['before']+m['gained']<=n
               and m['before']+m['gained']==m['after']+m['lost'],'learning totals')
        for side in ('before','after'):
            whole=m['whole_'+side]
            ensure(m['false_'+side]<=m['negatives'] and m['true_'+side]<=m['positives']
                   and m[side]<=m['negatives']-m['false_'+side]+m['true_'+side]
                   and whole*(n//m['families'])<=m[side]<=n-(m['families']-whole),'subtotals')
    return row

def wire(row):
    return dict(key=row['id'],parent=row['parent'],day=date.fromisoformat(row['date']).toordinal(),
                body=canonical(row))

def typed_python(req):
    """Typed wire semantics mirrored by typedPython in Equivalence.lean."""
    old, delta = req['previous'], req['incoming']
    if req['expected'] != len(old) or req['proposed'] != old + delta:
        return False
    seen = {'warm','step','cal','recovered','seed'}
    past = []
    for row in old + delta:
        if not row['key'] or not row['parent'] or row['day'] <= 0:
            return False
        if row['key'] in seen or row['parent'] not in seen:
            return False
        if not all(prev['day'] <= row['day'] for prev in past):
            return False
        seen.add(row['key'])
        past.append(row)
    return True

def certify(lean,version,prior,new,proposed):
    req=dict(expected=version,previous=list(map(wire,prior)),
             incoming=list(map(wire,new)),proposed=list(map(wire,proposed)))
    r=subprocess.run([lean,'-DwarningAsError=true','--run',str(HERE/'Journal.lean')],
                     input=canonical(req).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=150)
    yes = typed_python(req)
    expected_reply = (0,b'ACCEPT\n') if yes else (1,b'REJECT\n')
    ensure((r.returncode,r.stdout)==expected_reply,'Lean/Python disagreement or checker failure')
    if not yes:
        raise ValueError('Lean refused the proposed transition or the checker failed')

def render(history):
    doc=dict(schema='nabt.smart106.synthetic.v1',scope='SYNTHETIC_ONLY',revision=len(history),
             adoption_authorized=False,open_arabic_certified=False,history=history)
    return (json.dumps(doc,ensure_ascii=True,indent=2,allow_nan=False)+'\n').encode()

def reconcile(lean,old,entries):
    prior=[] if old is None else decode(old)['history']
    ensure(type(prior) is list and (old is None or old==render(prior)), 'noncanonical dashboard')
    todo={k:validate(row) for k,row in entries.items()}
    ensure(all(k==r['id'] for k,r in todo.items()),'file key mismatch')
    for row in prior:
        ensure(row['id'] in todo and canonical(todo.pop(row['id']))==canonical(row),'history deleted or revised')
    available={'seed',*(x['id'] for x in prior)}
    batch=[]
    while todo:
        ready=[r for r in todo.values() if r['parent'] in available]
        ensure(ready,'missing parent or cycle')
        row=min(ready,key=lambda r:(r['date'],r['id']))
        available.add(row['id']);batch.append(todo.pop(row['id']))
    data=render(prior+batch)
    # Check the actual serialized proposal, including every canonical record.
    certify(lean,len(prior),prior,batch,decode(data)['history'])
    return data

def git(*args,data=None,env=None):
    return subprocess.run(['git',*args],input=data,env=env,stdout=subprocess.PIPE,check=True).stdout

def build(lean,commit):
    for name in CODE:
        ensure(git('show',commit+':'+name)==(HERE.parents[1]/name).read_bytes(),'publisher changed, run newest workflow')
    names=git('ls-tree','-r','--name-only',commit,'--',INBOX).decode().splitlines()
    entries={}
    for path in names:
        ensure(re.fullmatch(INBOX+r'/S106\.[0-9]{3,9}\.json',path),'unexpected input path')
        ensure(int(git('cat-file','-s',commit+':'+path))<=4096,'receipt too large')
        entries[Path(path).stem]=decode(git('show',commit+':'+path))
    ensure(entries,'no aggregate receipts')
    old=git('show',commit+':'+ROOT) if git('ls-tree',commit,'--',ROOT) else None
    return old,reconcile(lean,old,entries)

def publish(lean,*,before_push=None):
    # A successful non-forced fast-forward is the linearization point.
    for attempt in range(8):
        git('fetch','--quiet','--no-tags','--depth=1','origin',TARGET)
        base=git('rev-parse','FETCH_HEAD').decode().strip()
        old,new=build(lean,base)
        if old==new:
            print('Already current:',base)
            return
        with tempfile.TemporaryDirectory() as work:
            env=dict(os.environ,GIT_INDEX_FILE=str(Path(work)/'index'))
            git('read-tree',base,env=env)
            blob=git('hash-object','-w','--stdin',data=new).decode().strip()
            git('update-index','--add','--cacheinfo','100644',blob,ROOT,env=env)
            tree=git('write-tree',env=env).decode().strip()
            git('config','--local','user.name','github-actions[bot]')
            git('config','--local','user.email','41898282+github-actions[bot]@users.noreply.github.com')
            tip=git('commit-tree',tree,'-p',base,'-m','Refresh validated synthetic SMART totals').decode().strip()
            ensure(git('diff','--name-only',base,tip).decode().splitlines()==[ROOT],'outside publication scope')
            if before_push:before_push(attempt)
            result=subprocess.run(['git','push','--quiet','origin',tip+':'+TARGET])
            if not result.returncode:
                print('Published revision',decode(new)['revision'],tip)
                return
            latest=git('ls-remote','origin',TARGET).decode().split()[0]
            ensure(latest!=base,'push rejected without a concurrent update')
            time.sleep(min(2**attempt,8))
    raise RuntimeError('contention limit exceeded')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--lean',required=True)
    p.add_argument('--push',action='store_true')
    args=p.parse_args()
    if args.push:publish(args.lean)
    else:
        old,new=build(args.lean,'HEAD')
        ensure(new==old,'dashboard needs an update')
        print('Checked revision',decode(new)['revision'])
