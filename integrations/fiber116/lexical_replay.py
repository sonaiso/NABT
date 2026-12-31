"""Post-evaluation dictionary recall, never a disambiguation or transfer score."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from transfer import PINS, PUD_SHA, source_blocks

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog.fiber116_open import REVIEW_PIN, observe


# Analyst's readings after inspection. UTF-8 offsets in untouched raw text.
# There is no claim that the treebanks annotate these sense labels.
READINGS = {
    'padt': {('alhayat.20010417.0149:p5u1', 233, 239): ('علم', 'know'),
             ('ummah.20040809.0076:p2u1', 563, 573): ('العقد', 'contract'),
             ('ummah.20040906.0014:p10u1', 312, 318): ('علم', 'knowledge')},
    'pud': {('n01020021', 112, 122): ('العقد', 'decade'),
            ('w01031003', 69, 75): ('علم', 'discipline')},
}


def replay(name, path, pin):
    counts = Counter(sentences=0, deferred=0, with_references=0, occurrences=0,
                     before=0, after=0)
    rows, seen = [], set()
    for block in source_blocks(path, pin):
        lines = block.splitlines()
        sid, = [s[12:] for s in lines if s.startswith('# sent_id = ')]
        text, = [s[9:] for s in lines if s.startswith('# text = ')]
        counts['sentences'] += 1
        report = observe({'text': text})['lexical']
        if report['status'] == 'DEFER' and report['reason'] == 'RESOURCE_LIMIT':
            counts['deferred'] += 1
            continue
        if report['status'] != 'REFERENCES_ONLY' or report['chosen'] is not None:
            raise ValueError('Unexpected dictionary result')
        counts['with_references'] += bool(report['occurrences'])
        for item in report['occurrences']:
            start, end = item['utf8_span']
            key = (sid, start, end)
            surface, sense = READINGS[name][key]
            if key in seen or text.encode()[start:end].decode() != surface:
                raise ValueError('Review identity or boundaries changed')
            seen.add(key)
            counts['occurrences'] += 1
            row = dict(sentence=sid, span=[start, end], expected=sense)
            for label, cutoff in [('before', 16), ('after', 20)]:
                candidates = [r['sense'] for r in item['candidates'] if r['case_id'] <= cutoff]
                row[label] = candidates
                counts[label] += sense in candidates
            rows.append(row)
    if seen != set(READINGS[name]):
        raise ValueError('Missing reviewed occurrence')
    return dict(counts=counts, rows=rows, input_sha256=pin)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('padt_test', type=Path)
    p.add_argument('pud_test', type=Path)
    a = p.parse_args()
    print(json.dumps(dict(review_sha256=REVIEW_PIN, independent_test=False, human_review=False,
                          scope='RAW_MATCHED_REFERENCES_ONLY_AFTER_INSPECTION',
                          padt=replay('padt', a.padt_test, PINS['test']),
                          pud=replay('pud', a.pud_test, PUD_SHA)), indent=2, sort_keys=True))
