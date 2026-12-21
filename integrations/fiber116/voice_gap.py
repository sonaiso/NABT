"""Offline PADT minus PUD, aligned only. Equal criteria, frozen decisions."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from train_voice import NAMES, PINS, evaluate, examples, pack, predictions, raw, sentence, target
from transfer import PUD_SHA, normalize, source_blocks
import voice_external

GROUPS = ('aligned', 'seen', 'unseen', 'single_window', 'single_window_seen')
METRICS = (*NAMES[1:], 'positive_macro_f1')
SEED, DRAWS = 116, 5000


def observations(data, excluded, counts, model, margin, reference):
    documents, matrices, current = [], [], set()
    labels, guesses = [], []
    # Role-conditioned subsets are for recall only. Never filter precision by gold role.
    pair_hits = np.zeros((4, 2), dtype=int)
    doc = None
    for block in data:
        for line in block.splitlines():
            if line.startswith('# newdoc id = '):
                doc = line.removeprefix('# newdoc id = ')
        if not doc:
            raise ValueError('Missing document id')
        text, surfaces, _ = sentence(block)
        key = normalize(text)
        current.add(key)
        if key in excluded:
            continue
        tokens = raw._tokens(text)
        x = [raw._features(w, i, len(tokens)) for i, (_, _, w) in enumerate(tokens)]
        batch = pack([(x, [0]*len(x), [[]]*len(x), [], [])])
        z = predictions(model, [batch], margin)
        rows = {int(r[0]): r for line in block.splitlines() if (r := line.split('\t'))[0].isdigit()}
        # Keep the original context for inference. Filter the evaluation positions only.
        ids = [surfaces.get((a, b), ()) for a, b, _ in tokens]
        single = [len(span) == 1 for span in ids]
        cm = np.zeros((len(GROUPS), 4, 4), dtype=int)
        for i, ((_, _, word), span, guess) in enumerate(zip(tokens, ids, z, strict=True)):
            gold = target(span, rows) if span else -1
            if gold < 0:
                continue
            labels.append(gold)
            guesses.append(guess)
            seen = word in counts
            if seen and counts[word][gold]:
                pair_hits[gold] += (int(gold == guess), 1)
            window = all(single[max(0, i-2):i+3])
            masks = [True, seen, not seen, window, window and seen]
            cm[masks, gold, guess] += 1
        matrices.append(cm)
        documents.append(doc)
    excluded.update(current)
    if (len(documents) != reference['coverage']['sentences'] or
            evaluate(np.array(labels), np.array(guesses), {}) != reference['aligned_only']):
        raise ValueError('Changed alignment or predictions')
    return np.array(matrices), documents, pair_hits


def scores(cm):
    """Use the same positive macro F1 and rounding convention as train_voice.evaluate."""
    hits = cm.diagonal(axis1=-2, axis2=-1)[..., 1:]
    denominator = (cm.sum(-1) + cm.sum(-2))[..., 1:]
    f1 = np.round(2*hits / np.maximum(1, denominator), 6)
    return np.concatenate((f1, f1.mean(-1, keepdims=True).round(6)), axis=-1)


def describe(cm, documents, pairs):
    total = cm.sum(0)
    result = {}
    for name, matrix, row in zip(GROUPS, total, scores(total), strict=True):
        result[name] = dict(tokens=int(matrix.sum()), matched_confusion=matrix.tolist(),
                            f1=dict(zip(METRICS, row.tolist(), strict=True)))
    known = {name: dict(hits=int(hits), support=int(n), recall=round(int(hits)/max(1, int(n)), 6))
             for name, (hits, n) in zip(NAMES[1:], pairs[1:], strict=True)}
    return dict(sentences=len(cm), documents=len(set(documents)), groups=result,
                aligned_same_form_and_gold_role_in_train=known)


def bootstrap(cm, documents, rng, cluster):
    # All roles, guesses, and subsets of a sentence receive the same multiplicity.
    if cluster:
        groups, index = np.unique(documents, return_inverse=True)
        pooled = np.zeros((len(groups), *cm.shape[1:]), dtype=int)
        np.add.at(pooled, index, cm)
        cm = pooled
    n = len(cm)
    weights = np.array([np.bincount(rng.integers(n, size=n), minlength=n) for _ in range(DRAWS)])
    totals = weights @ cm.reshape(n, -1)
    return scores(totals.reshape(DRAWS, *cm.shape[1:]))


def contrast(padt, pud):
    rng = np.random.default_rng(SEED)
    gap = scores(padt[0].sum(0)) - scores(pud[0].sum(0))
    result = {}
    for unit in ('document', 'sentence'):
        left, right = (bootstrap(cm, docs, rng, unit == 'document') for cm, docs, _ in (padt, pud))
        bounds = np.quantile(left - right, [.025, .975], axis=0)
        result[unit] = {group: {metric: [round(float(x), 6) for x in bounds[:, i, j]]
                                for j, metric in enumerate(METRICS)}
                        for i, group in enumerate(GROUPS)}
    return dict(point={g: dict(zip(METRICS, row.tolist(), strict=True))
                       for g, row in zip(GROUPS, gap.round(6), strict=True)}, ci95=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('checkpoint', 'padt', 'pud'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if sha256(args.checkpoint.read_bytes()).hexdigest() != voice_external.CHECKPOINT:
        raise ValueError('Expected the selected voice checkpoint')
    with np.load(args.checkpoint, allow_pickle=False) as data:
        model = [data['arr_' + str(i)] for i in range(11)]
        margin = data['margin'].item()
    reference = json.loads(Path(voice_external.__file__).with_suffix('.json').read_bytes())
    excluded, counts = set(), defaultdict(lambda: [0]*4)
    for _ in examples(args.padt/'train.conllu', 'train', excluded, counts, Counter()):
        pass  # Reuse train_voice's form and label counts without fitting.
    for b in source_blocks(args.padt/'dev.conllu', PINS['dev']):
        text, = [s[9:] for s in b.splitlines() if s.startswith('# text = ')]
        excluded.add(normalize(text))
    padt = observations(source_blocks(args.padt/'test.conllu', PINS['test']), excluded, counts,
                        model, margin, reference['padt'])
    pud = observations(source_blocks(args.pud, PUD_SHA), excluded, counts, model, margin, reference['pud'])
    print(json.dumps(dict(schema='nabt.fiber116.voice-gap.v1', authority='NONE',
                          padt_sha256=PINS, pud_sha256=PUD_SHA, checkpoint=voice_external.CHECKPOINT,
                          labels=NAMES, margin=margin, numpy=np.__version__, seed=SEED,
                          independent_bootstrap_draws=DRAWS, padt=describe(*padt), pud=describe(*pud),
                          padt_minus_pud=contrast(padt, pud)), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
