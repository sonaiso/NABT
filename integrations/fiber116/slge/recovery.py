"""Offline oracle for four named fixtures, independent of the learned scorer.

Enumerate masks against a stateless, owner-compiled frame. Compare available
and minimum witnesses, the answer, and the owner's projected candidate set.
No claims about all valid readings or free Arabic. Run through NTP's dispatcher.
"""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from tools.grammar_catalog import gateway_routes, ntp

CORE = {'text', 'rule', 'context', 'exception', 'query', 'identity'}
FULL = CORE | {'condition', 'singleton'}


def cases():
    # Fixed contract: granting requires both membership and exclusion clearance.
    # Explicit membership in the exception needs neither the singleton nor A.
    q = json.loads((ROOT/'examples/io_gateway/fiber116.json').read_bytes())['payload']['input']['text']
    a, b = 'خَالِدٌ', 'سَالِمٌ'
    for target, status, needs in [(a, 'LICENSED', FULL), (b, 'BLOCKED', CORE)]:
        text = q.replace(a+'،', target+'،')
        yield (text, status, FULL, needs, 'Q', (target,))
    for text, key, values in [
        ('زَيْدٌ كَاتِبٌ', 'candidate_sense',
         ('فاعل التأليف', 'صاحب صنعة النثر', 'متولّي الكتابة في عمل إداري')),
        ('زَيْدٌ طَالِبٌ مُجْتَهِدٌ', 'candidate_attachment', ('صفة للأول', 'خبر ثانٍ')),
    ]:
        yield (text, 'DEFER', {'text', 'rule'}, None, key, values)


def run(text, cut):
    payload = ntp.request('fiber116', dict(text=text, withdraw=list(cut), slge_review=True))['payload']
    return gateway_routes.execute('ntp', payload)


def compare(case, cut, owner):
    _, expected, available, needs, key, alternatives = case
    live = available-set(cut)
    supported = needs is not None and live >= needs
    status = expected if supported else 'DEFER'
    minimal = (dict(size=len(needs), count=1, example=sorted(needs)) if supported else
               dict(size=None, count=0, example=None))
    proof = owner['proof']
    return dict(judgment=owner['status'] == proof['status'] == status,
                support=(proof['live'] == sorted(live) and proof['withdrawn'] == sorted(cut)
                         and proof['minimum_for_current_verdict'] == minimal),
                alternatives=(owner['chosen'] is None and owner['readings_are_candidates'] is True
                              and sorted(r[key] for r in owner['readings']) == sorted(alternatives)))


def evaluate():
    counts = Counter()
    for case in cases():
        text, _, available, *_ = case
        before = run(text, [])
        counts['texts'] += 1
        for size in range(len(available)+1):
            for cut in combinations(sorted(available), size):
                trial = run(text, cut)
                item = compare(case, cut, trial['owner_result'])
                counts.update(item)
                counts['joint'] += all(item.values())
                counts['snapshots'] += 1
                if cut:
                    counts['interventions'] += 1
                    counts['silenced'] += (trial['owner_result']['advisory'] is None
                                            and not trial['slge_observation']['occurrences'])
                    counts['restored'] += run(text, []) == before
    return dict(counts)


if __name__ == '__main__':
    print(json.dumps(evaluate(), indent=2))
