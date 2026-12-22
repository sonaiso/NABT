"""Continue the installed eight-row readout, using the same pinned v2 replay data.

Generate offline into a new directory. Treated as a finite projection update, not
a training run on the backbone or an external semantic authority.
"""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess

# refit sets BLAS thread counts before importing NumPy.
import refit
from refit import np, require, widen

PARENT = 'eeed0f1c853533d9090b4510596142bf9f5a3680'
PINS = {
    'rows.json': 'abf135588d6519786da8b6378cc9664ed155f06e4d55075400ce410a5b4779d4',
    'fiber116_v1.json': 'b8e7f7f7248d4f0fe3bdb509c10e1c29aef6edb8deb616dd1e33ff36fd0d9837',
}


def parent(folder, path):
    raw = ((folder / path.name).read_bytes() if folder else
           subprocess.check_output(['git', 'show', f'{PARENT}:{path.as_posix()}'], cwd=refit.ROOT))
    require(sha256(raw).hexdigest() == PINS[path.name], 'Wrong previous release')
    return json.loads(raw)


def dataset(data):
    tree = refit.read_cache(data, 'tree_inputs')['h']
    cache = {k: refit.read_cache(data, k) for k in
             ('frozen', 'extra', 'installed_states', 'calibration', 'unchanged', 'holdout')}
    frozen = cache['frozen']
    # Only the first 44 items in this historical "holdout" are replay anchors.
    anchors = np.vstack([
        widen(frozen['previous']), cache['extra']['h'], widen(frozen['h']),
        widen(frozen['challenge']), widen(cache['installed_states']['h']),
        widen(cache['calibration']['h']), widen(tree[126:]), widen(cache['holdout']['h'][:44]),
    ])
    require(anchors.shape == (866, 4096) and tree.shape == (150, 4096), 'Wrong feature count')
    return tree[:126], anchors, cache


def math_nll(cache, answers, weights):
    # The only excluded states with both full logits and gold next-token labels.
    scores = cache['holdout']['full_vocab'].copy()
    scores[:, 3:11] = widen(cache['holdout']['h'][-24:]) @ weights.T
    ids = [n + 3 for _, n in answers]
    require(len(ids) == len(scores) == 24, 'Wrong arithmetic evaluation')
    scores -= scores.max(1, keepdims=True)
    return round(float((np.log(np.exp(scores).sum(1)) - scores[np.arange(24), ids]).mean()), 12)


def run(data, previous, out):
    rows = parent(previous, refit.ROWS)
    ledger = parent(previous, refit.LEDGER)
    z, anchors, cache = dataset(data)
    old_words = refit.decode(rows)
    before = refit.compile_tree(z, old_words)
    require(before == ledger['model'], 'Wrong previous projection')
    bits = [[int(c) for c in format(i, '07b')] for i in range(116)]
    bits.extend([[v] * 7 for v in (0, 0, 0, 1, 1, 0, 0, 1, 1, 0)])
    targets = 2 * np.array(bits) - 1
    old = widen(old_words)
    # Fixed single pass, starting at the deployed rows rather than the v2 archive.
    words = refit.fit(widen(z), anchors, old, targets)
    new = widen(words)
    after = refit.compile_tree(z, words)
    signs = np.concatenate([targets[:116].ravel(), targets[116:, 0]])
    margins = [refit.signed_margins(t) * signs for t in (before, after)]
    errors = [float(np.mean((m / 1e6 - 1) ** 2)) for m in margins]
    require(margins[1].min() > margins[0].min() > 0 and errors[1] < errors[0],
            'Unimproved calibration')
    drift = anchors @ (new - old).T
    rms = float(np.sqrt(np.mean(drift ** 2)))
    require(rms < 0.00025, 'Replay score drift exceeded calibration budget')

    # Evaluation begins after the weights have been fixed.
    answers = json.loads(refit.pinned('holdout_design.json',
                         (data / 'holdout_design.json').read_bytes()))['arithmetic']
    unchanged = refit.retention(old, new, anchors, cache, answers)
    rows.update(sha256=after['weights_sha256'], data=base64.b64encode(words.tobytes()).decode())
    ledger['model'] = after
    raw = (json.dumps(ledger, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    report = dict(
        baseline_commit=PARENT, tensor=rows['tensor'], row_ids=list(range(3, 11)),
        before_sha256=before['weights_sha256'], after_sha256=after['weights_sha256'],
        ledger_sha256=sha256(raw).hexdigest(), changed=int((words != old_words).sum()),
        changed_per_row=(words != old_words).sum(1).tolist(), values=words.size,
        replay_states=len(anchors), unchanged=unchanged,
        correct_margins=[int((m > 0).sum()) for m in margins],
        minimum_micro=[int(m.min()) for m in margins],
        minimum_gate_micro=[int(m[812:].min()) for m in margins],
        mean_squared_error_to_unit_margin=[round(e, 12) for e in errors],
        replay_delta_rms=round(rms, 12), replay_delta_max=round(float(abs(drift).max()), 12),
        math_excluded_24_mean_nll_nats=[math_nll(cache, answers, w) for w in (old, new)],
        training_vectors=126, numpy=np.__version__,
    )
    out.mkdir(parents=True, exist_ok=False)
    (out / 'rows.json').write_bytes((json.dumps(rows, indent=2) + '\n').encode())
    (out / 'fiber116_v1.json').write_bytes(raw)
    (out / 'refit_metrics.json').write_bytes((json.dumps(report, indent=2) + '\n').encode())
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--parent', type=Path, help='Optional flat directory of both previous JSON files')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.parent, args.out), indent=2))
