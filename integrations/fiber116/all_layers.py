"""Layer-streamed, one full-gradient step on a pinned ALLaM copy. No deployment."""
import experiment_parent as archive
import argparse
from hashlib import sha256
from pathlib import Path
import json
import time

import torch
import torch.nn.functional as F
from safetensors.torch import save_file, load_file
import sentencepiece as sp
import train_needs as tn
from train_masdar_norms import Reader, block, norm, require, check_finite

HERE = Path(tn.__file__).parent
TRAIN = (1,6,16,18,22,28,44,46,50,55,58,61,69,72,86,88)
SERVING = (2,3,5,9,13,14,17,20,25,27,30,32,35,36,38,47,49,51,52,57,59,63,67,71,73,74,76,78,80,81,84,85)
GEN = 'lm_head.weight'
NORM = 'model.norm.weight'
EMB = 'model.embed_tokens.weight'
PROD = archive.WEIGHTS  # Frozen parent of these two published experiments.
BASE = 'fe03541ed8e71a9a9149f11bf943bf7252429f9fb1c295e413c4c88b3864e7ee'
TOTAL = 7000559616
ADAPTER = '901c7b422720c124a8d126f6cb26ea62a36dea316978018b4809064cfbb44498'
SEED = 116

def setup():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)

def say(*args):
    print(time.strftime('%H:%M:%S'), *args, flush=True)

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def inventory(model):
    groups = {}
    for name in model.table:
        leaf = model.read(name)
        groups[name] = list(leaf.shape)
    require(len(groups)==291 and sum(torch.Size(s).numel() for s in groups.values())==TOTAL,
            'wrong tensor inventory')
    return groups

def training(path, selection=TRAIN):
    require(digest(path)=='5167310eb02580b47aaefaba6eee520c3fc0573eb8b42ed2b4897ae120e143f7',
            'unrecognized training corpus')
    rows = [v for v in read(path) if v['split']=='train' and int(v['id'][-3:]) in selection]
    require(len(rows)==len(selection),'wrong minibatch')
    return rows

def batch(rows, tok):
    aligned, groups = tn.batches([r['text'] for r in rows],tok)
    require(len(groups)==1,'minibatch padding exceeds training budget')
    g = groups[0]
    tags = [tn.targets(r, a[1])[0] for r,a in zip(rows,aligned,strict=True)]
    g['tags'] = torch.tensor([tags[i][j] for i,j in g['originals']])
    require(len(set(g['tags'].tolist()))==9,'missing label')
    valid = torch.zeros_like(g['ids'],dtype=torch.bool)
    for idx,(i,j) in enumerate((p for p in g['originals'] if p[1]==0)):
        valid[idx,:len(aligned[i][0])] = True
    g['valid'] = valid
    return g

@torch.no_grad()
def capture(model, g, folder):
    folder.mkdir(exist_ok=False)
    x = model.read(EMB)[g['ids']]
    for i in range(33):
        if i:
            x = block(x, model.layer(i-1))
        check_finite(x)
        save_file({'x':x.contiguous()}, folder/f'x{i}.safetensors')
        say('capture',i)

def prepare(model_path, work, selection=TRAIN):
    model = Reader(model_path)
    say('verified',len(inventory(model)),TOTAL)
    tok = sp.SentencePieceProcessor(model_file=str(model_path/'tokenizer.model'))
    rows = training(HERE/'needs116.json', selection)
    g = batch(rows,tok)
    say('batch',g['ids'].shape, int(g['valid'].sum()))
    capture(model, g, work)
    (work/'metadata.json').write_text(json.dumps({'pins':model.pins,'train':selection,
        'ids':g['ids'].tolist(),'torch':str(torch.__version__)}))

def rows8():
    return _checked_rows(archive.rows(), archive.WEIGHTS)


def installed_rows8():
    from tools.grammar_catalog import fiber116
    path = HERE / 'rows.json'
    require(not path.is_symlink() and path.stat().st_size < 100000, 'wrong installed path')
    return _checked_rows(read(path), fiber116._ledger()['model']['weights_sha256'])


def _checked_rows(meta, expected):
    import base64
    raw = base64.b64decode(meta['data'],validate=True)
    require(meta['format']=='BF16_LE' and meta['shape']==[8,4096] and meta['first_row']==3
            and meta['tensor']==GEN and sha256(raw).hexdigest()==expected==meta['sha256'],
            'wrong readout rows')
    return torch.frombuffer(bytearray(raw),dtype=torch.bfloat16).reshape(8,4096)

def source_head(model, start, stop, *, direct=None):
    # Patches replay against their frozen parent. Unpatched inference supplies
    # its independently verified head directly. Never edit a mapped shard.
    x = model.read(GEN)[start:stop]
    if start == 0:
        require(stop>=11 and sha256(x[3:11].view(torch.uint8).numpy()).hexdigest()==BASE,
                'unexpected pre-patch rows')
        x = x.clone()
        x[3:11].copy_(rows8() if direct is None else direct)
    return x

def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')

def endpoint(g, xs, scale, params):
    hidden = torch.cat([xs[16][g['coords']], xs[24][g['coords']],
                        norm(xs[32][g['coords']],scale)],dim=-1).float()
    logits = tn.logits(tn.design(hidden,g['cells'],params),params)
    return logits, tn.loss(logits,g['tags'])/len(g['tags'])

def language(g, final, scale):
    # True next-token targets, only valid positions, without label serialization.
    use = g['valid'][:,1:]
    return norm(final[:,:-1][use],scale),g['ids'][:,1:][use]

def tokens_loss(hidden, targets, get_head):
    # Float32 CE on all 64000 logits. Partition output rows solely for memory.
    with torch.no_grad():
        scores = torch.cat([F.linear(hidden, get_head(i, i+2000)).float()
                            for i in range(0,64000,2000)],-1)
    scores.requires_grad_(True)
    ce = F.cross_entropy(scores, targets)
    delta, = torch.autograd.grad(ce, scores)
    return float(ce.detach()), delta

class Step:
    """Blockwise normalized SGD on dense gradients. Store only changed BF16 values."""
    def __init__(self, folder, shapes, serving=False):
        self.serving = serving
        self.folder, self.shapes = folder,shapes
        self.stats = {}
        self.folder.mkdir(exist_ok=False)

    @torch.no_grad()
    def tensor(self, name, w, grad, *, rows=None, base=0):
        # A smaller view is used only on the two large vocabulary matrices.
        require(grad.shape == w.shape and w.dtype==torch.bfloat16, 'invalid gradient shape')
        stats = self.stats.setdefault(name, dict(parameters=torch.Size(self.shapes[name]).numel(),
              nonzero_grad=0, changed=0, blocks=[], square_norm=0.0, descent=0.0))
        wf, gf = w.flatten(),grad.flatten()
        stride = 2**21
        total = sum(float(torch.dot(v,v)) for start in range(0,gf.numel(),stride)
                    for v in [gf[start:start+stride].float()])
        require(0 <= total < float('inf'), 'nonfinite gradient')
        stats['square_norm'] += total
        # Fixed rules, no development or test results used to select step sizes.
        rms = (total/gf.numel())**.5
        target = (0.002 if w.ndim == 1 else (0.00001 if name==EMB else 0.00000015))
        if self.serving:
            target = 0.00095 if w.ndim == 1 else (0.000004 if name==EMB else 0.00000005)
        index, old, new = [],[],[]
        for offset in range(0,wf.numel(),stride):
            v,h = wf[offset:offset+stride], gf[offset:offset+stride].float()
            stats['nonzero_grad'] += int(torch.count_nonzero(h))
            step = (h/max(rms, 1.e-20)).clamp(-4,4)*target
            if w.ndim==1:
                step *= v.float().abs()
            candidate = (v.float()-step).bfloat16()
            loc = (candidate!=v).nonzero().flatten()
            if not len(loc):
                continue
            before, after = v[loc],candidate[loc]
            check_finite(after)
            delta = after.float()-before.float()
            require(bool((delta*h[loc] < 0).all()), 'not a descent change')
            stats['descent'] += float((-delta*h[loc]).sum())
            ids = loc+offset
            if rows is not None:
                ids = rows[ids//4096]*4096 + ids%4096
            index.append(ids.int()+base)
            old.append(before)
            new.append(after)
        if index:
            package = {'index':torch.cat(index), 'before':torch.cat(old),'after':torch.cat(new)}
            path = self.folder / (name+'.'+str(base)+'.safetensors')
            save_file(package, path)
            stats['changed'] += len(package['index'])
            stats['blocks'].append(dict(file=path.name,sha256=digest(path)))

    def close(self):
        require(set(self.shapes)==set(self.stats),'missed a parameter')
        for k,r in self.stats.items():
            require(0<r['changed']<=r['nonzero_grad']<=r['parameters'] and r['descent']>0,k)
        total = {k:sum(s[k] for s in self.stats.values())
                 for k in ['parameters','nonzero_grad','changed']}
        require(total['parameters']==TOTAL,'bad parameter count')
        say('totals',total)
        return total

def start_grad(model, g, xs, params, step):
    scale = model.read(NORM).detach().requires_grad_(True)
    _, cue = endpoint(g,xs,scale,params)
    hidden,targets = language(g,xs[32],scale)
    ce, derivative = tokens_loss(hidden,targets,lambda a,b:source_head(model,a,b))
    # Joint objective L = weighted cue cross-entropy + 0.1 * token cross-entropy.
    dx = torch.zeros_like(hidden,dtype=torch.float32)
    for start in range(0,64000,2000):
        w = source_head(model,start,start+2000)
        local = (derivative[:,start:start+2000]*.1).bfloat16()
        dx.add_((local@w).float())
        step.tensor(GEN, w, local.T@hidden.detach(), base=start*4096)
    grads = torch.autograd.grad((cue,hidden),[scale,xs[16],xs[24],xs[32]],
                                (None,dx.bfloat16()))
    step.tensor(NORM,scale.detach(),grads[0])
    return dict(cue=float(cue.detach()),language=ce),dict(zip((16,24,32),grads[1:]))

def backward(model, i, x, expected, chain, step):
    weights = model.layer(i)
    x.requires_grad_(True)
    for p in weights.values():
        p.requires_grad_(True)
    result = block(x,weights)
    require(torch.equal(result.detach(),expected),'activation mismatch')
    gx,*gw = torch.autograd.grad(result,[x,*weights.values()],chain)
    check_finite(gx)
    for (key, weight), grad in zip(weights.items(), gw, strict=True):
        step.tensor(f'model.layers.{i}.'+key,weight.detach(),grad)
    return gx

def backprop(model, g, folder, output, params, selection=TRAIN):
    def saved(i):
        return load_file(folder/f'x{i}.safetensors')['x']
    step = Step(output,inventory(model),selection==SERVING)
    current = {i:saved(i).requires_grad_(True) for i in (16,24,32)}
    before,branches = start_grad(model,g,current,params,step)
    say('start losses',before,step.stats[GEN]['changed'])
    chain = branches[32]
    for i in reversed(range(32)):
        chain = backward(model,i,saved(i),saved(i+1),chain,step)
        if i in (16,24):
            chain = chain + branches[i]
        say('gradient',i,'changed',sum(s['changed'] for s in step.stats.values()))
    # The full embedding gradient is the scatter-sum by token index.
    # Every absent token has exactly zero partial derivative for this batch.
    ids = g['ids'].flatten()
    rows = ids.unique(sorted=True)
    grad = torch.stack([chain.flatten(0,1)[ids==token].float().sum(0) for token in rows])
    step.tensor(EMB, model.read(EMB)[rows],grad,rows=rows)
    total = step.close()
    report = dict(schema='nabt.thought116.fullstep.v1',model=model.pins,
                  vocabulary_rows=PROD,readout=ADAPTER,batch=selection,
                  corpus=digest(HERE/'needs116.json'),torch=str(torch.__version__),
                  objective='weighted witness CE per word + 0.1 * causal next-token CE',
                  valid_token_targets=int(g['valid'][:,1:].sum()),cue_tokens=len(g['tags']),
                  embedding_rows_accessed=len(rows),before=before,steps=1,blocks=32,
                  tensors=len(step.stats),totals=total,authority='NONE',deployed=False,
                  stats=step.stats)
    write(output/'fullstep.json',report)

def fit(model_path, work, output, readout, selection=TRAIN):
    model = Reader(model_path)
    tok = sp.SentencePieceProcessor(model_file=str(model_path/'tokenizer.model'))
    rows = training(HERE/'needs116.json', selection)
    g = batch(rows,tok)
    require(read(work/'metadata.json') == {'pins':model.pins,'train':list(selection),
                'ids':g['ids'].tolist(),'torch':str(torch.__version__)},'different forward')
    params = tn.reload_params(readout,ADAPTER)
    backprop(model,g,work,output,params,selection)

class Patch:
    """Check every saved entry against the base. Do not trust a changed shard."""
    def __init__(self, path, model):
        self.path = path
        self.report = read(path/'fullstep.json')
        self.applied = set()
        self.stats = self.report['stats']
        require(model.pins==self.report['model'] and self.report['vocabulary_rows']==PROD
                and self.report['readout']==ADAPTER and set(self.stats)==set(model.table),
                'different base')

    @torch.no_grad()
    def transform(self, name, value, reverse=False, base=0):
        parts = self.stats[name]['blocks']
        filename = name+'.'+str(base)+'.safetensors'
        entries = [d for d in parts if d['file']==filename]
        require(len(entries)==1, 'missing section '+filename)
        path = self.path/filename
        require(digest(path)==entries[0]['sha256'],'bad patch section')
        data = load_file(path)
        require(set(data)=={'index','after','before'}, 'wrong patch format')
        ids = data['index'].long()-base
        require(ids.ndim==1 and len(ids)>0 and int(ids[0])>=0 and int(ids[-1])<value.numel()
                and bool((ids[1:]>ids[:-1]).all()), 'invalid address')
        old,new = (data['after'],data['before']) if reverse else (data['before'],data['after'])
        require(old.dtype==new.dtype==torch.bfloat16 and
                old.shape==new.shape==ids.shape and torch.equal(value.view(-1)[ids],old)
                and bool((old!=new).all()), 'wrong parent or shape')
        check_finite(new)
        result = value.clone()
        result.view(-1)[ids] = new
        require(torch.equal(result.view(-1)[ids],new),'write mismatch')
        self.applied.add(filename)
        return result

    def checked(self, name, value, base=0):
        result = self.transform(name,value,base=base)
        restored = self.transform(name,result,reverse=True,base=base)
        require(torch.equal(restored.view(torch.int16),value.view(torch.int16)),'restore failed')
        return result

    def done(self):
        files = {d['file'] for stats in self.stats.values() for d in stats['blocks']}
        require(self.applied==files,'partial replay')
        return len(files)


def tests(tok):
    from itertools import product
    from nabt.alphabet import CARRIERS,HARAKAT
    letters = [c+m for c,m in product(CARRIERS,HARAKAT)]
    gate_words = [gate+' '+' '.join(map(str,xs)) for gate,n in [('and',2),('eq',2),('not',1)]
                  for xs in product([0,1],repeat=n)]
    source = [[1]+tok.encode(s) for s in letters+gate_words]
    require(len(source)==len({tuple(row) for row in source})==126,'bad inventory')
    order = sorted(range(len(source)),key=lambda i:len(source[i]))
    result = []
    for start in range(0,len(order),48):
        ids = order[start:start+48]
        size = max(len(source[i]) for i in ids)
        group = torch.tensor([source[i]+[0]*(size-len(source[i])) for i in ids])
        last = torch.tensor([len(source[i])-1 for i in ids])
        result.append(dict(ids=group,coords=(torch.arange(len(ids)),last),keys=ids,kind='cell'))
    return result

def input_sets(g, tok, dataset):
    fresh = read(dataset)
    require(digest(dataset)=='da8de22eecf8a33a9a5f2b7c23b26e3575eafb900b59f5b8af21fbd0aca7042c',
            'changed evaluation')
    texts = [r['text'] for r in fresh]
    require(len(set(texts))==len(texts) and
            not set(texts)&{r['text'] for r in read(HERE/'needs116.json')},'reused evaluation')
    aligned,groups = tn.batches(texts,tok)
    for group in groups:
        group['kind'] = 'words'
    train = dict(g, kind='train')
    return fresh,aligned,[train]+groups+tests(tok)

def coordinates(embedding,book):
    ref = book['projection']
    x = torch.tensor([int(k) for k in ref['coordinates']])
    indices = torch.tensor(ref['indices'])
    outputs = embedding[x][:,indices].contiguous().view(torch.uint16).int()
    expected = torch.tensor(list(ref['coordinates'].values()))
    return dict(tested=expected.numel(),different=int((outputs!=expected).sum()))

def span_scores(fresh, aligned, groups, params, label):
    candidates = [g for g in groups if g['kind']=='words']
    for g in candidates:
        h = torch.cat([g[label+str(k)] for k in (16,24,32)],dim=-1).float()
        g['z'] = tn.logits(tn.design(h,g['cells'],params),params)
    scores = tn.scatter(len(fresh),candidates,'z')
    output = []
    for r, a, z in zip(fresh,aligned,scores,strict=True):
        _, spans = tn.targets(r,a[1])
        guess = tn.decode(z,float(params['threshold']))
        output.append(dict(id=r['id'],gold=spans,
                pred=tn.words_to_spans(r['text'],a[1],guess)))
    known = {cue for row in read(HERE/'needs116.json') if row['split']=='train'
             for _,cue in row['cues']}
    return tn.score(output,'pred',known),output

def cell_results(groups,label,head,book):
    from refit import compile_tree,signed_margins
    rows = torch.empty(126,4096,dtype=torch.bfloat16)
    for g in groups:
        if g['kind']=='cell':
            rows[g['keys']]=g[label+'32']
    result = compile_tree(rows.view(torch.uint16).numpy(),head.contiguous().view(torch.uint16).numpy())
    got,ref = signed_margins(result),signed_margins(book['model'])
    n = int(((got>0)==(ref>0)).sum())
    return dict(exact=int((got==ref).sum()),signs=n,zero=int((got==0).sum()),
                all=int(len(ref)),head_sha256=result['weights_sha256']),result

def evaluate(model_path, folder, readout, dataset, report_dir):
    book = archive.ledger()
    model = Reader(model_path)
    tok = sp.SentencePieceProcessor(model_file=str(model_path/'tokenizer.model'))
    patch = Patch(folder,model)
    params = tn.reload_params(readout,ADAPTER)
    g = batch(training(HERE/'needs116.json'),tok)
    fresh,aligned,groups = input_sets(g,tok,dataset)
    def stream():
        emb = model.read(EMB)
        coords = {}
        for label in ['base','updated']:
            if label=='updated':
                emb = patch.checked(EMB,emb)
            coords[label] = coordinates(emb,book)
            for row in groups:
                if label=='base' and row['kind']=='train':
                    continue
                row[label] = emb[row['ids']]
        del emb
        for i in range(32):
            w = model.layer(i)
            for label in ['base','updated']:
                if label=='updated':
                    for key in w:
                        w[key] = patch.checked(f'model.layers.{i}.'+key,w[key])
                for row in groups:
                    if label=='base' and row['kind']=='train':
                        continue
                    x = block(row[label],w)
                    check_finite(x)
                    row[label] = x
                    if i in (15,23,31):
                        if row['kind']=='train':
                            row[i+1]=x
                        elif row['kind']=='words' or i==31:
                            row[label+str(i+1)]=x[row['coords']]
            del w
            say('paired verification',i)
        return coords
    with torch.no_grad():
        coords = stream()
    norm_first = model.read(NORM)
    scales = {'base':norm_first,'updated':patch.checked(NORM,norm_first)}
    for label in scales:
        for row in groups[1:]:
            row[label+'32'] = norm(row[label+'32'],scales[label])
    _, cue = endpoint(g,groups[0],scales['updated'],params)
    hidden,targets = language(g,groups[0][32],scales['updated'])
    heads = {}
    def head(start,stop):
        orig = source_head(model,start,stop)
        value = patch.checked(GEN,orig,start*4096)
        if start==0:
            heads.update(base=orig[3:11].clone(),updated=value[3:11].clone())
        return value
    ce,_ = tokens_loss(hidden,targets,head)
    report = dict(fresh_sha256=digest(dataset),step_sha256=digest(folder/'fullstep.json'),
                  roundtrips=patch.done(),before=patch.report['before'],
                  after=dict(cue=float(cue),language=ce),authority='NONE',deployed=False)
    report_dir.mkdir(exist_ok=False)
    for label in ('base','updated'):
        spans,predictions = span_scores(fresh,aligned,groups,params,label)
        cells,tree = cell_results(groups,label,heads[label],book)
        write(report_dir/(label+'_predictions.json'),predictions)
        write(report_dir/(label+'_margins.json'),tree)
        report[label] = dict(spans=spans,cells=cells,embeddings=coords[label])
        say(label,coords[label],cells,spans['micro'])
    write(report_dir/'evaluation.json',report)
    say('after',report['after'])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('train','evaluate'))
    parser.add_argument('model', type=Path)
    parser.add_argument('readout', type=Path, help='directory with frozen needs.safetensors')
    parser.add_argument('patch',type=Path)
    parser.add_argument('work',type=Path, help='new directory for captures or evaluation')
    parser.add_argument('--fresh',type=Path,default=HERE/'fullstep_fresh.json')
    parser.add_argument('--serving',action='store_true',help='second, lower-step training recipe')
    args = parser.parse_args()
    if args.serving and args.mode!='train':
        parser.error('use the paired serving evaluation for this recipe')
    setup()
    if args.mode=='train':
        require(not args.patch.exists() and not args.work.exists(),'refusing overwrite')
        selection = SERVING if args.serving else TRAIN
        prepare(args.model,args.work,selection)
        fit(args.model,args.work,args.patch,args.readout,selection)
    else:
        evaluate(args.model,args.patch,args.readout,args.fresh,args.work)

if __name__=='__main__':
    main()
