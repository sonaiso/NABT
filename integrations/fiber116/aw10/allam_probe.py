"""Optional extraction only. The small pairwise matrices suffice for offline replay."""
from pathlib import Path
import json
import hashlib
import numpy as np
from tape import bare

D = Path(__file__).resolve().parent


def tasks():
    d = json.loads((D/'stimuli.json').read_bytes())['data']
    speech = json.loads((D/'speech.json').read_bytes())
    first = [next(r for r in d['train'] if r['factor'] == i) for i in range(1,101)]
    return {'factor':(first, d['fresh']),
            'style':tuple([r for r in speech if r['split']==s] for s in ['train','test'])}


def signature(seq):
    return hashlib.sha256(json.dumps(seq, ensure_ascii=False).encode()).hexdigest()


def unit(x):
    return x / np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1.e-8)


def pool(x, words, norm):
    x = unit(x * norm)
    return unit(np.stack([np.concatenate([x[a], x[b-2], x[a:b-1].mean(0), x[b-1]])
                           for a,b in zip(words, words[1:])]))


def run(root):
    from tools.grammar_catalog.sanad_allam import Checkpoint, fp, pins
    net = Checkpoint(Path(root).resolve())
    # SentencePiece 0.2.1 immutable proto uses Unicode offsets. The native
    # reader expects byte offsets. Check each surface before converting.
    from types import SimpleNamespace
    def byte_proto(t):
        proto = net.sp.encode_as_immutable_proto(t)
        items = []
        for e in proto.pieces:
            if e.surface != t[e.begin:e.end]:
                raise ValueError('unexpected SentencePiece offset units')
            items.append(SimpleNamespace(id=e.id,begin=len(t[:e.begin].encode()),
                                         end=len(t[:e.end].encode())))
        return SimpleNamespace(pieces=items)
    net.sp.encode_as_proto = byte_proto
    if net.step is not None:
        raise ValueError('Use original pinned BF16 shards without step6')
    archive = {}
    meta = {'revision':'a28dd1e67420cde72d3629c8633a974cf7d9c366','pins':pins,
            'layers':32,'checkpoint_updates':0, 'target':'model.layers.31.mlp.down_proj.weight'}
    # Independent attention segments. No cross-item attention or label passed to net.
    jobs = tasks()
    texts = [bare(r['text']) for parts in jobs.values() for rows in parts for r in rows]
    ids,bounds,_,_ = net.tokenize(texts)
    meta.update(sentences=len(texts),tokens=len(ids))
    print('forward',len(texts),len(ids),flush=True)
    c = net.forward(texts)
    assert len(net.loaded)==3
    # The last MLP is additive in its value columns before final RMS normalization.
    down = net.get(meta['target'])
    offset = 0
    for key,(train,test) in jobs.items():
        n,m = len(train), len(test)
        v = texts[offset:offset+n+m]
        words = c['words'][offset:offset+n+m+1]
        sl = slice(words[0],words[-1])
        words = words - words[0]
        x,z = c['x'][sl], fp(c['z'][sl])
        offset += n+m
        energy = (z[:words[n]]**2).mean(axis=0)
        top = np.argsort(-energy,kind='stable')[:64]
        ctrl = np.random.default_rng(116).choice(np.setdiff1d(np.arange(len(energy)),top),64,replace=False)
        hidden = pool(x,words,c['norm'])
        archive[key+'_digest'] = signature(v)
        archive[key+'_full'] = hidden @ hidden[:n].T
        meta[key] = {'top':top.tolist(),'control':ctrl.tolist(),'train':n,'test':m}
        for name,ix in [('top',top),('random',ctrl)]:
            delta = z[:,ix] @ fp(down[:,ix]).T
            changed = pool(x-delta,words,c['norm'])
            restored = pool((x-delta)+delta,words,c['norm'])
            archive[key+'_'+name] = changed[n:] @ hidden[:n].T
            archive[key+'_'+name+'_restored'] = restored[n:] @ hidden[:n].T
            meta[key][name+'_max_roundtrip'] = float(abs(restored-hidden).max())
            meta[key][name+'_mean_cosine_shift'] = float((1-(changed[n:]*hidden[n:]).sum(1)).mean())
    np.savez_compressed(D/'kernel.npz',**archive)
    (D/'kernel.json').write_text(json.dumps(meta,indent=2)+'\n', encoding='utf8')
    print('verified checkpoint and pooled states',flush=True)


if __name__ == '__main__':
    import sys
    run(sys.argv[1])
