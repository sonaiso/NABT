"""Offline lexical probe only. See MASDAR_NEURAL_AR.md for scope and attribution."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import sys
import unicodedata as ud

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
import numpy as np

SEED = 116
EPOCHS = 30
PIN = '6a82de0e56251c699aefa4e2851e5f7abe5fa4841c0edcc6249c2a98180c6989'


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def surface_pattern(word, root):
    """Require unique radical alignment. Preserve contraction, e.g. فعّ."""
    word = ud.normalize('NFC', word.replace('ٌ', ''))
    indices = [i for i, c in enumerate(word) if not ud.combining(c)]
    matches = [p for p in combinations(indices, 3) if ''.join(word[i] for i in p) == root]
    if not matches and root[1] == root[2]:
        matches = [p for p in combinations(indices, 2)
                   if ''.join(word[i] for i in p) == root[:2]
                   and 'ّ' in word[p[1]+1:next((n for n in indices if n > p[1]), len(word))]]
    if len(matches) != 1:
        return None
    chars = list(word)
    for i, c in zip(matches[0], 'فعل'):
        chars[i] = c
    return ''.join(chars)


def corpus(repo):
    from tools.lexical_training import verb_sources as source
    if source.ROOT != repo or sha256((repo / source.LANE).read_bytes()).hexdigest() != PIN:
        raise ValueError('Wrong source or digest')
    counts = Counter()
    labels, graph = defaultdict(set), defaultdict(set)
    for (root, family), records in source.lexicon()[1].items():
        for record in records:
            if record['source'] != source.LANE:
                continue
            if family != 'I' or len(root) != 3:
                raise ValueError('Unexpected Lane root')
            counts['entries'] += 1
            for form in record['masadir']:
                counts['mentions'] += 1
                counts['mentions_without_dammatan'] += int('ٌ' not in form)
                spelling = source.spelling_key(form)
                pattern = surface_pattern(form.translate(source.SEATS), root)
                graph['R'+root].add('S'+spelling)
                graph['S'+spelling].add('R'+root)
                if pattern is None:
                    counts['unresolved_alignment'] += 1
                    continue
                labels[spelling].add(pattern)
    # A spelling shared by different roots places the entire component in one split.
    assigned, groups = {}, [[], [], []]
    for start in sorted(graph):
        if start in assigned:
            continue
        component, stack = set(), [start]
        while stack:
            node = stack.pop()
            if node not in component:
                component.add(node)
                stack.extend(graph[node] - component)
        k = int(digest([SEED, sorted(component)])[:8], 16) % 100
        split = 0 if k < 70 else 1 if k < 85 else 2
        for node in component:
            assigned[node] = split
            if node.startswith('S') and node[1:] in labels:
                groups[split].append(node[1:])
    if any(assigned[a] != assigned[b] for a in graph for b in graph[a]):
        raise ValueError('Split contamination')
    counts['root_nodes'] = sum(k.startswith('R') for k in graph)
    counts['root_nodes_per_split'] = [sum(k.startswith('R') and assigned[k] == j for k in graph)
                                      for j in range(3)]
    counts['surface_nodes'] = len(graph) - counts['root_nodes']
    counts['accepted_surfaces'] = len(labels)
    counts['multi_label_surfaces'] = sum(len(ys) > 1 for ys in labels.values())
    return labels, [sorted(g) for g in groups], dict(counts), digest(assigned)


def features(words):
    from nabt.alphabet import CARRIERS
    # Input has no vowel state. No root, lemma, valency, source ID or class is a feature.
    letters = CARRIERS + tuple('آةى')
    x = np.zeros((len(words), 8 * len(letters) + 8))
    for row, word in enumerate(words):
        if not 1 <= len(word) <= 8:
            raise ValueError('Out of scope')
        x[row, -len(word)] = 1
        for i, c in enumerate(word):
            x[row, i * len(letters) + letters.index(c)] = 1
    return x


def forward(x, params):
    a, b, c, d, e, f = params
    h = np.tanh(x @ a + b)
    u = np.tanh(h @ c + d)
    logits = u @ e + f
    value = np.exp(logits - logits.max(axis=1, keepdims=True))
    return h, u, value / value.sum(axis=1, keepdims=True)


def report(words, labels, classes, scores):
    choices = np.argsort(-scores, axis=1, kind='stable')[:, :3]
    picks = [[classes[i] for i in row] for row in choices]
    def hits(k):
        return sum(bool(labels[w].intersection(p[:k])) for w, p in zip(words, picks, strict=True))
    return dict(n=len(words), hits=hits(1), top1=round(hits(1)/len(words), 6),
                top3=round(hits(3)/len(words), 6), predictions_sha256=digest(picks))


def fit(train, dev, labels, classes):
    rng = np.random.default_rng(SEED)
    x, xd = features(train), features(dev)
    y = np.array([[float(c in labels[w])/len(labels[w]) for c in classes] for w in train])
    sizes = (x.shape[1], 48, 24, len(classes))
    p = []
    for i, j in zip(sizes, sizes[1:]):
        p.extend([rng.normal(0, (2/(i+j))**0.5, (i, j)), np.zeros(j)])
    initial = [t.copy() for t in p]
    m, v = [[np.zeros_like(t) for t in p] for _ in range(2)]
    history, best, steps = [], None, 0
    for epoch in range(1, EPOCHS + 1):
        order = rng.permutation(len(train))
        for offset in range(0, len(train), 64):
            idx = order[offset:offset+64]
            h, u, pred = forward(x[idx], p)
            g = (pred - y[idx]) / len(idx)
            j = (g @ p[4].T) * (1 - u*u)
            k = (j @ p[2].T) * (1 - h*h)
            grads = (x[idx].T @ k, k.sum(0), h.T @ j, j.sum(0), u.T @ g, g.sum(0))
            steps += 1
            for i, grad in enumerate(grads):
                m[i] = .9*m[i] + .1*grad
                v[i] = .999*v[i] + .001*grad**2
                p[i] -= .004*(m[i]/(1-.9**steps))/(np.sqrt(v[i]/(1-.999**steps))+1e-8)
        ok = report(dev, labels, classes, forward(xd, p)[2])['hits']
        history.append(ok)
        if best is None or ok > best[0]:
            best = ok, epoch, [t.copy() for t in p]
    changes = [int(np.count_nonzero(a != b)) for a, b in zip(initial, best[2])]
    if not all(changes):
        raise ValueError('Untrained parameter block')
    return best[2], dict(epoch=best[1], dev_hits=history, changed_by_tensor=changes,
                         sizes=sizes, parameters=sum(t.size for t in p))


def controls(train, labels, classes):
    baseline = {}
    def skeleton(w):
        return ''.join(c if c in 'اويآةىمت' else '_' for c in w)
    for kind, key in [('majority', lambda w: 0), ('length', len), ('skeleton', skeleton)]:
        rows = defaultdict(Counter)
        for w in train:
            for pattern in sorted(labels[w]):
                rows[key(w)][pattern] += 1/len(labels[w])
        winners = {k: min(classes, key=lambda c: (-row[c], c)) for k, row in rows.items()}
        baseline[kind] = (key, winners)
    return baseline


def run(repo, out):
    labels, groups, counts, split_hash = corpus(repo)
    train, dev, test = groups
    classes = sorted(set.union(*(labels[w] for w in train)))
    p, fitting = fit(train, dev, labels, classes)
    baseline = controls(train, labels, classes)
    out.mkdir(parents=True, exist_ok=True)
    model = out / 'masdar_probe.npz'
    np.savez(model, *p, classes=np.asarray(classes))
    with np.load(model, allow_pickle=False) as loaded:
        restored = [loaded['arr_'+str(i)] for i in range(len(p))]
        if loaded['classes'].tolist() != classes or any(
                not np.array_equal(a, b) for a, b in zip(p, restored, strict=True)):
            raise ValueError('Bad checkpoint')
    result = dict(scope='LANE_FORM_I_SURFACE_PATTERN_ONLY', authority='NONE', seed=SEED,
                  numpy=np.__version__, pin=PIN, data=counts, split_sha256=split_hash,
                  labels=classes, training=fitting,
                  checkpoint_sha256=sha256(model.read_bytes()).hexdigest())
    for name, words in zip(('train', 'dev', 'test'), groups):
        x = features(words)
        scores = forward(x, restored)[2]
        if not np.array_equal(scores, forward(x, p)[2]):
            raise ValueError('Replay mismatch')
        section = report(words, labels, classes, scores)
        section['no_learnable_label'] = sum(not labels[w].intersection(classes) for w in words)
        for mode, (key, winners) in baseline.items():
            fallback = baseline['majority'][1][0]
            picks = [winners.get(key(w), fallback) for w in words]
            hits = sum(pick in labels[w] for w, pick in zip(words, picks))
            # Only compare the top choice. Lower ranks in sparse buckets can have no votes.
            section[mode] = round(hits/len(words), 6)
        result[name] = section
    result['exact_reload'] = True
    payload = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + '\n'
    (out / 'masdar_probe.json').write_text(payload, encoding='utf-8')
    print(payload, end='')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    root = options.root.resolve()
    sys.path[:0] = [str(root), str(root / 'src')]
    run(root, options.out)
