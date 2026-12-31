"""Reconstruct the integer span readout from annotated cues only, then score transfer."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog import slge15 as s, fiber116_open
from tools.grammar_catalog.operations import exact_terms


def serialize(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()


def fit():
    raw = (HERE / 'cues.json').read_bytes()
    annotations = json.loads(raw)
    rows = json.loads(s.MATRIX.read_bytes())
    if set(annotations) != {r['id'] for r in rows}:
        raise ValueError('Incomplete classes')
    # Complete cues are positive. Their proper subspans are boundary negatives.
    # Count each kind once per phrase; avoid treating a longer occurrence as
    # evidence of every shorter word it contains.
    positives = defaultdict(Counter)
    negatives = Counter()
    for row in rows:
        k = row['id']
        for cue in set(map(s.spelling, annotations[k]+[row['title']])):
            spans = {p for _, _, p in s.windows(cue, exact_terms(cue))}
            if cue not in spans:
                raise ValueError('Invalid training phrase: '+cue)
            positives[cue][k] += 1
            negatives.update(spans-{cue})
    weights = {}
    for cue, count in positives.items():
        # Integer conditional precision in ten-thousandths; no class selection.
        denom = negatives[cue]+sum(count.values())
        weights[cue] = {k: 10000*v//denom for k,v in count.items()}
    return serialize(dict(schema='nabt.slge15.cues.v1', matrix=sha256(s.MATRIX.read_bytes()).hexdigest(),
                          annotations=sha256(raw).hexdigest(), weights=weights))


def evaluate():
    if fit() != s.MODEL.read_bytes():
        raise ValueError('Readout did not reproduce')
    raw = (HERE/'transfer.json').read_bytes()
    if sha256(raw).hexdigest() != 'f8cba0b897cd2d6193e5aa9e2e120121e9567377f60280ed8c913bae12e92759':
        raise ValueError('Changed transfer set')
    totals = Counter()
    predictions = []
    for row in json.loads(raw):
        text, label = row['text'], row['id']
        if (label == '00') != (row['cue'] == '') or row['cue'] not in text:
            raise ValueError('Malformed reference')
        observed = s.observe(fiber116_open.observe({'text':text}))
        if observed.get('reason'):
            raise ValueError('Unexpected unavailable observation')
        hits = observed['occurrences']
        proposed = {h['criterion'] for h in hits}
        totals['examples'] += 1
        totals['proposals'] += len(proposed)
        totals['positive'] += label != '00'
        totals['topic_found'] += label in proposed
        totals['exact_cue_found'] += any(h['criterion']==label and h['surface']==row['cue'] for h in hits)
        totals['quiet_negative'] += label=='00' and not proposed
        totals['exact_set'] += proposed == ({label} if label!='00' else set())
        predictions.append(sorted(proposed))
    return dict(counts=dict(totals), labels=predictions, transfer=sha256(raw).hexdigest(),
                model=s.MODEL_PIN, human_gold=False, authority='NONE')


if __name__ == '__main__':
    print(json.dumps(evaluate(),indent=2))
