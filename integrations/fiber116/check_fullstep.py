"""Offline, dependency-light audit. Never writes to the installed weight locations."""
import experiment_parent as archive
import argparse
from base64 import b64decode, b64encode
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT/'src')]
from nabt.alphabet import CARRIERS, HARAKAT
from tools.grammar_catalog import fiber116_open, fiber116
from verify_need_spans import key, score, check
from check_thought import gold_spans
from instantiate import verify

RUN = HERE / 'fullstep_results'
STEP = 'd414e3441b8c2900176b9400a307749897531a99b88486256e6192f9419205bc'
FRESH = 'da8de22eecf8a33a9a5f2b7c23b26e3575eafb900b59f5b8af21fbd0aca7042c'
TOTAL = 7000559616
LM = 'lm_head.weight'
EMB = 'model.embed_tokens.weight'


def digest(blob):
    return sha256(blob).hexdigest()


def read(file):
    return json.loads(file.read_bytes())


def write(file, value):
    with file.open('x') as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def bounds(lean):
    src = HERE/'OpenBounds.lean'
    raw = subprocess.check_output([lean,'-j1','-DwarningAsError=true','--run',str(src)],
                                  cwd=ROOT/'formal', text=True)
    lines = raw.splitlines()
    names = re.findall(r'^theorem ([a-z_]+)',src.read_text(),re.M)
    check(len(set(names))==len(names)==20,'unexpected proof inventory')
    for name,audit in zip(names,lines[:-1],strict=True):
        title = "'OpenBounds."+name+"' "
        check(audit.startswith(title),'unexpected proof audit')
        if 'depends on axioms:' in audit:
            check(set(audit.split('[',1)[1].rstrip(']').split(', ')) <=
                  {'propext','Quot.sound','Classical.choice'}, 'unexpected dependency')
        else:
            check(audit.endswith('does not depend on any axioms'),'missing axiom report')
    data = json.loads(lines[-1])
    check([r[0] for r in data[:116]]==[c+v for c in CARRIERS for v in HARAKAT],'cell registry')
    check([r[0] for r in data[116:145]]==list(CARRIERS),'mask registry')
    for text,tape,restored in data:
        check(fiber116_open.encode(text)==tape and text==restored==fiber116_open.decode(tape),
              'disagreement with source reader')
    return dict(lean=len(names),tape_cases=len(data))


def sizes():
    d,h,v=4096,11008,64000
    specs = {EMB:d*v,LM:d*v,'model.norm.weight':d}
    for i in range(32):
        prefix=f'model.layers.{i}.'
        for key in ('q','k','v','o'):
            specs[prefix+'self_attn.'+key+'_proj.weight']=d*d
        for key in ('gate','up','down'):
            specs[prefix+'mlp.'+key+'_proj.weight']=d*h
        for key in ('input','post_attention'):
            specs[prefix+key+'_layernorm.weight']=d
    return specs


def totals(stats):
    table=sizes()
    check(stats.keys()==table.keys() and len(table)==291,'missing or extra trainable tensor')
    sums = Counter()
    for name, (domain, grads, changes) in stats.items():
        check(all(type(x) is int for x in (domain,grads,changes)) and
              table[name]==domain>=grads>=changes>0,'invalid tensor count')
        sums.update(parameters=domain,nonzero_grad=grads,changed=changes)
    check(sums['parameters']==TOTAL,'wrong model count')
    return dict(sums)


def capsule(path):
    # Read a fixed format only. Before and after values are the raw BF16 words.
    source=path.read_bytes()
    header_size, = struct.unpack_from('<Q',source)
    header=json.loads(source[8:8+header_size])
    buf=memoryview(source)[8+header_size:]
    check(set(header)=={'index','before','after'},'unrecognized patch')
    n, = header['index']['shape']
    fields = {}
    for k,width in [('index',4),('before',2),('after',2)]:
        rec=header[k]
        start,end=rec['data_offsets']
        check(rec['dtype']==('I32' if k=='index' else 'BF16') and rec['shape']==[n]
              and 0<=start<end<=len(buf) and end-start==n*width,'shape error')
        fields[k]=buf[start:end].cast('i' if width==4 else 'H')
    return fields


def local_patch(patch,summary,*,expected_step=STEP):
    """Audit every address and compute the effective eight-row image."""
    check(sys.byteorder=='little','little-endian patch reader required')
    raw=(patch/'fullstep.json').read_bytes()
    check(digest(raw)==expected_step,'wrong patch manifest')
    meta=json.loads(raw)
    book=fiber116._ledger()
    projection=book['projection']
    pinned={4096*int(t)+k for t in projection['coordinates'] for k in projection['indices']}
    rows=archive.rows()
    weights=bytearray(b64decode(rows['data'],validate=True))
    check(digest(weights)==rows['sha256']==meta['vocabulary_rows'],'changed parent')
    counts=Counter()
    for key, r in meta['stats'].items():
        check([r[k] for k in ('parameters','nonzero_grad','changed')]==summary[key],'wrong total')
        previous = -1
        changes = 0
        for block in r['blocks']:
            path=patch/block['file']
            check(path.parent==patch and not path.is_symlink()
                  and digest(path.read_bytes())==block['sha256'],'changed tensor')
            fields=capsule(path)
            for i,a,b in zip(fields['index'],fields['before'],fields['after'],strict=True):
                check(previous<i<r['parameters'] and a!=b and (b&0x7f80)!=0x7f80,
                      'noncanonical address or invalid BF16')
                if key==EMB and i in pinned:
                    counts['embedding_overlap']+=1
                if key==LM and 3*4096<=i<11*4096:
                    off=2*(i-3*4096)
                    check(struct.unpack_from('<H',weights,off)[0]==a,'old row mismatch')
                    struct.pack_into('<H',weights,off,b)
                    counts['head_overlap']+=1
                previous=i
                changes+=1
            counts['sections']+=1
        check(changes==r['changed'],'unexpected updates')
    rows.update(sha256=digest(weights),data=b64encode(weights).decode(),
                notice='HUMAIN ALLaM research candidate. Full-step readout only. Not installed.')
    return rows,dict(counts,embedding_overlap=counts['embedding_overlap'])


def remeasure(arm, report):
    samples=(HERE/'fullstep_fresh.json').read_bytes()
    check(digest(samples)==FRESH,'new test set')
    data=json.loads(samples)
    predicted=read(RUN/(arm+'_predictions.json'))
    check(len(data)==len({row['id'] for row in data})==26,'bad inventory')
    exact=0
    tp=fp=fn=0
    for x,y in zip(data,predicted,strict=True):
        check(x['id']==y['id'] and x['split']=='fresh','bad alignment')
        raw=x['text'].encode()
        declared=gold_spans(x)
        check(declared==key(raw,y['gold']),'changed reference')
        spans=key(raw,y['pred'])
        exact+=spans==declared
        tp+=len(spans&declared)
        fp+=len(spans-declared)
        fn+=len(declared-spans)
    check(score((tp,fp,fn))==report[arm]['spans']['micro'] and
          exact==report[arm]['spans']['exact_sentences'],'changed prediction score')
    return dict(micro=score((tp,fp,fn)),exact=exact)


def margins(tree):
    return [v for row in tree['cells'] for v in row]+[
        v for gate in ('and','eq','not') for v in tree['gates'][gate]]


def inspect(lean,patch=None,stage=None):
    result=bounds(lean)
    stats=read(RUN/'tensor_counts.json')
    result['optimization']=totals(stats)
    paired=read(RUN/'evaluation.json')
    check(paired['step_sha256']==STEP and paired['fresh_sha256']==FRESH
          and paired['roundtrips']==322 and not paired['deployed'],'unexpected run')
    result['spans']={arm:remeasure(arm,paired) for arm in ('base','updated')}
    current=archive.ledger()['model']
    reference=margins(current)
    for arm in ('base','updated'):
        model=read(RUN/(arm+'_margins.json'))
        values=margins(model)
        check(len(reference)==len(values)==822,'margin length')
        r=paired[arm]['cells']
        check(sum(x==y for x,y in zip(reference,values))==r['exact'] and
              sum((x>0)==(y>0) for x,y in zip(reference,values))==r['signs'] and
              r['zero']==values.count(0) and model['weights_sha256']==r['head_sha256'],
              'different margins')
        if arm=='base':
            check(model['weights_sha256']==current['weights_sha256'],'old rows')
        result[arm]=r
    if paired['updated']['cells']['signs']==822 and paired['updated']['cells']['zero']==0:
        fiber116._validate_tree(model)
        result['proposed_instance']=verify(lean,model)
    preview=read(RUN/'preview.json')
    final=read(RUN/'candidate_margins.json')
    fiber116._validate_tree(final)
    check(preview['step']==STEP and preview['installed'] is False
          and preview['parent_ledger']==archive.LEDGER and preview['authority']=='NONE'
          and preview['prior']==model['weights_sha256'] and
          preview['readout']==final['weights_sha256'] and preview['correct']==[
              paired['updated']['cells']['signs'],822] and preview['heldout_probes']==0,
          'inconsistent preview')
    check(margins(final)!=reference and all(x*y>0 for x,y in
          zip(margins(final),reference,strict=True)),'unrepaired projection')
    result['calibrated_instance']=verify(lean,final)
    if patch:
        rows,audit=local_patch(patch,stats)
        check(rows['sha256']==model['weights_sha256'] and
              audit['sections']==paired['roundtrips'],'wrong shadow rows')
        result['patch']=audit
        if stage:
            check(not stage.exists() and not audit['embedding_overlap'] and
                  'proposed_instance' in result,'cannot build isolated preview')
            stage.mkdir(exist_ok=False)
            data=archive.ledger()
            data['model']=model
            data['notice']='Uninstalled candidate. Requires complete external release validation.'
            fiber116._digits(data['projection'])
            write(stage/'rows.json',rows)
            write(stage/'fiber116_v1.json',data)
            write(stage/'preview.json',dict(installed=False,authority='NONE',
                  parent_sha256=archive.LEDGER,model_update=STEP,rows=rows['sha256'],
                  ledger=digest((stage/'fiber116_v1.json').read_bytes())))
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--lean',default='lean')
    cli.add_argument('--patch',type=Path)
    cli.add_argument('--stage',type=Path,help='new private preview directory only')
    args=cli.parse_args()
    check(not args.stage or args.patch,'a preview needs the complete patch')
    print(json.dumps(inspect(args.lean,args.patch,args.stage),indent=2))
