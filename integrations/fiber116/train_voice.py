"""Offline PADT position experiment. No admission, semantic or causal output."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import numpy as np

from train_raw import AUX, PINS, raw, sentence
from transfer import normalize

NAMES = ('other', 'obj', 'active_nsubj', 'nsubj:pass')
HELP = ('verb', 'passive', 'NOUN', 'ADJ', 'ADP', 'PRON', 'Case=Gen', 'Case=Nom', 'Case=Acc')
COL = [(raw.ROLES + AUX).index(k) for k in HELP]
SEED, EPOCHS, WIDTH, H = 116, 12, 8, 40
WEIGHT = np.array([1, 5, 4, 24], 'f')


def target(ids, rows):
    labels = set()
    for i in ids:
        row = rows[i]
        if row[7] == 'obj':
            labels.add(1)
        elif row[7] == 'nsubj' and 'Voice=Act' in rows[int(row[6])][5].split('|'):
            labels.add(2)
        elif row[7] == 'nsubj:pass':
            labels.add(3)
    return -2 if len(labels) > 1 else next(iter(labels), 0)


def examples(path, split, excluded, counts, coverage):
    with path.open('rb') as f:
        digest = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
        if digest.hexdigest() != PINS[split]:
            raise ValueError('Wrong PADT version ' + split)
        f.seek(0)
        earlier, current, lines = set(excluded), set(), []
        for line in f:
            if line.strip():
                lines.append(line.decode())
                continue
            if not lines:
                continue
            block = ''.join(lines)
            lines.clear()
            text, surfaces, gold = sentence(block)
            key = normalize(text)
            coverage['original_sentences'] += 1
            coverage['within_split_repeat'] += key in current
            current.add(key)
            if key in earlier:
                coverage['excluded_overlap'] += 1
                continue
            coverage['sentences'] += 1
            tokens = raw._tokens(text)
            spans = {(a, b) for a, b, _ in tokens}
            rows = {int(r[0]): r for s in block.splitlines() if (r := s.split('\t'))[0].isdigit()}
            roles = {span: target(ids, rows) for span, ids in surfaces.items()}
            coverage['mwt'] += sum(len(ids) > 1 for ids in surfaces.values())
            coverage['unmatched_mwt'] += sum(len(surfaces[s]) > 1 for s in surfaces.keys() - spans)
            coverage['multiple_roles_excluded'] += sum(y == -2 for y in roles.values())
            coverage['raw'] += len(tokens)
            coverage['gold'] += len(surfaces)
            coverage['unmatched_raw'] += len(spans - surfaces.keys())
            coverage['unmatched_gold'] += len(surfaces.keys() - spans)
            for s in surfaces.keys() - spans:
                if roles[s] > 0:
                    coverage['unmatched_' + NAMES[roles[s]]] += 1
            x, y, auxiliary, baseline, unseen = [], [], [], [], []
            for j, (a, b, w) in enumerate(tokens):
                k = roles.get((a, b), -1)
                x.append(raw._features(w, j, len(tokens)))
                y.append(k)
                auxiliary.append([gold[a, b][col] for col in COL] if k >= 0 else [0] * len(COL))
                if split == 'train':
                    if k >= 0:
                        counts[w][k] += 1
                    else:
                        counts[w]  # also seen as context
                else:
                    unseen.append(w not in counts)
                    baseline.append(counts.get(w, [0] * 4))
            yield x, y, auxiliary, baseline, unseen
        if lines:
            raise ValueError('Missing final blank line')
        excluded.update(current)


def load(root, split, excluded, counts, reports):
    coverage = Counter(excluded_overlap=0, multiple_roles_excluded=0)
    exampleset = examples(root / (split + '.conllu'), split, excluded, counts, coverage)
    batches, pending, size = [], [], 0
    for example in exampleset:
        pending.append(example)
        size += len(example[0])
        if size >= 2048:
            batches.append(pack(pending))
            pending, size = [], 0
    if pending:
        batches.append(pack(pending))
    y = np.concatenate([b[1] for b in batches])
    coverage['scored'] = int((y >= 0).sum())
    reports[split] = dict(coverage, matched_support={k: int((y == i).sum()) for i, k in enumerate(NAMES)})
    return batches


def pack(rows):
    xs, ys, aux, base, unseen = zip(*rows)
    end = np.cumsum([len(x) for x in xs]) - 1
    i = np.arange(end[-1] + 1)
    index = np.stack((i - 1, i, i + 1), axis=1)
    index[np.r_[0, end[:-1] + 1], 0] = len(i)
    index[end, 2] = len(i)
    majority = np.concatenate(base).argmax(1) if base[0] else None
    return (np.concatenate(xs, dtype=np.int32), np.concatenate(ys), np.concatenate(aux, dtype='f'),
            index, majority, np.concatenate(unseen))


def init(rng):
    def layer(m, n, scale):
        return rng.normal(0, scale, (m, n)).astype('f')
    emb = layer(raw.VOCAB, WIDTH, .16)
    emb[0] = 0
    weights = [emb]
    for m, n in [(raw.FEATURES * WIDTH, H), (3*H, H), (3*H, H), (H, 4), (H, len(HELP))]:
        weights.extend((layer(m, n, (2 / m)**.5), np.zeros(n, 'f')))
    return weights


def forward(p, batch, rng=None, local=False):
    ids, y, aux, ix, *_ = batch
    n = len(y)
    x = p[0][ids].reshape(n, -1)
    activations = []
    for j in (1, 3, 5):
        if j != 1:
            x = np.vstack((h, np.zeros((1, H), 'f')))[ix].reshape(n, -1)
            if local:
                x[:, :H] = x[:, -H:] = 0
        h = np.maximum(0, x @ p[j] + p[j+1])
        if rng is not None:
            h *= (rng.random(h.shape, dtype='f') > .18) / np.float32(.82)
        activations.append((x, h))
    z = h @ p[7] + p[8]
    if rng is None:
        return z
    valid = (y >= 0)[:, None]
    g = np.exp(z - z.max(1, keepdims=True))
    g /= g.sum(1, keepdims=True)
    g[np.arange(n), y] -= 1
    g *= valid * WEIGHT[y, None] / n
    gradients = [None] * len(p)
    gradients[7:9] = h.T @ g, g.sum(0)
    delta = g @ p[7].T
    first = activations[0][1]
    helper = 1 / (1 + np.exp(np.clip(-first @ p[9] - p[10], -50, 50))) - aux
    helper *= valid * (.16 / n) * (1 + aux * np.array([2, 20, 0, 0, 0, 0, 1, 1, 1], 'f'))
    gradients[9:11] = first.T @ helper, helper.sum(0)
    for j in (5, 3, 1):
        x, h = activations.pop()
        if j == 1:
            delta += helper @ p[9].T
        delta *= (h > 0) / np.float32(.82)
        gradients[j:j+2] = x.T @ delta, delta.sum(0)
        dx = delta @ p[j].T
        if j != 1:
            delta = dx[:, H:2*H].copy()
            left, right = ix[:, 0] != n, ix[:, 2] != n
            delta[left] += dx[right, 2*H:]
            delta[right] += dx[left, :H]
    flat = ids.ravel()
    gradients[0] = np.stack([np.bincount(flat, d, minlength=raw.VOCAB)
                             for d in dx.reshape(-1, WIDTH).T], axis=1).astype('f')
    gradients[0][0] = 0
    return gradients


def evaluate(y, guess, coverage):
    scored = y >= 0
    matrix = np.bincount(4*y[scored] + guess[scored], minlength=16).reshape(4, 4)
    scores = {}
    for i, name in enumerate(NAMES):
        tp = int(matrix[i, i])
        fp = int(matrix[:, i].sum()) - tp
        fn = int(matrix[i].sum()) - tp
        if i:
            fp += int(((y == -1) & (guess == i)).sum())
            fn += coverage.get('unmatched_' + name, 0)
        scores[name] = dict(tp=tp, fp=fp, fn=fn, precision=round(tp/max(1, tp+fp), 6),
                            recall=round(tp/max(1, tp+fn), 6), f1=round(2*tp/max(1, 2*tp+fp+fn), 6))
    macro = sum(scores[k]['f1'] for k in NAMES[1:]) / 3
    return dict(roles=scores, positive_macro_f1=round(macro, 6), matched_confusion=matrix.tolist(),
                predictions_sha256=sha256(guess.astype('u1').tobytes()).hexdigest())


def fit(train, dev, coverage):
    rng = np.random.default_rng(SEED)
    p = init(rng)
    start = [a.copy() for a in p]
    m, v = ([np.zeros_like(a) for a in p] for _ in range(2))
    t, best, history = 0, -1, []
    y = np.concatenate([b[1] for b in dev])
    for epoch in range(1, EPOCHS + 1):
        lr = .005 if epoch < 8 else .0025
        for i in rng.permutation(len(train)):
            t += 1
            for a, b, c, g in zip(p, m, v, forward(p, train[i], rng), strict=True):
                b *= .9
                b += .1*g
                c *= .999
                c += .001*g*g
                a -= lr * (b/(1-.9**t)) / (np.sqrt(c/(1-.999**t)) + 1e-8)
        logits = np.concatenate([forward(p, batch) for batch in dev])
        candidates = []
        for margin in (0., .5, 1., 1.5, 2.):
            logits[:, 0] += margin
            metrics = evaluate(y, logits.argmax(1), coverage)
            logits[:, 0] -= margin
            candidates.append(dict(epoch=epoch, other_margin=margin, dev=metrics['positive_macro_f1']))
        row = max(candidates, key=lambda x: x['dev'])
        history.append(row)
        print(row, flush=True)
        if row['dev'] > best:
            best, selected, network = row['dev'], row, [a.copy() for a in p]
    changes = [int((a != b).sum()) for a, b in zip(start, network, strict=True)]
    if not all(changes) or not all(np.isfinite(a).all() for a in network):
        raise ValueError('Incomplete fit')
    return network, dict(changed_per_array=changes, history=history, selected=selected,
                         parameters=sum(a.size for a in p), steps=t)


def predictions(p, data, margin, local=False):
    logits = np.concatenate([forward(p, b, local=local) for b in data])
    logits[:, 0] += margin
    return logits.argmax(1)


def compare(network, batches, margin, coverage, train):
    # Diagnostic controls only. Swap left/right in the neighbor map at both
    # context layers without changing word identities or their evaluation order.
    reversed_context = [(x, y, aux, ix[:, ::-1], base, unseen)
                        for x, y, aux, ix, base, unseen in batches]
    # The installed raw feature at offset 11 is position plus final-token flag.
    levels = np.zeros((128, 4), dtype=np.int64)
    for inputs, targets, *_ in train:
        valid = targets >= 0
        np.add.at(levels, (inputs[valid, 11], targets[valid]), 1)
    pos = np.concatenate([levels[b[0][:, 11]].argmax(1) for b in batches])
    majority = levels.sum(0).argmax()
    y = np.concatenate([b[1] for b in batches])
    unseen = np.concatenate([b[-1] for b in batches]) & (y >= 0)
    full = predictions(network, batches, margin)
    return dict(context=evaluate(y, full, coverage),
                reversed_neighbors=evaluate(y, predictions(network, reversed_context, margin), coverage),
                position_only=evaluate(y, pos, coverage),
                global_majority=evaluate(y, np.full_like(y, majority), coverage),
                masked_neighbors=evaluate(y, predictions(network, batches, margin, True), coverage),
                form_majority=evaluate(y, np.concatenate([b[4] for b in batches]), coverage),
                unseen_matched=evaluate(y[unseen], full[unseen], {}))


def check_examples():
    """Check a mixed surface, a nominal head, and the boundary between two texts."""
    rows = {1: ['']*5 + ['Voice=Act'], 2: ['']*5 + ['_']}
    for i, (head, rel) in enumerate(((1, 'obj'), (1, 'nsubj'), (2, 'nsubj'),
                                     (2, 'nsubj:pass'), (1, 'iobj')), 3):
        rows[i] = ['']*6 + [str(head), rel]
    if [target((i,), rows) for i in range(3, 8)] != [1, 2, 0, 3, 0] or target((3, 4), rows) != -2:
        raise ValueError('Role assignment')
    if target((3, 7), rows) != 1:
        raise ValueError('Multiword surface')
    cases = []
    for text in ('قرأ زيد الكتاب.', 'سافر خالد.'):
        tokens = raw._tokens(text)
        x = [raw._features(w, i, len(tokens)) for i, (_, _, w) in enumerate(tokens)]
        cases.append((x, [0]*len(x), [[0]*len(HELP)]*len(x), [], []))
    p = init(np.random.default_rng(1))
    separate = np.vstack([forward(p, pack([example])) for example in cases])
    np.testing.assert_allclose(forward(p, pack(cases)), separate, atol=1e-6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    if os.getenv('OPENBLAS_NUM_THREADS') != '1':
        raise ValueError('Use OPENBLAS_NUM_THREADS=1')
    check_examples()
    args.out.mkdir(parents=True, exist_ok=False)
    counts = defaultdict(lambda: [0] * 4)
    excluded, coverage = set(), {}
    train = load(args.corpus, 'train', excluded, counts, coverage)
    dev = load(args.corpus, 'dev', excluded, counts, coverage)
    network, fitting = fit(train, dev, coverage['dev'])
    margin = fitting['selected']['other_margin']
    checkpoint = args.out / 'voice.npz'
    np.savez(checkpoint, *network, margin=margin)
    with np.load(checkpoint, allow_pickle=False) as data:
        saved = [data['arr_' + str(i)] for i in range(len(network))]
        if data['margin'].item() != margin or any(not np.array_equal(a, b)
                for a, b in zip(network, saved, strict=True)):
            raise ValueError('Weight round trip failed')
    calibrated = compare(saved, dev, margin, coverage['dev'], train)
    if calibrated['context']['positive_macro_f1'] != fitting['selected']['dev']:
        raise ValueError('Dev score did not replay')
    test = load(args.corpus, 'test', excluded, counts, coverage)
    results = dict(schema='nabt.fiber116.voice-probe.v1', authority='NONE', license='CC-BY-NC-SA-3.0',
                   padt_sha256=PINS, labels=NAMES, seed=SEED, numpy=np.__version__, python=sys.version.split()[0],
                   checkpoint_sha256=sha256(checkpoint.read_bytes()).hexdigest(), coverage=coverage,
                   training=fitting, dev=calibrated, test=compare(saved, test, margin, coverage['test'], train))
    (args.out / 'voice_metrics.json').write_text(json.dumps(results, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    main()
