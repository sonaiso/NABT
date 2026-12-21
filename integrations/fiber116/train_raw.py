"""Offline only. See RAW_AR.md for provenance, input contract and replay."""
import argparse
from base64 import b64encode
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import exp
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools' / 'grammar_catalog'))
import fiber116_raw as raw

PINS = {
    'train': '753c5a8f4fb43c7f990f790c53cfe07181a72bda1e0a81febff64384391805fb',
    'dev': '24098b7696c3934d42ea0344a11f92f50139083faa9d55437193c10fa1243cb0',
    'test': 'd038b211a99d7a7ec54f4b13d55f54fc466ccabe9f6a09264288daefae7d6402'}
AUX = ('NOUN', 'ADJ', 'ADP', 'PRON', 'SCONJ', 'ADV', 'X', 'DET', 'PART',
       'Case=Gen', 'Case=Nom', 'Case=Acc', 'Aspect=Imp', 'Aspect=Perf', 'Definite=Def')
N = len(raw.ROLES)
SEED = 116
EPOCHS = 18


def sentence(block):
    """Reconstruct each orthographic FORM span independently of the tokenizer."""
    rows, surface, pieces = {}, {}, []
    text = None
    end = offset = 0
    for line in block.splitlines():
        if line.startswith('# text = '):
            text = line[9:]
        if not line[0].isdigit():
            continue
        ident, form, _, pos, _, feats, head, rel, _, misc = line.split('\t')
        if '.' in ident:  # UD empty nodes have no surface evidence
            continue
        if '-' in ident:
            first, end = map(int, ident.split('-'))
        else:
            first = int(ident)
            rows[first] = (int(head), rel.split(':')[0], pos, set(feats.split('|')))
            if first <= end:
                continue
            end = first
        span = (offset, offset + len(form.encode()))
        surface[span] = range(first, end + 1)
        piece = form + ('' if 'SpaceAfter=No' in misc.split('|') else ' ')
        pieces.append(piece)
        offset += len(piece.encode())
    if ''.join(pieces).rstrip(' ') != text:
        raise ValueError('Gold surface reconstruction failed')
    heads = {head for head, rel, _, _ in rows.values() if rel in ('nsubj', 'csubj')}
    gold = {}
    for span, indices in surface.items():
        labels = set()
        for i in indices:
            _, rel, pos, feats = rows[i]
            labels.update(feats)
            labels.add(pos)
            if pos in ('VERB', 'AUX'):
                labels.add('verb')
                if 'Voice=Pass' in feats:
                    labels.add('passive')
            if rel in ('nsubj', 'csubj'):
                labels.add('subject')
            if i in heads:
                labels.add('predicate')
        gold[span] = tuple(int(x in labels) for x in raw.ROLES + AUX)
    return text, surface, gold


def load(directory, split):
    data = (directory / (split + '.conllu')).read_bytes()
    if sha256(data).hexdigest() != PINS[split]:
        raise ValueError('Unexpected PADT version for ' + split)
    coverage = Counter(sentences_skipped=0, unmatched_mwt=0)
    missed = Counter({role: 0 for role in raw.ROLES})
    result = []
    for block in data.decode().strip().split('\n\n'):
        text, surface, gold = sentence(block)
        tokens = raw._tokens(text)
        spans = {(a, b) for a, b, _ in tokens}
        coverage['sentences'] += 1
        coverage['source_tokens'] += len(tokens)
        coverage['gold_surfaces'] += len(gold)
        coverage['multiword_surfaces'] += sum(len(ix) > 1 for ix in surface.values())
        coverage['matched'] += len(spans.intersection(gold))
        coverage['unmatched_source'] += len(spans.difference(gold))
        coverage['unmatched_gold'] += len(gold.keys() - spans)
        for span in gold.keys() - spans:
            coverage['unmatched_mwt'] += len(surface[span]) > 1
            missed.update(dict(zip(raw.ROLES, gold[span][:N], strict=True)))
        result.append((text, tokens, [gold.get((a, b)) for a, b, _ in tokens]))
    return result, dict(coverage, missed_gold_positives=dict(missed))


def batches(torch, data):
    """Pack similar lengths. Padding is excluded at every layer."""
    ordered = sorted(data, key=lambda example: len(example[1]))
    for start in range(0, len(data), 48):
        sub = ordered[start:start + 48]
        longest = len(sub[-1][1])
        features, targets = [], []
        for _, tokens, gold in sub:
            tail = longest - len(tokens)
            features.append([raw._features(w, i, len(tokens))
                             for i, (_, _, w) in enumerate(tokens)] + [[0] * raw.FEATURES] * tail)
            labels = [y if y is not None else [-1] * (N + len(AUX)) for y in gold]
            targets.append(labels + [[-1] * (N + len(AUX))] * tail)
        yield torch.tensor(features), torch.tensor(targets, dtype=torch.float32)


def export(model):
    divisor = 1

    def pack(weights):
        nonlocal divisor
        scale = int(127 / weights.detach().abs().max().item())
        divisor *= scale
        vector = (weights.detach() * scale).round().to(dtype=model.byte_type)
        return b64encode(bytes(vector.reshape(-1).tolist())).decode('ascii')

    embedding = pack(model.embedding.weight)
    layers = []
    for layer in model.layers:
        weights = pack(layer.weight[:N] if layer is model.layers[-1] else layer.weight)
        bias = [round(b * divisor) for b in layer.bias.tolist()[:len(layer.weight)]]
        layers.append(dict(w=weights, b=bias[:N] if layer is model.layers[-1] else bias))
    return dict(schema=raw.SCHEMA, roles=raw.ROLES, embedding=embedding, layers=layers,
                divisor=divisor, sigmoid=[round(10000 / (1 + exp(-i / 32))) for i in range(-320, 321)],
                thresholds=[5000] * N, training=PINS['train'], license='CC-BY-NC-SA-3.0')


def fit(train, dev):
    import torch
    from torch import nn

    torch.set_num_threads(2)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    rng = Random(SEED)

    class Model(nn.Module):
        byte_type = torch.uint8

        def __init__(self):
            super().__init__()
            self.embedding = nn.Embedding(raw.VOCAB, raw.WIDTH, padding_idx=0)
            nn.init.normal_(self.embedding.weight, std=0.18)
            self.embedding.weight.data[0].zero_()
            dims = (*raw.LAYERS[:-1], (N + len(AUX), raw.HIDDEN))
            self.layers = nn.ModuleList(nn.Linear(m, n) for n, m in dims)
            self.drop = nn.Dropout(0.18)

        def forward(self, x):
            mask = (x[:, :, 10:11] != 0)
            h = self.drop(self.embedding(x).flatten(2))
            for depth, layer in enumerate(self.layers[:-1]):
                if depth:
                    padded = nn.functional.pad(h, (0, 0, 1, 1))
                    h = torch.cat((padded[:, :-2], h, padded[:, 2:]), -1)
                h = self.drop(layer(h).relu()) * mask
            return self.layers[-1](h)

    model = Model()
    opt = torch.optim.AdamW(model.parameters(), lr=0.006)
    loss = nn.BCEWithLogitsLoss(reduction='none',
                                pos_weight=torch.tensor([3, 6, 6, 24] + [2] * len(AUX)))
    weight = torch.tensor([1., 1., 1., 0.35] + [0.11] * len(AUX))
    train_batches, dev_batches = list(batches(torch, train)), list(batches(torch, dev))
    selected, best = None, -1.
    history = []
    grid = torch.arange(1, 20) * 500
    for epoch in range(1, EPOCHS + 1):
        if epoch in (10, 15):
            opt.param_groups[0]['lr'] *= 0.5
        rng.shuffle(train_batches)
        model.train()
        for x, y in train_batches:
            opt.zero_grad()
            mask = (y >= 0)
            cost = (loss(model(x), y.clamp_min(0)) * weight * mask).sum() / mask.sum()
            cost.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.)
            opt.step()
        model.eval()
        with torch.no_grad():
            ys, ps = [], []
            for x, y in dev_batches:
                valid = y[:, :, 0] >= 0
                ys.append(y[valid][:, :N].bool())
                ps.append(model(x)[valid][:, :N].sigmoid())
            truth = torch.cat(ys)[:, :, None]
            positive = torch.cat(ps)[:, :, None] * 10000 >= grid
            f1 = 2 * (truth & positive).sum(0) / (truth.sum(0) + positive.sum(0)).clamp_min(1)
            values, indices = f1.max(1)
            score = values.mean().item()
            history.append(dict(epoch=epoch, dev_macro_f1=round(score, 6),
                                dev_f1=[round(v, 6) for v in values.tolist()]))
            if score > best:
                best, selected = score, epoch
                network = export(model)
                network['thresholds'] = grid[indices].tolist()
            print(history[-1], flush=True)
    return network, dict(epoch=selected, history=history, seed=SEED, torch=str(torch.__version__),
                         python=sys.version.split()[0], threads=2)


def memorize(train):
    surfaces = defaultdict(lambda: [0] * (N + 1))
    for _, tokens, labels in train:
        for (_, _, word), label in zip(tokens, labels, strict=True):
            seen = surfaces[word]
            if label is not None:
                seen[-1] += 1
                for i in range(N):
                    seen[i] += label[i]
    return {word: {r for i, r in enumerate(raw.ROLES) if 2 * row[i] > row[-1]}
            for word, row in surfaces.items()}


def summary(counts):
    def summarize(row):
        tp, fp, fn = row
        return dict(tp=tp, fp=fp, fn=fn,
                    precision=round(tp / max(1, tp + fp), 6),
                    recall=round(tp / max(1, tp + fn), 6),
                    f1=round(2 * tp / max(1, 2 * tp + fp + fn), 6))
    return {role: summarize(row) for role, row in zip(raw.ROLES, counts, strict=True)}


def evaluate(data, coverage, vocabulary):
    # Run the shipped observer on original source; labels enter only afterwards.
    methods = ('network', 'surface_majority', 'constant_negative', 'constant_positive')
    groups = ('all_spans', 'matched', 'unseen_matched')
    counts = {group: {method: [[0, 0, 0] for _ in range(N)] for method in methods}
              for group in groups}
    for method in methods:
        for i, role in enumerate(raw.ROLES):
            counts['all_spans'][method][i][2] = coverage['missed_gold_positives'][role]
    digest = sha256()
    unseen = 0
    for text, tokens, gold in data:
        receipt = raw.analyze(text)
        digest.update((json.dumps(receipt, separators=(',', ':'), sort_keys=True) + '\n').encode())
        for token, label, proposed in zip(tokens, gold, receipt['tokens'], strict=True):
            a, b, word = token
            if (a, b) != (proposed['start'], proposed['end']) or text.encode()[a:b].decode() != word:
                raise ValueError('Misaligned byte offsets')
            seen = word in vocabulary
            unseen += label is not None and not seen
            by = [proposed['roles'], vocabulary.get(word, ()), (), raw.ROLES]
            for group in groups:
                if group != 'all_spans' and (label is None or (group == 'unseen_matched' and seen)):
                    continue
                for method, roles in zip(methods, by, strict=True):
                    rows = counts[group][method]
                    for i, r in enumerate(raw.ROLES):
                        if label is not None and label[i]:
                            rows[i][0 if r in roles else 2] += 1
                        elif r in roles:
                            rows[i][1] += 1
    return dict(unseen_matched_tokens=unseen, predictions_sha256=digest.hexdigest(),
                scores={group: {m: summary(c) for m, c in group_counts.items()}
                        for group, group_counts in counts.items()})


def metrics(directory, train, train_counts, dev, dev_counts):
    vocabulary = memorize(train)
    dev_scores = evaluate(dev, dev_counts, vocabulary)
    test, test_counts = load(directory, 'test')
    test_scores = evaluate(test, test_counts, vocabulary)
    return dict(schema='nabt.fiber116.raw.metrics.v1', corpus=PINS, model_sha256=raw.PIN,
                coverage=dict(train=train_counts, dev=dev_counts, test=test_counts),
                thresholds=dict(zip(raw.ROLES, json.loads(raw.DATA.read_bytes())['thresholds'], strict=True)),
                dev=dev_scores, test=test_scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus', type=Path)
    parser.add_argument('out', type=Path, help='fresh output directory')
    parser.add_argument('--replay', action='store_true', help='evaluate installed model without torch')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    train, train_counts = load(args.corpus, 'train')
    dev, dev_counts = load(args.corpus, 'dev')
    print(train_counts, dev_counts, flush=True)
    if not args.replay:
        network, selection = fit(train, dev)
        path = args.out / raw.DATA.name
        path.write_text(json.dumps(network, separators=(',', ':')) + '\n', encoding='utf8')
        (args.out / 'raw_selection.json').write_text(
            json.dumps(selection, indent=2) + '\n', encoding='utf8')
        raw.DATA = path
        raw.PIN = sha256(path.read_bytes()).hexdigest()
        print('Model SHA-256', raw.PIN, flush=True)
    result = metrics(args.corpus, train, train_counts, dev, dev_counts)
    (args.out / 'raw_metrics.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print('All-span test', result['test']['scores']['all_spans']['network'])


if __name__ == '__main__':
    main()
