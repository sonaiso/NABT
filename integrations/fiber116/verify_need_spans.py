"""Independent stdlib check of the finite needs benchmark projections.

No model execution, provenance assertion, or authority. Check sources, spans,
baseline decisions and the reported exact-match counts using only saved files.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def key(text, spans):
    tokens = {w.start() for w in re.finditer(rb'\S+', text)}
    ends = {w.end() for w in re.finditer(rb'\S+', text)}
    found = set()
    previous = 0
    for span in spans:
        a, b = span['start'], span['end']
        check(type(a) is type(b) is int and previous <= a < b and a in tokens and b in ends,
              'improper boundaries')
        check(span['surface'].encode() == text[a:b], 'wrong surface')
        found.add((span['label'], a, b))
        previous = b
    return found


def exact(text, dictionary):
    wanted = []
    for phrase, votes in dictionary.items():
        label = votes.most_common(1)[0][0]
        for found in re.finditer(rb'(?<!\S)' + re.escape(phrase) + rb'(?!\S)', text):
            wanted.append((found.start(), -found.end(), label))
    result = set()
    nextstart = 0
    for start, neg_end, label in sorted(wanted):
        if start >= nextstart:
            result.add((label, start, -neg_end))
            nextstart = -neg_end
    return result


def score(confusion):
    tp, fp, fn = confusion
    return dict(tp=tp, fp=fp, fn=fn, precision=round(tp/max(tp+fp, 1), 6),
                recall=round(tp/max(tp+fn, 1), 6), f1=round(tp/max(tp+.5*(fp+fn), 1e-9), 6))


def verify(corpus, predictions, report):
    cases = {d['id']: d for d in corpus}
    check(len(cases) == len(predictions) == len(corpus), 'row count')
    check(set(cases) == {d['id'] for d in predictions}, 'case inventory')
    labels = report['labels'][1:]
    check(report['labels'] == ['outside', 'organic', 'survival', 'kin', 'reverence', 'sensory',
                               'abstract', 'clarification', 'negation'], 'unexpected labels')
    check({r['split'] for r in predictions} == {'train', 'dev', 'test'}, 'unexpected split')
    table = defaultdict(Counter)
    tokens = Counter()
    for row in corpus:
        if row['split'] != 'train':
            continue
        tokens['outside'] += len(row['text'].split())
        for label, phrase in row['cues']:
            table[phrase.encode()][label] += 1
            tokens[label] += len(phrase.split())
            tokens['outside'] -= len(phrase.split())
    check(tokens.most_common(1)[0][0] == report['head']['majority'] == 'outside', 'majority')
    for split in ('train', 'dev', 'test'):
        group = [row for row in predictions if row['split'] == split]
        facts = report['splits'][split]
        check(len(group) == facts['documents'], 'split size')
        check(len({cases[r['id']]['family'] for r in group}) == facts['families'], 'family count')
        check(sum(len(cases[r['id']]['text'].split()) for r in group) == facts['source_words'],
              'word count')
        check(sum(r['frozen'] != r['tuned'] for r in group) == facts['changed_sentences'],
              'changed sentences')
        for arm in ('majority', 'lookup', 'frozen', 'tuned'):
            matches = unseen = correct = 0
            counts = {k: [0, 0, 0] for k in ('micro', *labels)}
            for row in group:
                original = cases[row['id']]
                text = original['text'].encode()
                check(original['split'] == split and sha256(text).hexdigest() == row['source_sha256'],
                      'changed source or split')
                gold = key(text, row['gold'])
                check([[s['label'], s['surface']] for s in row['gold']] == original['cues'],
                      'changed gold')
                predicted = key(text, row[arm])
                check(all(t[0] in labels for t in predicted | gold), 'unknown class')
                if arm == 'majority':
                    check(not predicted, 'majority error')
                if arm == 'lookup':
                    check(predicted == exact(text, table), 'dictionary disagreement')
                matches += gold == predicted
                for t in gold | predicted:
                    i = 0 if t in gold and t in predicted else 1 if t in predicted else 2
                    counts[t[0]][i] += 1
                    counts['micro'][i] += 1
                    if t in gold and text[t[1]:t[2]] not in table:
                        unseen += 1
                        correct += t in predicted
            stats = facts['methods'][arm]
            check(stats['exact_sentences'] == matches and stats['unseen_gold'] == unseen
                  and stats['unseen_correct'] == correct, 'coverage')
            check(score(counts['micro']) == stats['micro'], 'micro disagreement')
            check({k: score(counts[k]) for k in labels} == stats['per_label'], 'per-label disagreement')
            check(round(sum(score(counts[k])['f1'] for k in labels)/len(labels), 6)
                  == stats['macro_f1'], 'macro disagreement')
            check(stats['sentences'] == len(group), 'sentence count')
            print(split, arm, counts['micro'], matches, correct, '/', unseen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus', type=Path)
    parser.add_argument('fit', type=Path)
    args = parser.parse_args()
    report = json.loads((args.fit / 'metrics.json').read_bytes())
    corpus = args.corpus.read_bytes()
    predictions = (args.fit / 'predictions.json').read_bytes()
    check(sha256(corpus).hexdigest() == report['corpus_sha256'], 'changed corpus')
    check(sha256(predictions).hexdigest() == report['predictions_sha256'], 'changed predictions')
    verify(json.loads(corpus), json.loads(predictions), report)


if __name__ == '__main__':
    main()
