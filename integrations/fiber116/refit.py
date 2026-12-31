"""Offline Fiber116 refit from frozen ALLaM states. No runtime or gateway dependency."""
import argparse
import base64
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

for key in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[key] = '1'

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PARENT = '6ddd0be494e2ba462165f5449bcaa42b10809017'
ROWS = Path('integrations/fiber116/rows.json')
LEDGER = Path('tools/grammar_catalog/data/fiber116_v1.json')
PINS = {
    'rows.json': 'facccfb6820407abf00406fcd1499c4bd8919e3fdc5c257fb1747a3a108a0b39',
    'fiber116_v1.json': 'e93c97f6c5aef5484d904db84b18840283590dd136d2896fb6f2a4c824ee8086',
    'update.safetensors': 'ebdd8695eb2df4c940cd124080f776cfdd44a3cb8d9d2d2274f9052d3786b5f4',
    'tree_inputs.npz': '3dfb3211e545faed468c3d59c7f8060ca17115b5670dbba418896bfc6676f623',
    'frozen.npz': '7565d59b4fd1caaf1616c752ebe2601babbde6ff186d6f6d5a9521ef3e2777e8',
    'extra.npz': '6f92d761278e5410aa836d967681a1709705a5769e541e6722f7883be312cfcb',
    'calibration.npz': '4e9dd5d6f8b13bf8140dcee023646e5f714679f1680f36aef6deec5bd48d5de8',
    'installed_states.npz': '792b6255c3c3d6a3fdde1af48cc8e42576b55f766b7177e34d5ecbc438a8ffc0',
    'unchanged.npz': '251dcf3f75fd410fff3b57948730e6aac280102d7ec2de3abd44e4a3366725aa',
    'holdout.npz': 'e99351acbccfc19e5168b0d49f5a2b3aeae5a1e218ff64c033d7304f9a11f3cb',
    'holdout_design.json': '397df850813318ea50ac0e3bdb9d8ff8d2af62a9355954a1e2343b73096cf298',
}


def require(test, why):
    if not test:
        raise ValueError(why)


def pinned(name, blob):
    require(sha256(blob).hexdigest() == PINS[name], f'Wrong input {name}')
    return blob


def widen(words):
    return (words.astype('uint32') << 16).view('float32').astype('float64')


def bf(x):
    require(np.isfinite(x).all(), 'Nonfinite update')
    bits = np.ascontiguousarray(x, 'float32').view('uint32')
    return ((bits + 0x7fff + ((bits >> 16) & 1)) >> 16).astype('<u2')


def decode(rows):
    blob = base64.b64decode(rows['data'], validate=True)
    require(rows['tensor'] == 'lm_head.weight' and rows['first_row'] == 3
            and rows['format'] == 'BF16_LE' and rows['shape'] == [8, 4096]
            and sha256(blob).hexdigest() == rows['sha256'], 'Invalid BF16 rows')
    return np.frombuffer(blob, '<u2').reshape(8, 4096)


@lru_cache(maxsize=65536)
def units(word):
    """Exact BF16 value times 2**133, including subnormals."""
    exp = (word >> 7) & 255
    require(exp < 255, 'Nonfinite BF16')
    mantissa = (word & 127) + (128 if exp else 0)
    return (-1 if word & 32768 else 1) * (mantissa << max(0, exp - 1))


def compile_tree(z, words):
    # Integer products with common denominator 2**266. Round ties to even.
    weights = [list(map(units, row)) for row in words.tolist()]

    def margin(n):
        q, r = divmod(n * 1_000_000, 1 << 266)
        return q + int(r > 1 << 265 or (r == 1 << 265 and q % 2))

    def scores(row):
        x = list(map(units, row))
        logits = [sum(a*b for a, b in zip(x, w, strict=True)) for w in weights]
        return [margin(v - logits[7]) for v in logits[:7]]

    table = [scores(row) for row in z.tolist()]
    gates = {k: [r[0] for r in table[i:j]]
             for k, i, j in [('and', 116, 120), ('eq', 120, 124), ('not', 124, 126)]}
    return dict(cells=table[:116], gates=gates, profile='fiber116.tree.v2',
                weights_sha256=sha256(words.tobytes()).hexdigest())


def signed_margins(tree):
    return np.array([m for row in tree['cells'] for m in row]
                    + [m for key in ('and', 'eq', 'not') for m in tree['gates'][key]])


def fit(z, anchors, w, targets):
    # Ridge regression on logit displacements. Centering removes the shared
    # offset from each seven-contrast target. Anchors target zero displacement.
    x = np.vstack([z, anchors])
    gram = x @ x.T
    ridge = np.diag(gram).mean() * 1e-10
    basis = np.linalg.solve(gram + np.eye(len(x)) * ridge, x)
    scores = z @ w.T
    residual = targets - (scores[:, :7] - scores[:, 7:])
    shift = np.column_stack([residual, np.zeros(len(z))])
    shift -= shift.mean(1, keepdims=True)
    optimum = w + shift.T @ basis[:len(z)]

    # Quantization-aware coordinate descent minimizes ||(Wq - optimum) X^T||².
    out = widen(bf(optimum))
    cols = x.T.copy()
    sq = np.einsum('ij,ij->i', cols, cols)
    err = (out - optimum) @ cols
    for _ in range(8):
        for j, col in enumerate(cols):
            before = out[:, j].copy()
            out[:, j] = widen(bf(before - err @ col / sq[j]))
            step = out[:, j] - before
            if np.any(step):
                err += step[:, None] * col
    return bf(out)


def retention(old, new, anchors, cache, answers):
    def stable(a, b):
        require(np.array_equal(a, b), 'Changed replay decision')
        return int(len(a))

    def predictions(w):
        scores = anchors @ w.T
        prior = scores[:302]
        ids, best = cache['unchanged']['ids'], cache['unchanged']['scores']
        win = prior.argmax(1) + 3
        val = prior.max(1)
        full = np.where((val > best) | ((val == best) & (win < ids)), win, ids)
        raw = scores[:, [1, 2, 3]] - scores[:, [0, 4, 4]]
        return (prior[:, :5].argmax(1), win, full, np.sign(raw),
                np.sign(raw[-44:]))

    names = ['top1_of_5', 'top1_of_8', 'top1_of_64000',
             'all_three_contrasts', 'former_holdout_three_contrasts']
    report = {key: stable(a, b) for key, a, b in
              zip(names, predictions(old), predictions(new), strict=True)}
    for name, h, full in [
        ('math_replay_16', cache['extra']['h'][-16:], cache['extra']['math_logits']),
        ('math_excluded_24', widen(cache['holdout']['h'][-24:]), cache['holdout']['full_vocab']),
    ]:
        choices = []
        for w in (old, new):
            scores = full.copy()
            scores[:, 3:11] = h @ w.T
            choices.append(scores.argmax(1))
        report[name] = stable(*choices)
        if len(h) == 24:
            gold = [answer + 3 for _, answer in answers]
            report['math_excluded_hits_before_after'] = [int(sum(y == gold)) for y in choices]
    return report


def read_cache(folder, name):
    from io import BytesIO
    filename = name + '.npz'
    with np.load(BytesIO(pinned(filename, (folder / filename).read_bytes())),
                 allow_pickle=False) as bundle:
        return dict(bundle)


def load_parent(folder, path):
    blob = ((folder / path.name).read_bytes() if folder else
            subprocess.check_output(['git', 'show', f'{PARENT}:{path.as_posix()}'], cwd=ROOT))
    return json.loads(pinned(path.name, blob))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path, help='v2/data directory')
    parser.add_argument('--parent', type=Path, help='Directory with both original JSON files')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--out', type=Path, help='Write two JSON files and metrics here')
    group.add_argument('--check', type=Path, nargs='?', const=ROOT,
                       help='Check installed rows and margins without fitting, or a flat output dir')
    args = parser.parse_args()
    tree = read_cache(args.data, 'tree_inputs')['h']
    z = tree[:126]
    if args.check:
        def read(path):
            return json.loads((args.check / (path if args.check == ROOT else path.name)).read_bytes())
        rebuilt = compile_tree(z, decode(read(ROWS)))
        require(rebuilt == read(LEDGER)['model'], 'Compiled margins differ')
        print(json.dumps(dict(identical_margins=822, weights_sha256=rebuilt['weights_sha256'])))
        return

    rows = load_parent(args.parent, ROWS)
    ledger = load_parent(args.parent, LEDGER)
    parent = decode(rows)
    archive = pinned('update.safetensors', (args.data / 'update.safetensors').read_bytes())
    start = 8 + int.from_bytes(archive[:8], 'little')
    require(archive[start:] == parent.tobytes(), 'Archived v2 weights differ')
    before = ledger['model']
    require(compile_tree(z, parent) == before, 'Parent margins differ')

    cache = {k: read_cache(args.data, k) for k in
             ('frozen', 'extra', 'installed_states', 'calibration', 'unchanged', 'holdout')}
    frozen = cache['frozen']
    # The former 44-sentence holdout is now a replay constraint. Its 24
    # arithmetic neighbors are used only after fixing the new BF16 rows.
    anchors = np.vstack([
        widen(frozen['previous']), cache['extra']['h'], widen(frozen['h']),
        widen(frozen['challenge']), widen(cache['installed_states']['h']),
        widen(cache['calibration']['h']), widen(tree[126:]), widen(cache['holdout']['h'][:44]),
    ])
    # Zero-based cell index, most significant bit first, then AND, XNOR, NOT.
    bits = [[int(c) for c in format(i, '07b')] for i in range(116)]
    bits.extend([[v] * 7 for v in (0, 0, 0, 1, 1, 0, 0, 1, 1, 0)])
    target = 2 * np.array(bits) - 1
    old = widen(parent)
    words = fit(widen(z), anchors, old, target)
    after = compile_tree(z, words)
    signs = np.concatenate([target[:116].ravel(), target[116:, 0]])
    margins = [signed_margins(t) * signs for t in (before, after)]
    require(margins[1].min() > margins[0].min() > 0, 'Incorrect or unimproved tree')
    answers = json.loads(pinned('holdout_design.json',
                        (args.data / 'holdout_design.json').read_bytes()))['arithmetic']
    unchanged = retention(old, widen(words), anchors, cache, answers)
    rows.update(sha256=after['weights_sha256'], data=base64.b64encode(words.tobytes()).decode())
    ledger['model'] = after
    ledger_bytes = (json.dumps(ledger, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    report = dict(
        baseline_commit=PARENT, tensor=rows['tensor'], row_ids=list(range(3, 11)),
        before_sha256=before['weights_sha256'], after_sha256=after['weights_sha256'],
        ledger_sha256=sha256(ledger_bytes).hexdigest(), changed=int((words != parent).sum()),
        changed_per_row=(words != parent).sum(1).tolist(), values=words.size,
        replay_states=len(anchors), unchanged=unchanged, correct_margins=[int((m > 0).sum()) for m in margins],
        minimum_micro=[int(m.min()) for m in margins],
        minimum_gate_micro=[int(m[812:].min()) for m in margins],
        mean_squared_error_to_unit_margin=[round(float(np.mean((m / 1e6 - 1)**2)), 12)
                                           for m in margins],
    )
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / ROWS.name).write_bytes((json.dumps(rows, indent=2) + '\n').encode())
    (args.out / LEDGER.name).write_bytes(ledger_bytes)
    result = json.dumps(report, indent=2) + '\n'
    (args.out / 'metrics.json').write_bytes(result.encode())
    print(result, end='')


if __name__ == '__main__':
    main()
