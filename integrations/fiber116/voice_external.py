"""Internal paired-boundary control. Keep the selected PADT checkpoint fixed."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from train_voice import NAMES, PINS, evaluate, pack, predictions, raw, sentence, target
from transfer import PUD_SHA, normalize, source_blocks

CHECKPOINT = 'e9b4b970115d66184125a212606c20220eaadb8ab278f92bb868b47d744ccbdf'


def measure(data, excluded, model, margin):
    counts = Counter(removed=0, sentences=0, gold=0, raw=0, matched=0, multi=0)
    labels, guesses, seen = [], [], set()
    for block in data:
        text, surfaces, _ = sentence(block)
        key = normalize(text)
        seen.add(key)
        if key in excluded:
            counts['removed'] += 1
            continue
        tokens = raw._tokens(text)
        x = [raw._features(w, i, len(tokens)) for i, (_, _, w) in enumerate(tokens)]
        batch = pack([(x, [0]*len(x), [[]]*len(x), [], [])])
        guesses.extend(predictions(model, [batch], margin))
        rows = {int(r[0]): r for line in block.splitlines() if (r := line.split('\t'))[0].isdigit()}
        gold = {s: target(ids, rows) for s, ids in surfaces.items()}
        spans = [(a,b) for a,b,_ in tokens]
        if len(spans) != len(set(spans)):
            raise ValueError('Repeated output boundary')
        labels.extend(gold.get(s, -1) for s in spans)
        counts.update(sentences=1, raw=len(tokens), gold=len(gold),
                      matched=len(set(spans) & gold.keys()), multi=sum(v == -2 for v in gold.values()))
        for s in gold.keys() - set(spans):
            if gold[s] > 0:
                counts['unmatched_'+NAMES[gold[s]]] += 1
    y, z = np.array(labels), np.array(guesses)
    ok = y >= 0
    return dict(coverage=counts, all_positions=evaluate(y, z, counts),
                aligned_only=evaluate(y[ok], z[ok], {})), seen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('checkpoint', 'padt', 'pud'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if sha256(args.checkpoint.read_bytes()).hexdigest() != CHECKPOINT:
        raise ValueError('Expected the selected voice checkpoint')
    with np.load(args.checkpoint, allow_pickle=False) as data:
        model = [data['arr_' + str(i)] for i in range(11)]
        margin = data['margin'].item()
    exclude = set()
    for split in ('train','dev'):
        for b in source_blocks(args.padt/(split+'.conllu'), PINS[split]):
            lines = [line[9:] for line in b.splitlines() if line.startswith('# text = ')]
            key, = lines
            exclude.add(normalize(key))
    padt, test = measure(source_blocks(args.padt/'test.conllu', PINS['test']), exclude, model, margin)
    saved = json.loads(Path(__file__).with_name('voice_metrics.json').read_bytes())
    if padt['all_positions'] != saved['test']['context']:
        raise ValueError('The per-sentence test disagrees with the original batched scores')
    pud, _ = measure(source_blocks(args.pud, PUD_SHA), exclude | test, model, margin)
    print(json.dumps(dict(padt=padt, pud=pud, padt_sha256=PINS, pud_sha256=PUD_SHA,
                          checkpoint=CHECKPOINT, margin=margin, labels=NAMES, authority='NONE'),
                     sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
