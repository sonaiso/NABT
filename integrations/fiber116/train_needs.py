"""Internal ALLaM-Fiber116 cue extraction experiment. No semantic authority.

Use CPU and the pinned local checkpoint. Only exact source words and model
states are features. Labels, domain, split and family never enter the encoder.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import sentencepiece as sp
import torch
from torch.nn import functional as F
from safetensors.torch import load_file, save_file

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from train_masdar_norms import Reader, NORMS, block, check_finite, norm, require
from tools.grammar_catalog import fiber116_open as tape

LABELS = ('outside', 'organic', 'survival', 'kin', 'reverence', 'sensory',
          'abstract', 'clarification', 'negation')
SPLITS = ('train', 'dev', 'test')
MAX_BATCH = 320
SEED = 116


def align(text, tokenizer):
    encoded = tokenizer.encode(text, out_type='immutable_proto')
    pieces = encoded.pieces
    require(''.join(p.surface for p in pieces) == text, 'tokenizer reconstruction')
    require(all(text[p.begin:p.end] == p.surface for p in pieces), 'piece offset')
    offsets = {p.end: i for i, p in enumerate(pieces, 1) if p.end > p.begin}
    ids = [1] + [p.id for p in pieces]  # BOS, then unmodified original IDs
    require(len(ids) <= MAX_BATCH, 'sentence exceeds experiment budget')
    words, indices = [], []
    for w in re.finditer(r'\S+', text):
        require(w.end() in offsets, 'token endpoint inside a piece')
        a, b = len(text[:w.start()].encode()), len(text[:w.end()].encode())
        require(text.encode()[a:b].decode() == w.group(), 'word offset')
        words.append((a, b, w.group()))
        indices.append(offsets[w.end()])
    require(words, 'empty sentence')
    return ids, words, indices


def surface(word):
    """Bag of declared A116 alternatives. Other scalars have no assigned cell."""
    blocks = tape.encode(word)
    require(tape.decode(blocks) == word, 'source tape')
    values = [0.] * 116
    for kind, address in blocks:
        if kind == 'cell':
            values[address] += 1.
        elif kind == 'mask':
            for j in range(address, address + 4):
                values[j] += .25
    return values


def batches(texts, tokenizer):
    rows = [align(text, tokenizer) for text in texts]
    order = sorted(range(len(rows)), key=lambda i: len(rows[i][0]))
    result = []
    while order:
        n = MAX_BATCH // len(rows[order[-1]][0])
        group, order = order[-n:], order[:-n]
        size = len(rows[group[-1]][0])
        tokens, coords, words, originals = [], [], [], []
        for j, i in enumerate(group):
            ids, sentence, positions = rows[i]
            tokens.append(ids + [0] * (size - len(ids)))
            coords.extend((j, k) for k in positions)
            words.extend(sentence)
            originals.extend((i, k) for k in range(len(sentence)))
        result.append(dict(ids=torch.tensor(tokens), coords=tuple(torch.tensor(coords).T),
                           words=words, originals=originals,
                           cells=torch.tensor([surface(w) for _, _, w in words])))
    return rows, result


@torch.no_grad()
def encode(model, groups):
    emb = model.read('model.embed_tokens.weight')
    for group in groups:
        group['x'] = emb[group['ids']]
    del emb
    for i in range(31):
        w = model.layer(i)
        for group in groups:
            x = group['x'] = block(group['x'], w)
            check_finite(x)
            if i in (15, 23):
                group[i] = x[group['coords']]
        del w
        print('frozen layer', i, file=sys.stderr, flush=True)


def prepare(model, path, tokenizer):
    raw = path.read_bytes()
    data = json.loads(raw)
    require(len({r['id'] for r in data}) == len(data), 'repeated case')
    require(len({r['text'] for r in data}) == len(data), 'repeated text')
    require({r['split'] for r in data} == set(SPLITS), 'missing split')
    require(len({r['family'] for r in data}) == len({(r['family'], r['split'])
                                                   for r in data}), 'cross-split family')
    data.sort(key=lambda r: SPLITS.index(r['split']))
    rows, groups = [], []
    for split in SPLITS:
        local, partition = batches([r['text'] for r in data if r['split'] == split], tokenizer)
        for g in partition:
            g['originals'] = [(i + len(rows), j) for i, j in g['originals']]
            g['split'] = split
        rows.extend(local)
        groups.extend(partition)
    sizes = [g['ids'].numel() for g in groups]
    print('batch sizes', sizes, file=sys.stderr, flush=True)
    encode(model, groups)
    return sha256(raw).hexdigest(), data, rows, groups


def words_to_spans(text, words, predicted):
    """Join consecutive words with the same non-outside label."""
    result = []
    for j, ((a, b, _), label) in enumerate(zip(words, predicted, strict=True)):
        if not label:
            continue
        if j and label == predicted[j-1]:
            a = result.pop()['start']
        result.append(dict(label=LABELS[label], start=a, end=b,
                           surface=text.encode()[a:b].decode()))
    return result


def targets(record, words):
    text = record['text']
    tags = [0] * len(words)
    boundaries = {offset: i for i, (offset, _, _) in enumerate(words)}
    endings = {offset: i for i, (_, offset, _) in enumerate(words)}
    for name, cue in record['cues']:
        require(name in LABELS[1:] and cue, 'unknown label or missing cue')
        hits = list(re.finditer(r'(?<!\S)' + re.escape(cue) + r'(?!\S)', text))
        require(len(hits) == 1, 'non-unique or non-whole-word cue')
        a, b = hits[0].span()
        left = boundaries[len(text[:a].encode())]
        right = endings[len(text[:b].encode())] + 1
        require(not any(tags[left:right]), 'overlap')
        tags[left:right] = [LABELS.index(name)] * (right - left)
    spans = words_to_spans(text, words, tags)
    require([[s['label'], s['surface']] for s in spans] == record['cues'],
            'source order or unrepresentable adjacent labels')
    return tags, spans


def counts(gold, proposed):
    tp, fp, fn = len(gold & proposed), len(proposed - gold), len(gold - proposed)
    return dict(tp=tp, fp=fp, fn=fn, precision=round(tp / max(tp+fp, 1), 6),
                recall=round(tp / max(tp+fn, 1), 6),
                f1=round(2*tp / max(2*tp+fp+fn, 1), 6))


def score(examples, method, known):
    def collect(field):
        return {(r['id'], s['label'], s['start'], s['end'], s['surface'])
                for r in examples for s in r[field]}

    gold, predicted = collect('gold'), collect(method)
    detail = {name: counts({s for s in gold if s[1] == name},
                           {s for s in predicted if s[1] == name}) for name in LABELS[1:]}
    unseen = {s for s in gold if s[4] not in known}
    exact = sum(r['gold'] == r[method] for r in examples)
    return dict(micro=counts(gold, predicted), per_label=detail,
                macro_f1=round(sum(row['f1'] for row in detail.values()) / len(detail), 6),
                exact_sentences=exact, sentences=len(examples),
                unseen_gold=len(unseen), unseen_correct=len(unseen & predicted))


def lookup(text, words, inventory):
    """Training-only positive cue dictionary. Prefer longest exact surface."""
    spans, j = [], 0
    while j < len(words):
        a = words[j][0]
        for n in range(min(inventory['max_words'], len(words)-j), 0, -1):
            b = words[j+n-1][1]
            phrase = text.encode()[a:b].decode()
            if phrase in inventory['forms']:
                name = inventory['forms'][phrase].most_common(1)[0][0]
                spans.append(dict(label=name, start=a, end=b, surface=phrase))
                j += n
                break
        else:
            j += 1
    return spans


def features(g, weights, scale):
    x = block(g['x'], weights)[g['coords']]
    hidden = norm(x, scale)
    check_finite(hidden)
    return torch.cat((g[15], g[23], hidden), dim=1).float()


def design(hidden, cells, params):
    h = ((hidden - params['center']) / params['sd']).clamp(-4, 4) / 64
    return torch.cat((h, .35 * F.normalize(cells)), dim=1)


def logits(x, params):
    return F.linear(x, params['weight'], params['bias'])


def loss(z, tags):
    return F.cross_entropy(z, tags, weight=z.new_tensor([1.] + [4.] * (len(LABELS)-1)),
                           reduction='sum')


def readout(hidden, cells, tags):
    # Train once, fix the same classifier and development threshold for both arms.
    params = dict(center=hidden.mean(0), sd=hidden.std(0, unbiased=False).clamp_min(1e-6))
    x = design(hidden, cells, params)
    w = torch.zeros(len(LABELS), x.shape[1], requires_grad=True)
    b = torch.zeros(len(LABELS), requires_grad=True)
    m, v = [torch.zeros_like(p) for p in (w, b)], [torch.zeros_like(p) for p in (w, b)]
    for t in range(1, 13):
        z = F.linear(x, w, b)
        grads = torch.autograd.grad(loss(z, tags) / len(tags), (w, b))
        with torch.no_grad():
            for j, (p, grad) in enumerate(zip((w, b), grads, strict=True)):
                m[j].mul_(.9).add_(grad, alpha=.1)
                v[j].mul_(.999).addcmul_(grad, grad, value=.001)
                p.addcdiv_(m[j] / (1-.9**t), (v[j] / (1-.999**t)).sqrt() + 1e-8,
                           value=-.02)
    params.update(weight=w.detach(), bias=b.detach())
    return params


def tune(train, weights, scale, params, labels):
    """Accumulate a single full-training gradient through block 31 in BF16."""
    targets = [weights[k].clone().requires_grad_() for k in NORMS]
    w = {**weights, **dict(zip(NORMS, targets, strict=True))}
    sums = [torch.zeros_like(p, dtype=torch.float32) for p in targets]
    for g in train:
        h = features(g, w, scale)
        require(torch.equal(h.detach(), g['frozen']), 'changed gradient replay')
        z = logits(design(h, g['cells'], params), params)
        gold = torch.tensor([labels[i][j] for i, j in g['originals']])
        for total, grad in zip(sums, torch.autograd.grad(loss(z, gold), targets), strict=True):
            check_finite(grad)
            total.add_(grad.float())
    stats = {}
    for n, grad in zip(NORMS, sums, strict=True):
        initial = weights[n].float()
        require(grad.abs().sum() > 0, 'zero gradient')
        # Bound relative changes to 2% before rounding to an actual BF16 scale.
        step = (grad / grad.square().mean().sqrt()).clamp(-2, 2) * .01
        updated = (initial - initial.abs() * step).bfloat16()
        check_finite(updated)
        delta = updated.float() - initial
        params['delta.' + n] = delta
        changed = int(torch.count_nonzero(delta))
        require(changed > 0, 'BF16 erased every update')
        stats[n] = dict(edited=changed, l2=float(delta.norm()), max_abs=float(delta.abs().max()),
                        gradient_l2=float(grad.norm()))
    return stats


def restore(weights, params):
    out = dict(weights)
    for n in NORMS:
        delta = params['delta.' + n]
        require(delta.shape == weights[n].shape, 'incompatible edit')
        out[n] = (weights[n].float() + delta).bfloat16()
        require(torch.equal(out[n].float() - weights[n].float(), delta), 'inexact restoration')
    return out


def decode(logit, threshold):
    scores, best = logit[:, 1:].max(1)
    return torch.where(scores - logit[:, 0] > threshold, best + 1, 0).tolist()


def select(dev):
    """One shared margin chosen only from frozen dev exact span F1."""
    best = None
    for k in range(-24, 25):
        threshold = k / 4
        rows = [dict(id=i, gold=gold, pred=words_to_spans(text, words, decode(z, threshold)))
                for i, text, words, z, gold in dev]
        micro = score(rows, 'pred', set())['micro']
        key = (micro['f1'], -abs(threshold), threshold)
        if best is None or key > best:
            best = key
    return best[-1]


def scatter(n, groups, key):
    buckets = [[] for _ in range(n)]
    for g in groups:
        for (i, j), row in zip(g['originals'], g[key], strict=True):
            require(len(buckets[i]) == j, 'word permutation')
            buckets[i].append(row)
    return [torch.stack(b) if b else None for b in buckets]


def dump(path, obj):
    blob = (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()
    path.write_bytes(blob)
    return sha256(blob).hexdigest()


def reload_params(folder, fingerprint):
    file = folder / 'needs.safetensors'
    require(sha256(file.read_bytes()).hexdigest() == fingerprint, 'changed adapter')
    params = load_file(file)
    for x in params.values():
        check_finite(x)
    return params


def run_head(g, w, scale, params):
    h = features(g, w, scale)
    out = logits(design(h, g['cells'], params), params)
    check_finite(out)
    return out


def evaluate(data, rows, groups, reference, labels, inventory, most, margin):
    controls = ('majority', 'lookup', 'frozen', 'tuned')
    streams = {k: scatter(len(data), groups, k) for k in ('frozen_z', 'tuned_z')}
    records = []
    for i, (sample, (_, words, _)) in enumerate(zip(data, rows, strict=True)):
        text = sample['text']
        if sample['split'] == 'test':
            labels[i], reference[i] = targets(sample, words)
        item = dict(id=sample['id'], source_sha256=sha256(text.encode()).hexdigest(),
                    split=sample['split'], gold=reference[i],
                    majority=words_to_spans(text, words, [most] * len(words)),
                    lookup=lookup(text, words, inventory))
        for arm in ('frozen', 'tuned'):
            item[arm] = words_to_spans(text, words, decode(streams[arm+'_z'][i], margin))
        records.append(item)
    results = {}
    for split in SPLITS:
        selected = [r for r in records if r['split'] == split]
        table = {m: score(selected, m, set(inventory['forms'])) for m in controls}
        ids = [i for i, r in enumerate(records) if r['split'] == split]
        gold = torch.tensor([tag for i in ids for tag in labels[i]])
        for arm in ('frozen', 'tuned'):
            z = torch.cat([streams[arm+'_z'][i] for i in ids])
            # Without operating threshold, to detect changes below the decision boundary.
            table[arm]['token_cross_entropy'] = float(F.cross_entropy(z, gold))
            table[arm]['weighted_loss_per_token'] = float(loss(z, gold)) / len(gold)
        results[split] = dict(methods=table, documents=len(ids),
                              families=len({data[i]['family'] for i in ids}),
                              source_words=len(gold), pieces_with_bos=sum(len(rows[i][0]) for i in ids),
                              changed_sentences=sum(r['frozen'] != r['tuned'] for r in selected))
    return records, results


def fit(model, digest, data, rows, groups, output):
    output.mkdir(parents=True, exist_ok=False)
    train = [g for g in groups if g['split'] == 'train']
    dev = [g for g in groups if g['split'] == 'dev']
    gold, labels = {}, {}
    inventory = dict(forms=defaultdict(Counter), max_words=0)
    for i, (record, (_, words, _)) in enumerate(zip(data, rows, strict=True)):
        if record['split'] == 'test':
            continue
        labels[i], gold[i] = targets(record, words)
        if record['split'] == 'train':
            for name, cue in record['cues']:
                inventory['forms'][cue][name] += 1
                inventory['max_words'] = max(inventory['max_words'], len(cue.split()))
    w, scale = model.layer(31), model.read('model.norm.weight')
    for g in train + dev:
        g['frozen'] = features(g, w, scale)
    tags = torch.tensor([labels[i][j] for g in train for i, j in g['originals']])
    require(set(tags.tolist()) == set(range(len(LABELS))), 'absent training class')
    most = int(tags.bincount().argmax())
    params = readout(torch.cat([g['frozen'] for g in train]),
                     torch.cat([g['cells'] for g in train]), tags)
    for g in train + dev:
        g['frozen_z'] = logits(design(g['frozen'], g['cells'], params), params)
    dev_z = scatter(len(data), dev, 'frozen_z')
    margin = select([(i, r['text'], rows[i][1], dev_z[i], gold[i])
                     for i, r in enumerate(data) if r['split'] == 'dev'])
    params['threshold'] = torch.tensor([margin])
    stats = tune(train, w, scale, params, labels)
    print('edits', stats, file=sys.stderr, flush=True)
    adapter = output / 'needs.safetensors'
    save_file(params, adapter)
    fingerprint = sha256(adapter.read_bytes()).hexdigest()
    saved = reload_params(output, fingerprint)
    require(set(saved) == set(params) and all(torch.equal(saved[n], t) for n, t in params.items()),
            'save/reload changed parameters')
    tuned = restore(w, saved)
    # No test target inspected or used for model selection.
    for g in groups:
        if g['split'] == 'test':
            g['frozen_z'] = run_head(g, w, scale, saved)
        g['tuned_z'] = run_head(g, tuned, scale, saved)
    records, results = evaluate(data, rows, groups, gold, labels, inventory, most,
                                saved['threshold'].item())
    prediction_sha = dump(output / 'predictions.json', records)
    report = dict(schema='nabt.fiber116.needs.fit.v1', model_files=model.pins,
                  corpus_sha256=digest, labels=LABELS, alphabet=tape.ALPHABET_ID,
                  task='typed contiguous source spans, half-open UTF-8 bytes',
                  features='SentencePiece word-final states after 16, 24 and 32 blocks '
                           '(last with final RMSNorm), open A116 bag of possibilities',
                  head=dict(inputs=params['weight'].shape[1], outputs=len(LABELS),
                            steps=12, optimizer='full batch Adam', lr=.02, cue_weight=4,
                            selection='frozen dev exact micro F1, shared outside margin',
                            margin=margin, majority=LABELS[most]),
                  update=dict(block_zero_based=31, steps=1, scales=stats,
                              edited_values=sum(v['edited'] for v in stats.values()),
                              checkpoint_parameters=7000559616, head_changed_between_arms=False),
                  seed=SEED, torch=str(torch.__version__), sentencepiece=sp.__version__,
                  threads=torch.get_num_threads(), batch_sizes=[g['ids'].numel() for g in groups],
                  pretraining_overlap='unknown', human_reviewed=False,
                  authority='NONE', deployed=False, reloaded_equal=True,
                  adapter_sha256=fingerprint, predictions_sha256=prediction_sha,
                  splits=results)
    dump(output / 'metrics.json', report)
    print({s: {k: v['micro'] for k, v in val['methods'].items()} for s, val in results.items()},
          flush=True)


def predict(model, tokenizer, folder, texts):
    """Unlabelled raw Unicode source to observational, byte-bound proposals."""
    report = json.loads((folder / 'metrics.json').read_bytes())
    require(report['schema'] == 'nabt.fiber116.needs.fit.v1' and
            report['model_files'] == model.pins and report['labels'] == list(LABELS),
            'incompatible checkpoint')
    params = reload_params(folder, report['adapter_sha256'])
    require(texts and all(t.strip() for t in texts), 'expected nonempty document(s)')
    rows, groups = batches(texts, tokenizer)
    encode(model, groups)
    frozen = model.layer(31)
    tuned = restore(frozen, params)
    scale = model.read('model.norm.weight')
    result = [dict(schema='nabt.fiber116.needs.observation.v1', id=i,
                   source_sha256=sha256(text.encode()).hexdigest(), authority='NONE')
              for i, text in enumerate(texts, 1)]
    for name, w in [('frozen', frozen), ('tuned', tuned)]:
        for g in groups:
            g[name] = run_head(g, w, scale, params)
        scores = scatter(len(rows), groups, name)
        for i, z in enumerate(scores):
            tags = decode(z, params['threshold'].item())
            result[i][name] = words_to_spans(texts[i], rows[i][1], tags)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('source', type=Path, help='corpus JSON, or raw UTF-8 text with --predict')
    parser.add_argument('output', type=Path, help='new directory')
    parser.add_argument('--predict', type=Path, metavar='FIT_DIR')
    parser.add_argument('--lines', action='store_true', help='one independent text per line')
    args = parser.parse_args()
    require(not args.lines or args.predict, '--lines requires --predict')
    require(not args.output.exists(), 'output exists')
    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    model = Reader(args.model)
    tok = sp.SentencePieceProcessor(model_file=str(args.model / 'tokenizer.model'))
    if args.predict is not None:
        raw = args.source.read_bytes().decode()
        observed = predict(model, tok, args.predict, raw.splitlines() if args.lines else [raw])
        args.output.mkdir(parents=True, exist_ok=False)
        dump(args.output / 'predictions.json', observed)
    else:
        fit(model, *prepare(model, args.source, tok), args.output)


if __name__ == '__main__':
    main()
