"""Internal ALLaM worker and paired CPU evaluation. All input IDs come from the source.
The only supported application boundary is NTP via the gateway.
"""
from pathlib import Path
import sys
import numpy as np
import experiment_parent as archive
import torch
import torch.nn.functional as F
import sentencepiece as sp
from safetensors.torch import save_file
import all_layers as al
import train_needs as tn
import refit
from train_masdar_norms import PINS, require
from tools.grammar_catalog import fiber116, fiber116_open as tape

HERE = Path(__file__).resolve().parent
FRESH = '121636a15089908c825d5561cf09c60ae8b10213913494deae95a03908607cf5'
STRUCT = '06ca6657acb1086cc96979c1bafc2353838e700f055e77dd2215051c4917bda2'


def source_model(path):
    model = al.Reader(path)
    require(model.pins == PINS and len(model.table) == 291, 'wrong ALLaM profile')
    require(al.digest(fiber116.DATA) == fiber116.PIN, 'changed source ledger')
    tok = sp.SentencePieceProcessor(model_file=str(path/'tokenizer.model'))
    return model, tok


def inputs(texts, tok):
    restored = [tape.decode(tape.encode(t)) for t in texts]
    require(restored == texts, 'lost A116 surface')
    aligned, groups = tn.batches(restored, tok)
    for group in groups:
        group['kind'] = 'text'
    return aligned, groups


@torch.no_grad()
def forward(model, arms, groups, log=False, *, verify_embedding_inverse=True):
    """One shard stream per paired experiment. No data or scores cross arms."""
    emb = model.read(al.EMB)
    book = al.read(fiber116.DATA)
    for key, patch in arms.items():
        if patch is None:
            w = emb
        elif verify_embedding_inverse:
            w = patch.checked(al.EMB, emb)
        else:
            # Serving validates all original and new values and patch digests.
            # Full inverse materialization is covered by the paired verifier.
            w = patch.transform(al.EMB, emb)
        checked = al.coordinates(w,book)
        require(checked['tested']==4692,'wrong projection size')
        if patch:
            # Project the proposed step back onto the installed lexical coordinates.
            # Only these immutable anchors are copied, not entire vocabulary rows.
            require(checked['different']==1, 'unexpected raw embedding drift')
            specs = book['projection']
            row = torch.tensor(list(map(int,specs['coordinates'])))[:,None]
            col = torch.tensor(specs['indices'])[None,:]
            w[row,col] = emb[row,col]
        require(al.coordinates(w,book)['different']==0, 'reference coordinate changed')
        for g in groups:
            if key in g['arms']:
                g[key] = w[g['ids']]
        del w
    del emb
    for i in range(32):
        orig = model.layer(i)
        require(len(orig)==9,'missing layer tensor')
        for key, patch in arms.items():
            weights = orig if patch is None else {
                k:patch.checked(f'model.layers.{i}.'+k, v) for k,v in orig.items()}
            for g in groups:
                if key not in g['arms']:
                    continue
                x = al.block(g[key], weights)
                al.check_finite(x)
                g[key] = x
                if i in (15,23) and g['kind']=='text':
                    g[key+str(i+1)] = x[g['coords']]
            del weights
        del orig
        if log:
            al.say('paired',i+1)
    for key, patch in arms.items():
        w = model.read(al.NORM)
        if patch:
            w = patch.checked(al.NORM,w)
        for g in groups:
            if key not in g['arms']:
                continue
            g[key] = al.norm(g[key], w)
            al.check_finite(g[key])
            if g['kind']=='text':
                g[key+'h'] = torch.cat([g.pop(key+'16'),g.pop(key+'24'),
                                        g[key][g['coords']]],dim=-1).float()


def flattened(aligned, groups, key):
    n = len(aligned)
    h = torch.cat(tn.scatter(n,groups,key+'h'))
    c = torch.cat(tn.scatter(n,groups,'cells'))
    return h, c


def read_scores(aligned, groups, key, params):
    h,c = flattened(aligned,groups,key)
    z = tn.logits(tn.design(h,c,params),params)
    al.check_finite(z)
    return list(z.split([len(r[1]) for r in aligned]))


def extract(texts, aligned, groups, key, params):
    scores = read_scores(aligned,groups,key,params)
    return [tn.words_to_spans(t, a[1], tn.decode(z,float(params['threshold'])))
            for t,a,z in zip(texts,aligned,scores,strict=True)]


@torch.no_grad()
def vocabulary(model, patch, head8, aligned, groups, key):
    """All vocabulary rows, all nonpadding positions, including the last.
    Return next-piece log loss and top continuation IDs, never a license.
    """
    states = [None]*len(aligned)
    for g in groups:
        for j,i in enumerate(i for i,k in g['originals'] if k==0):
            n = len(aligned[i][0])
            states[i] = g[key][j,:n]
    h = torch.cat(states)
    # Stream vocabulary blocks. Retain only the row normalizers and maxima.
    targets = torch.tensor([i for ids,_,_ in aligned for i in ids[1:]+[0]])
    best = torch.full((len(h),), -torch.inf)
    which = torch.zeros(len(h),dtype=torch.long)
    logden = best.clone()
    observed = torch.zeros_like(best)
    for i in range(0,64000,2000):
        w = al.source_head(model,i,i+2000,direct=None if patch else head8)
        if patch:
            w = patch.checked(al.GEN,w,i*4096)
        if i==0:
            w[3:11].copy_(head8)
        scores = F.linear(h,w).float()
        al.check_finite(scores)
        logden = torch.logaddexp(logden,torch.logsumexp(scores,1))
        values, ids = scores.max(1)
        which = torch.where(values>best,ids+i,which)
        best = torch.maximum(best,values)
        mask = (targets>=i)&(targets<i+2000)
        observed[mask] = scores[mask,targets[mask]-i]
        del w
    ans = []
    start = 0
    for ids,_,_ in aligned:
        end = start+len(ids)-1
        cost = (logden-observed)[start:end].double().sum()
        ans.append(dict(targets=len(ids)-1,nll_micro=round(float(cost)*1000000),
                        next_piece=int(which[end])))
        start = end+1
    return ans


def cells(model, groups, patch, out):
    book = archive.ledger()
    ref = refit.signed_margins(book['model'])
    info = {}
    fresh = None
    for key in ('base','new'):
        h = torch.empty(126,4096,dtype=torch.bfloat16)
        for g in groups:
            h[g['keys']] = g[key][g['coords']]
        array = h.contiguous().view(torch.uint16).numpy()
        first = al.source_head(model,0,2000)
        if key=='new':
            first = patch.checked(al.GEN,first)
        rows = first[3:11].contiguous().view(torch.uint16).numpy()
        prior = refit.compile_tree(array,rows)
        if key=='new':
            targets = [[int(b) for b in format(i,'07b')] for i in range(116)]
            targets += [[v]*7 for v in (0,0,0,1,1,0,0,1,1,0)]
            rows = refit.fit(refit.widen(array), np.empty((0,4096)),
                             refit.widen(rows),2*np.array(targets)-1)
            fresh = torch.from_numpy(rows.copy()).view(torch.bfloat16)
            save_file({'head8':fresh},out/'calibrated.safetensors')
        tree = refit.compile_tree(array,rows)
        fiber116._validate_tree(tree)
        info[key] = dict(raw=int((refit.signed_margins(prior)*np.sign(ref)>0).sum()),
                         correct=int((refit.signed_margins(tree)*np.sign(ref)>0).sum()),
                         minimum=int((refit.signed_margins(tree)*np.sign(ref)).min()),
                         total=len(ref),embedding_checks=4692,sha256=tree['weights_sha256'])
        al.write(out/(key+'_cells.json'),tree)
    return info,fresh


def new_probe(train,dev,baseline,out):
    records, aligned, groups = train
    tags = torch.tensor([k for r,a in zip(records,aligned,strict=True)
                         for k in tn.targets(r,a[1])[0]])
    h,c = flattened(aligned,groups,'new')
    trained = tn.readout(h,c,tags)
    records, aligned, groups = dev
    # Fixed three options: original probe, rethresholded original, refitted probe.
    # Maximize dev span F1; retain the less invasive option on ties.
    best, scores = None, []
    for name, params in [('fixed',baseline),('threshold',baseline),('fit',trained)]:
        z = read_scores(aligned,groups,'new',params)
        items = [(r['id'],r['text'],a[1],s,tn.targets(r,a[1])[1])
                 for r,a,s in zip(records,aligned,z,strict=True)]
        threshold = float(params['threshold']) if name=='fixed' else tn.select(items)
        cases = [dict(id=i,gold=gold,pred=tn.words_to_spans(t,w,tn.decode(s,threshold)))
                 for i,t,w,s,gold in items]
        metric = tn.score(cases,'pred',set())['micro']
        scores.append(dict(option=name,threshold=threshold,**metric))
        if best is None or metric['f1']>best[0]:
            params = {k:v for k,v in params.items() if not k.startswith('delta.')}
            params['threshold'] = torch.tensor(float(threshold))
            best = metric['f1'],name,params
    save_file(best[2],out/'probe.safetensors')
    return best[2],dict(selection=best[1],dev=scores)


def testdata():
    f,s = HERE/'serving_fresh.json', HERE/'serving_structural.json'
    require((al.digest(f),al.digest(s))==(FRESH,STRUCT),'changed blinded sets')
    return al.read(f),al.read(s)


def paired(model_path,bundle,out):
    model,tok = source_model(model_path)
    patch = al.Patch(bundle/'patch',model)
    require(patch.report['batch']==list(al.SERVING),'wrong batch')
    baseline = tn.reload_params(bundle/'readout',al.ADAPTER)
    al.training(HERE/'needs116.json',al.SERVING)
    rows = al.read(HERE/'needs116.json')
    training = [r for r in rows if r['split']=='train']
    dev = [r for r in rows if r['split']=='dev']
    fresh,struct = testdata()
    evaluation = fresh+struct
    require(len(set(r['text'] for r in rows+evaluation))==len(rows)+len(evaluation),
            'overlapping sources')
    out.mkdir(exist_ok=False)
    arms = dict(base=None,new=patch)
    calibration = al.tests(tok)
    for g in calibration:
        g['arms'] = tuple(arms)
    all_groups = list(calibration)
    def part(rs, keys):
        aligned,groups = inputs([r['text'] for r in rs],tok)
        for g in groups:
            g['arms'] = keys
        all_groups.extend(groups)
        return rs, aligned, groups
    train_part = part(training,('new',))
    dev_part = part(dev,('new',))
    _,aligned,groups = part(evaluation,tuple(arms))
    forward(model,arms,all_groups,True)
    params,choice = new_probe(train_part,dev_part,baseline,out)
    al.write(out/'choice.json',choice)
    info,head = cells(model,calibration,patch,out)
    al.write(out/'cell_scores.json',info)
    texts = [r['text'] for r in evaluation]
    for key,p in arms.items():
        predictions = extract(texts,aligned,groups,key,params if p else baseline)
        fixed = extract(texts,aligned,groups,key,baseline)
        lm = vocabulary(model,p,head if p else al.rows8(),aligned,groups,key)
        record = [dict(id=r['id'],source_sha256=al.sha256(t.encode()).hexdigest(),pred=a,
                       fixed=b,language=c) for r,t,a,b,c in
                  zip(evaluation,texts,predictions,fixed,lm,strict=True)]
        al.write(out/(key+'_predictions.json'),record)
    total = patch.done()
    al.write(out/'pins.json',dict(step=al.digest(bundle/'patch/fullstep.json'),
        probe=al.digest(out/'probe.safetensors'),head=al.digest(out/'calibrated.safetensors'),
        sections=total,base_probe=al.ADAPTER,fresh=FRESH,structural=STRUCT))
    al.say('paired complete',choice,info,total)


if __name__=='__main__':
    al.setup()
    if sys.argv[1]=='compare':
        paired(*map(Path,sys.argv[2:]))
