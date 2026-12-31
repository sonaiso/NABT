"""Fit the composition readout from v1's frozen singleton training split only.

The factorization is a structural hypothesis. The retained structure split
is a known diagnostic, not a new blind test. Replay writes no installed data.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import ntp_ifadah as net, ntp_recursive as base, train_ntp_ifadah as original


def fit():
    """No user-supplied targets, model or hyperparameters."""
    import numpy as np

    _, _, eligible = original.inputs()
    rows = eligible['train']
    params = net.load()['parameters']
    x, y = [], []
    for row in rows:
        (word,) = net.groups(row)
        x.append(base.encode_state(params, word))
        force, frame = net.AXES[net.CANDIDATES.index(row['target_program'])]
        y.append([int(i == force) for i in range(len(net.FORCES))]
                 + [int(i == frame) for i in range(len(net.FRAMES))])
    # Two linear heads on one frozen word state. Ridge λ=1, no intercept.
    x = np.asarray(x)
    w = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ np.asarray(y))
    if not np.isfinite(w).all():
        raise ValueError('Invalid composition weights')
    weights = np.rint(w.T * net.COMPOSITION_SCALE).astype(np.int64).tolist()
    return {'schema': 'nabt.ntp-ifadah-composition.v2', 'encoder_sha256': net.MODEL_SHA256,
            'supervision_sha256': net.SUPERVISION_SHA256, 'alphabet_id': base.ALPHABET_ID,
            'training_rows': len(rows), 'scale': net.COMPOSITION_SCALE,
            'forces': list(net.FORCES), 'frames': list(net.FRAMES),
            'outer_force': weights[:len(net.FORCES)], 'inner_frame': weights[len(net.FORCES):],
            'authority': 'NONE', 'release_policy': 'REVIEW_ONLY'}


def check():
    raw = original.canonical(fit()).encode()
    if raw != net.COMPOSITION.read_bytes() or sha256(raw).hexdigest() != net.COMPOSITION_SHA256:
        raise ValueError('Composition readout does not replay')
    _, splits, eligible = original.inputs()
    old = net.load()
    report = {}
    for part, rows in splits.items():
        before = original.evaluate(old, rows)
        checked = 0
        for row, base in zip(rows, before['predictions'], strict=True):
            observation = net.observe(row['text'], row['source_id'])['observations'][0]
            if row['status'] != 'ELIGIBLE':
                if observation['status'] != row['status'] or 'scores' in observation:
                    raise ValueError('Unexpected promotion of a deferred input')
                continue
            if observation['status'] != 'PROPOSED':
                raise ValueError('No unique proposal')
            if len(net.groups(row)) == 1 and observation['scores'] != base['scores']:
                raise ValueError('Single-operator scores changed')
            checked += observation['proposed_name'] == row['target_program']
        report[part] = dict(before=before['correct_programs'], after=checked,
                            eligible=len(eligible[part]), deferred=before['deferred_rows'])
    return dict(splits=report, novelty=original.input_novelty(eligible),
                model_sha256=net.COMPOSITION_SHA256, authority='NONE')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--output', type=Path)
    mode.add_argument('--check', action='store_true')
    options = parser.parse_args()
    if options.check:
        print(original.canonical(check()))
    else:
        with options.output.open('xb') as stream:
            stream.write(original.canonical(fit()).encode())
