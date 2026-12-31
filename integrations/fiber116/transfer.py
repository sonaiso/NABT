"""No fitting or threshold selection. External, fixed-model evaluation only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from train_raw import PINS, raw, sentence

PUD_SHA = 'befc6dd18b5b8803644ae8208e2e5f52c0957a36437627c05110914ec42281a3'
WEIGHTS = 'c58dccb151eef4939fbbde9ae1f6b75b803331b6c1861021251499314d761638'
ROLES = (*raw.ROLES, 'passive_at_gold_verb', 'verb_and_passive')


def source_blocks(path, expected):
    blob = path.read_bytes()
    if sha256(blob).hexdigest() != expected:
        raise ValueError('Unexpected input ' + path.name)
    return blob.decode('utf-8').strip().split('\n\n')


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFC', text) if c.isalnum()).casefold()


def measure(data, excluded):
    if raw.PIN != WEIGHTS:
        raise ValueError('Transfer must run on the frozen checkpoint')
    labels = {r: Counter(tp=0, fp=0, fn=0, tn=0) for r in ROLES}
    counts = Counter(excluded_sentences=0, sentences=0, gold_spans=0, predicted_spans=0, matched=0)
    fingerprint = sha256()
    for block in data:
        text, _, gold = sentence(block)
        if normalize(text) in excluded:
            counts['excluded_sentences'] += 1
            continue
        # The model sees only the original string. No gold splits or feature columns.
        outputs = raw.analyze(text)
        fingerprint.update((json.dumps(outputs, sort_keys=True, separators=(',', ':'))+'\n').encode())
        proposals = {(w['start'], w['end']): set(w['roles']) for w in outputs['tokens']}
        if len(proposals) != len(outputs['tokens']):
            raise ValueError('Nonunique output spans')
        counts.update(sentences=1, gold_spans=len(gold), predicted_spans=len(proposals),
                      matched=len(gold.keys() & proposals.keys()))
        for span in gold.keys() | proposals.keys():
            got = proposals.get(span, set())
            want = {r for i, r in enumerate(raw.ROLES) if span in gold and gold[span][i]}
            for role in ROLES:
                if role == 'passive_at_gold_verb':
                    if 'verb' not in want:
                        continue
                    pred, actual = 'passive' in got, 'passive' in want
                elif role == 'verb_and_passive':
                    pred, actual = {'verb', 'passive'} <= got, 'passive' in want
                else:
                    pred, actual = role in got, role in want
                labels[role][('t' if actual == pred else 'f') + ('p' if pred else 'n')] += 1
    for row in labels.values():
        tp, fp, fn = row['tp'], row['fp'], row['fn']
        row['precision'] = round(tp / max(1, tp+fp), 6)
        row['recall'] = round(tp / max(1, tp+fn), 6)
        row['f1'] = round(2*tp / max(1, 2*tp+fp+fn), 6)
    return dict(spans=counts, metrics=labels, predictions_sha256=fingerprint.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('padt', type=Path)
    parser.add_argument('pud', type=Path)
    args = parser.parse_args()
    excluded = set()
    for split in ['train', 'dev']:
        data = source_blocks(args.padt/(split+'.conllu'), PINS[split])
        excluded.update(normalize(t) for b in data for t in re.findall(r'^# text = (.*)$', b, re.M))
    data = source_blocks(args.padt/'test.conllu', PINS['test'])
    padt = measure(data, excluded)
    excluded.update(normalize(sentence(b)[0]) for b in data)
    pud = measure(source_blocks(args.pud, PUD_SHA), excluded)
    print(json.dumps(dict(weights=WEIGHTS, padt_sha256=PINS, pud_sha256=PUD_SHA,
                          padt_disjoint=padt, pud_disjoint=pud), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
