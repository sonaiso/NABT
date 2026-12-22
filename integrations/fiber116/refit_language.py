"""Post-fit language and distribution checks. Inputs fixed, no training or selection.

Unlabelled historical anchor states admit a distribution comparison, not an
observed next-token loss. Fresh Arabic below has next-token labels from spelling.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import refit_continuation as step
from refit import ROWS, ROOT, decode, widen, require, np
import sentencepiece as sp
import torch
from train_masdar_norms import Reader, norm, block, check_finite

# Constructed pairs. No semantic targets and no benchmark claim.
SAMPLES = (
    'حضر جميع المتدربين.', 'حضر جميع المتدربين إلا خالدا.',
    'اختر مقالا.', 'اختر مقالا موثقا.',
    'إذا حضر المشرف بدأ الاجتماع.', 'بدأ الاجتماع في غياب المشرف.',
    'ارتفع الماء بسبب هطول المطر.', 'ارتفع الماء بعد هطول المطر.',
    'توقف العمل لوجود عطل.', 'استؤنف العمل بعد إصلاح العطل.',
    'اسأل القرية عن الرحلة.', 'اسأل أهل القرية عن الرحلة.',
    'استغرقت المرحلتان عشرة أيام متتالية.', 'تخلل المرحلتين يوم توقف.',
    'نسي سامح موعده فاعتذر.', 'نسي سامح موعده ثم سافر.',
    'سلمت ثلاث نسخ بالضبط.', 'سلمت ثلاث نسخ على الأقل.',
    'لا تخدش سطح اللوحة.', 'لا تمزق اللوحة.',
    'هذه البطاقة للباحثين فقط.', 'هذه البطاقة للباحثين عادة.',
    'هل تتلف العينة بالحرارة؟', 'هل تتلف العبوة بالحرارة؟',
    'بدأ العمل بالتعليمات الجديدة أمس.', 'اقتصر التعديل على فرع واحد.',
    'يحفظ الأصل في غلاف.', 'هل تحفظ النسخة في غلاف أيضا؟',
    'الوثيقتان هشتان.', 'الوثيقتان متشابهتان في اللون.',
)


def report(model, data, previous, current):
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    reader = Reader(model)
    t = sp.SentencePieceProcessor(model_file=str(model / 'tokenizer.model'))
    tokens = [[1] + t.encode(s) for s in SAMPLES]
    pairs = [(i, j-1, v) for i, row in enumerate(tokens) for j, v in enumerate(row) if j]
    ii, jj, y = map(torch.tensor, zip(*pairs))
    k = max(map(len, tokens))
    ids = torch.tensor([r+[0]*(k-len(r)) for r in tokens])
    x = reader.read('model.embed_tokens.weight')[ids]
    for i in range(32):
        x = block(x, reader.layer(i))
        check_finite(x)
    hidden = norm(x, reader.read('model.norm.weight'))[ii, jj].double()
    _, anchors, _ = step.dataset(data)
    require(hidden.shape == (len(y), 4096), 'feature count')
    h = torch.cat([hidden, torch.from_numpy(anchors)])
    head = reader.read('lm_head.weight')
    require(head.shape == (64000, 4096), 'vocabulary')
    old = step.parent(previous, ROWS)
    new = json.loads(current.read_bytes())
    # Both arms share frozen non-target rows; only rows 3..10 differ.
    logits = torch.cat([h @ chunk.double().T for chunk in head.split(2048)], dim=1)
    check_finite(logits)
    n = len(y)
    losses, choices, target_logits, logs = [], [], [], []
    for rows in (old, new):
        scores = h @ torch.from_numpy(widen(decode(rows))).T
        logits[:, 3:11] = scores
        choices.append(logits.argmax(1))
        log_z = logits.logsumexp(1)
        logs.append(log_z)
        target_logits.append(scores)
        losses.append(float((log_z[:n]-logits[torch.arange(n), y]).mean()))
    same = choices[0] == choices[1]
    # All terms outside the changed rows cancel in E_old[logit_old - logit_new].
    p = (target_logits[0]-logs[0][:, None]).exp()
    kl = logs[1] - logs[0] + (p*(target_logits[0]-target_logits[1])).sum(1)
    return dict(corpus_sha256=sha256('\n'.join(SAMPLES).encode()).hexdigest(),
                rows_sha256=[old['sha256'], new['sha256']], texts=len(tokens),
                targets=n, mean_nll_nats=losses, vocabulary=64000, layers=32,
                matching_top1_tokens=int(same[:n].sum()),
                anchor_count=len(anchors), matching_top1_anchors=int(same[n:].sum()),
                mean_anchor_kl_nats=float(kl[n:].mean()), torch=torch.__version__,
                numpy=np.__version__, head_precision='float64', model=reader.pins)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--parent', type=Path)
    parser.add_argument('--rows', type=Path, default=ROOT / ROWS)
    args = parser.parse_args()
    with torch.inference_mode():
        print(json.dumps(report(args.model, args.data, args.parent, args.rows),
                         indent=2, allow_nan=False))
