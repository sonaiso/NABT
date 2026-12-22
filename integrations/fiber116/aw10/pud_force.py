"""No fitting. Probe the previously saved style head using final punctuation as a proxy.

Usage: python pud_force.py ar_pud-ud-test.conllu ar_padt-ud-test.conllu
No corpus text is written to the report. Full sentences are submitted to the
research reader, including examples outside the short diagnostic CLI scope.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

import numpy as np
import reader
from tape import bare, terms

PINS = {
    "pud": "a6d574a46815f6d6e7fa2e92944a2bbde0acaad5013010d92a99f1ef711ce17b",
    "padt": "aeb58c1597411fa746c946d6d16b30b7a6bce442a5b73f4f27c11d26589ceaf4",
}
ROOT = Path(__file__).resolve().parent
OPENERS = frozenset("هل أين متى لماذا كيف كم ماذا أي أليس أليست ألم ألن أيمكن ما من".split())


def strip_terminal(t):
    end = len(t)
    while end and (t[end - 1].isspace() or unicodedata.category(t[end - 1]).startswith("P")):
        end -= 1
    return t[:end]


def opener(t):
    parsed = terms(bare(t))
    return bool(parsed) and parsed[0][0] in OPENERS


def score(gold, pred):
    tn, fp, fn, tp = map(int, np.bincount(2 * np.array(gold, dtype=int) + np.array(pred, dtype=int), minlength=4))
    def ratio(a, b):
        return a / b if b else None
    pf = ratio(2*tp, 2*tp+fp+fn)
    nf = ratio(2*tn, 2*tn+fp+fn)
    return dict(tn=tn, fp=fp, fn=fn, tp=tp, precision=ratio(tp,tp+fp),
                recall=ratio(tp,tp+fn), specificity=ratio(tn,tn+fp),
                positive_f1=pf, negative_f1=nf,
                macro_f1=(pf+nf)/2 if pf is not None and nf is not None else None)


def analyze(name, path, training):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"Unexpected SHA-256 for {name}")
    original = [line[len("# text = "):].rstrip() for line in raw.decode("utf-8").splitlines()
                if line.startswith("# text = ")]
    gold = [s.endswith(("؟", "?")) for s in original]
    texts = [strip_terminal(s) for s in original]
    predictions = []
    for start in range(0, len(texts), 32):
        chunk = texts[start:start+32]
        predictions.extend(r["style"] for r in reader.predict(chunk, "style"))
        reader.features.cache_clear()
    assert len(predictions) == len(gold)
    return dict(source_sha256=PINS[name], n=len(texts), questions=sum(gold),
                distinct_after_strip=len(set(texts)), empty_after_strip=texts.count(""),
                exact_training_overlap_after_strip=sum(s in training for s in texts),
                outside_diagnostic_scope=sum(not 0 < len(s.encode()) <= 1024 or
                        not 1 <= len(terms(s)) <= 12 for s in texts),
                internal_question_mark=sum("؟" in s or "?" in s for s in texts),
                predicted_styles=dict(Counter(s or "tie" for s in predictions)),
                model=score(gold, [s=="istifham" for s in predictions]),
                opener=score(gold, [opener(s) for s in texts]),
                always_non_question=score(gold, [False]*len(texts)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pud")
    p.add_argument("padt")
    args = p.parse_args()
    with np.load(ROOT/"weights.npz",allow_pickle=False) as z:
        pins = {key:sha256(z[key].tobytes()).hexdigest() for key in z.files if key.startswith("style_")}
        supports = z["style_support"].tolist()
    train = {strip_terminal(s) for s in supports}
    result = dict(authority="NONE", style_arrays_sha256=pins, style_train_count=len(supports),
                  opener_terms=sorted(OPENERS),
                  target="Final ؟ or ? before removal of all trailing punctuation and whitespace. "
                         "All other endings count as negative. Only a predicted istifham counts positive.",
                  limitation_ar="العينة قليلة الاستفهام. لا تدل علامة الوقف وحدها على قصد المتكلم، "
                          "ولا يمثل غيابها خبرا بالضرورة. قد يكون الاستفهام منقولا أو إنكاريا. "
                          "هذه ملاحظة نقل من عبارات مصنوعة إلى جمل أطول، دون تحكيم بشري للأسلوب.",
                  reports={name:analyze(name, getattr(args,name), train) for name in PINS})
    f = Path(__file__).with_suffix(".json")
    if f.exists():
        if json.loads(f.read_text()) != result:
            raise ValueError("Changed result or frozen style head")
    else:
        f.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    for name,r in result["reports"].items():
        print(name,r["n"],r["questions"],r["model"],r["opener"],r["exact_training_overlap_after_strip"])
