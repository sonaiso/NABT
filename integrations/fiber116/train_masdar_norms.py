"""Offline CPU experiment. No gateway, inference authority or deployment.

One supervised sparse update to the two RMSNorm scales in each ALLaM block.
The input is the bare past spelling. Labels only track Lane subset membership.
"""
import argparse
from collections import defaultdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys

from safetensors import safe_open
import sentencepiece as sp
import torch
from torch.nn import functional as F


PINS = {
    'config.json': '77494ef4de9d6450f94d566f5ccc63aedbcf6944b57ceedc6677f94cc315086d',
    'tokenizer.model': 'feff3deb3537c4a47b77585053ad2aa00484da7907b188e0111cbed1f4592e67',
    'model.safetensors.index.json': '5c0fc5b9516a30cb7be7b43a77342d5b4b9bf48591b9e9485c9795a78955f361',
    'model-00001-of-00003.safetensors': '8b665e3f2e218378d4932477709c17e52587b9c6223c84e4895a724012b4eae9',
    'model-00002-of-00003.safetensors': '960bfd93156cafd55879e933eac752054505c2e192ab46b1df9ae273e7e9709f',
    'model-00003-of-00003.safetensors': '70e110dbf804dd6835c7765702f1373c9f5f9dd605831d0822c98aec852b52fd',
}
# The original checkpoint has a different lm_head. These rows are unused here.
ORIGINAL = '425d60e4c3fd8037b7fc448c87609d946ce39629984ed2bac042fa7686078e0e'
LANE = '6a82de0e56251c699aefa4e2851e5f7abe5fa4841c0edcc6249c2a98180c6989'
NORMS = ('input_layernorm.weight', 'post_attention_layernorm.weight')
TARGETS = ['فَعْل', 'فُعُول']


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def corpus(path, tokenizer):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == LANE, 'wrong Lane subset')
    records = defaultdict(set)
    for line in data.decode().splitlines()[1:]:
        group, _, _, _, root, lemma, _, forms = line.split('\t')
        if group != 'sound' or len(root) != 3 or lemma != 'َ'.join(root) + 'َ':
            continue
        a, b, c = root
        choices = [a+'َ'+b+'ْ'+c+'ٌ', a+'ُ'+b+'ُو'+c+'ٌ']
        records[root].update(i for i, word in enumerate(choices) if word in forms.split())
    rows = []
    counts = []
    for i in range(2):
        ranked = sorted((r for r in records if records[r] == {i} and len(tokenizer.encode(r)) <= 3),
                        key=lambda x: sha256(('116:' + x).encode()).digest())
        counts.append(len(ranked))
        require(len(ranked) >= 16, 'missing examples')
        rows.extend((j >= 8, r, i) for j, r in enumerate(ranked[:16]))
    rows.sort(key=lambda row: row[0])
    require(len({r for _, r, _ in rows}) == 32, 'root leakage')
    ids = [[1] + tokenizer.encode(r) for _, r, _ in rows]
    lengths = torch.tensor([len(t) for t in ids])
    tokens = torch.tensor([t + [0] * (int(lengths.max()) - len(t)) for t in ids])
    labels = torch.tensor([y for _, _, y in rows], dtype=torch.float32)
    return tokens, lengths, labels, dict(eligible_per_label=counts, train_roots=16,
        held_out_roots=16, tokens=int(lengths.sum()), padded_tokens=tokens.numel(),
        split_sha256=sha256(json.dumps(rows).encode()).hexdigest())


class Reader:
    def __init__(self, path):
        self.path = path
        self.pins = dict(PINS)
        self.identity = {}
        for name, pin in PINS.items():
            file = path / name
            self.identity[name] = self.stat(file)
            with file.open('rb') as f:
                value = file_digest(f, 'sha256').hexdigest()
            if name == 'model-00003-of-00003.safetensors' and value == ORIGINAL:
                self.pins[name] = ORIGINAL
            else:
                require(value == pin, 'unrecognized ' + name)
        self.table = json.loads((path / 'model.safetensors.index.json').read_bytes())['weight_map']

    @staticmethod
    def stat(file):
        st = file.stat()
        return st.st_ino, st.st_size, st.st_mtime_ns

    def read(self, name):
        file = self.table[name]
        require(self.identity[file] == self.stat(self.path / file), 'changed input')
        with safe_open(self.path / file, framework='pt', device='cpu') as f:
            t = f.get_tensor(name)
        require(t.dtype == torch.bfloat16, name)
        return t

    def layer(self, i):
        prefix = f'model.layers.{i}.'
        return {name[len(prefix):]: self.read(name) for name in self.table if name.startswith(prefix)}


def norm(x, scale):
    v = x.float()
    return (v * torch.rsqrt(v.square().mean(-1, keepdim=True) + 1e-5)).to(x.dtype) * scale


def block(x, weights):
    batch, length, _ = x.shape
    y = norm(x, weights[NORMS[0]])
    theta = torch.outer(torch.arange(length).float(), 1e6 ** (-torch.arange(64).float()/64))
    cs, sn = theta.cos(), theta.sin()

    def attention_matrix(label):
        mat = F.linear(y, weights[f'self_attn.{label}_proj.weight'])
        a = mat.reshape(batch, length, 32, 128).transpose(1, 2).float()
        if label == 'v':
            return a
        left, right = a.chunk(2, dim=-1)
        return torch.cat([left * cs - right * sn, right * cs + left * sn], dim=-1)

    q, k, v = map(attention_matrix, 'qkv')
    att = F.scaled_dot_product_attention(q, k, v, is_causal=True)
    joined = att.transpose(1, 2).reshape_as(x).to(x.dtype)
    x = x + F.linear(joined, weights['self_attn.o_proj.weight'])
    sub = norm(x, weights[NORMS[1]])
    hidden = F.silu(F.linear(sub, weights['mlp.gate_proj.weight']))
    hidden = hidden * F.linear(sub, weights['mlp.up_proj.weight'])
    return x + F.linear(hidden, weights['mlp.down_proj.weight'])


def check_finite(x):
    require(torch.isfinite(x).all().item(), 'non-finite')


def update_layer(model, i, xs, out_grad):
    w = model.layer(i)
    scales = [w[name].clone().requires_grad_() for name in NORMS]
    w.update(zip(NORMS, scales))
    x = xs[i][:16].detach().requires_grad_()
    y = block(x, w)
    require(torch.equal(y.detach(), xs[i+1][:16]), 'backward replay changed activations')
    gx, *grads = torch.autograd.grad(y, [x] + scales, out_grad)
    check_finite(gx)
    edits = {}
    # One adjacent representable value in the direction of negative gradient.
    for key, grad in zip(NORMS, grads):
        check_finite(grad)
        idx = torch.argsort(grad.abs().float(), descending=True, stable=True)[:64]
        require(torch.all(grad[idx] != 0).item(), 'sparse gradient had too few entries')
        edits[key] = [(n, int(-grad[n].sign())) for n in sorted(idx.tolist())]
    return gx, edits


def apply(w, edits):
    require(set(edits) == set(NORMS), 'bad norm keys')
    for key, changes in edits.items():
        require(len(changes) == len({p[0] for p in changes}) == 64, 'bad sparse shape')
        require(all(type(i) is int and 0 <= i < 4096 and type(d) is int and d in (-1, 1)
                    for i, d in changes), 'invalid sparse entry')
        updated = w[key].clone()
        ids = [i for i, _ in changes]
        target = torch.tensor([float('inf') * d for _, d in changes], dtype=updated.dtype)
        updated[ids] = torch.nextafter(updated[ids], target)
        require((w[key] != updated).sum().item() == 64, 'update count')
        check_finite(updated)
        w[key] = updated


def sweep(model, inp, updates=None):
    xs = [model.read('model.embed_tokens.weight')[inp]]
    for i in range(32):
        w = model.layer(i)
        if updates is not None:
            apply(w, updates[i])
        xs.append(block(xs[-1], w))
        del w
        check_finite(xs[-1])
        print('forward', i, flush=True, file=sys.stderr)
    return xs


def score(z, labels):
    def part(a, b):
        return dict(n=len(a), hits=int(((a > 0).float() == b).sum()),
                    class1_predictions=int((a > 0).sum()),
                    bce=float(F.binary_cross_entropy_with_logits(a, b)))
    return dict(train=part(z[:16], labels[:16]), test=part(z[16:], labels[16:]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model', type=Path)
    p.add_argument('lane', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--replay', type=Path, help='reapply local JSON instead of differentiating')
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    model = Reader(args.model)
    tok = sp.SentencePieceProcessor(model_file=str(args.model / 'tokenizer.model'))
    inp, lengths, labels, info = corpus(args.lane, tok)
    print('data', info, flush=True, file=sys.stderr)
    lm = model.read('lm_head.weight')
    ids = [tok.encode(s) for s in TARGETS]
    require(all(v > 10 for seq in ids for v in seq), 'head overlap')
    first, second = [lm[seq].float().mean(0) for seq in ids]
    del lm
    direction = F.normalize(second - first, dim=0) / 4
    scale = model.read('model.norm.weight')

    def logits(x):
        output = norm(x[torch.arange(len(x)), lengths[:len(x)]-1], scale)
        return output.float() @ direction

    xs = sweep(model, inp)
    before = score(logits(xs[-1]), labels)
    if args.replay is None:
        train = xs[-1][:16].detach().requires_grad_()
        loss = F.binary_cross_entropy_with_logits(logits(train), labels[:16])
        grad, = torch.autograd.grad(loss, train)
        updates = [None] * 32
        for i in reversed(range(32)):
            grad, updates[i] = update_layer(model, i, xs, grad)
            print('backward', i, flush=True, file=sys.stderr)
    else:
        updates = json.loads(args.replay.read_text())
        require(type(updates) is list and len(updates) == 32, 'wrong layer count')
    del xs
    delta = json.dumps(updates, separators=(',', ':')).encode()
    (args.output / 'norm_edits.json').write_bytes(delta)
    after = score(logits(sweep(model, inp, updates)[-1]), labels)
    result = dict(schema='nabt.masdar.norms.v1', model_files=model.pins, lane_sha256=LANE,
                  data=info, labels=TARGETS, readout_token_ids=ids, baseline_majority_hits=8,
                  task='binary Lane recording of one of two masdar shapes given raw past spelling',
                  split='balanced disjoint roots in this run, unknown pretraining overlap',
                  trainable='64 selected coordinates per RMSNorm vector in each of 32 blocks',
                  step_count=1, updated_layers=32, edited_values=4096, base_count=7000559616,
                  authority='NONE', deployed=False, human_reviewed=False,
                  patch_sha256=sha256(delta).hexdigest(), torch=str(torch.__version__),
                  before=before, after=after)
    (args.output / 'metrics.json').write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n')
    print(before, after, flush=True)


if __name__ == '__main__':
    main()
