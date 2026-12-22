"""Internal finite experiment. From the repository root run
OPENBLAS_NUM_THREADS=1 PYTHONPATH=src:. python integrations/fiber116/revision_probe.py

Predict a change of PASS membership after one further withdrawal. The installed
evaluator supplies all labels. Its statuses, supports and traces never enter X.
The experiment has no inference authority and never changes runtime weights.
"""
from collections import Counter
from itertools import combinations
import json

import numpy as np

from tools.grammar_catalog import causal_audit, causal_cases, causal_policy, transition_gates

# Variants sharing source text are inseparable, including the three strike profiles.
SPLITS = {
    'train': ('lamp', 'prior_crack', 'count', 'rival_cues', 'door', 'necessity'),
    'dev': ('notice', 'commission'),
    'heldout': ('device', 'exercise', 'opposed', 'out_of_scope'),
}
SEED, HIDDEN, EPOCHS = 116, 16, 250
STATIC = ('direct', 'upstream', 'positive_witness', 'norm_witness', 'blocker_key',
          'goal_paths', 'required_keys', 'blocker_keys')
STATE = ('active_on_required_positive', 'active_on_required_negative',
         'active_on_blocker_positive', 'active_on_blocker_negative',
         'active_same_key_positive', 'active_same_key_negative')


def graph(name):
    if name in transition_gates.PROFILES:
        return transition_gates.SOURCE, transition_gates.inventory(name), transition_gates.graph()
    text = causal_cases.TEXTS[name]
    base, goals, _, _ = causal_audit._linguistic(text, 'revision_probe', ())
    extra, checks = causal_cases.dossier(name)
    return text, base + extra, goals + checks


def topology(goals):
    """Pool all paths, losing alternative-specific information. No policy decisions."""
    cones = {}
    for goal in goals:
        direct, upstream, blockers = set(), set(), set()
        for path in goal.paths:
            blockers.update(path.blockers)
            direct.update(path.blockers)
            if path.norm:
                direct.add(path.norm)
            for key in path.requires:
                if key in cones:
                    child_direct, child_upstream, child_blockers = cones[key]
                    upstream.update(child_direct | child_upstream)
                    blockers.update(child_blockers)
                else:
                    direct.add(key)
        cones[goal.name] = direct, upstream, blockers
    return cones


def examples(witnesses, goals):
    names = [w.name for w in witnesses]
    # Cache only PASS membership per unordered state. The same double cut is
    # reached in two orders, each with its own start state and prediction.
    passed = {}
    for size in (0, 1, 2):
        for cuts in combinations(names, size):
            replay = causal_policy.evaluate(witnesses, goals, cuts)
            passed[frozenset(cuts)] = {k for k, v in replay['goals'].items()
                                       if v['status'] == 'PASS'}
    cones = topology(goals)
    for previous in (None, *witnesses):
        prior = frozenset() if previous is None else frozenset([previous.name])
        active = [w for w in witnesses if w.name not in prior]
        for goal in goals:
            direct, upstream, blockers = cones[goal.name]
            relevant = direct | upstream
            required = relevant - blockers

            def counts(keys):
                return tuple(sum(w.key in keys and w.positive == sign for w in active)
                             for sign in (True, False))

            state = counts(required) + counts(blockers)
            for target in active:
                key = target.key
                static = (key in direct, key in upstream, target.positive,
                          target.kind == 'norm', key in blockers, len(goal.paths),
                          len(required), len(blockers))
                x = tuple(map(int, static + state + counts({key})))
                connected = key in relevant
                # Structural heuristic ignoring signs, conflicts and alternatives.
                intact = previous is None or previous.key not in relevant
                before = goal.name in passed[prior]
                after = goal.name in passed[prior | {target.name}]
                yield x, int(after) - int(before), connected, connected and intact


def data():
    installed = set(causal_cases.TEXTS) | set(transition_gates.PROFILES)
    names = sum(SPLITS.values(), ())
    if set(names) != installed or len(names) != len(installed):
        raise ValueError('Expected every installed dossier and profile exactly once')
    result, seen = {}, {}
    for split, names in SPLITS.items():
        rows, sources, labels = [], set(), []
        for name in names:
            text, witnesses, goals = graph(name)
            if seen.setdefault(text, split) != split:
                raise ValueError('Shared source across splits')
            sources.add(text)
            start = len(rows)
            rows.extend(examples(witnesses, goals))
            count = len(rows) - start
            if count != len(goals) * len(witnesses)**2:
                raise ValueError('Incomplete ordered withdrawals')
            labels.extend([name] * count)
        x, delta, reach, intact = map(np.asarray, zip(*rows))
        result[split] = dict(x=x, delta=delta, reach=reach, intact=intact,
                             case=np.asarray(labels), sources=sources)
    return result


def fit(x, y, checkpoint=None):
    """Full-batch tanh MLP, binary cross-entropy, Adam. Fixed budget, no tuning."""
    rng = np.random.default_rng(SEED)
    center, scale = x.mean(0), np.maximum(x.std(0), 0.5)
    x = (x - center) / scale
    d = x.shape[1]
    w = rng.normal(size=(d, HIDDEN)) / np.sqrt(d)
    b = np.zeros(HIDDEN)
    v = rng.normal(size=HIDDEN) / np.sqrt(HIDDEN)
    c = np.zeros(1)
    params = [w, b, v, c]
    m = [np.zeros_like(p) for p in params]
    r = [np.zeros_like(p) for p in params]
    for step in range(1, EPOCHS + 1):
        h = np.tanh(x @ w + b)
        prob = 1 / (1 + np.exp(-(h @ v + c)))
        err = (prob - y) / len(y)
        grad = np.outer(err, v) * (1 - h*h)
        grads = [x.T @ grad, grad.sum(0), h.T @ err, err.sum()]
        for i, p in enumerate(params):
            m[i] = 0.9*m[i] + 0.1*grads[i]
            r[i] = 0.999*r[i] + 0.001*grads[i]**2
            p -= 0.02 * (m[i] / (1 - 0.9**step)) / (np.sqrt(r[i] / (1 - 0.999**step)) + 1e-8)

    if checkpoint is not None:
        checkpoint.update({name: a.tolist() for name, a in
                           zip(('center', 'scale', 'W', 'b', 'v', 'c'),
                               (center, scale, w, b, v, c), strict=True)})

    def predict(features):
        return np.tanh((features - center) / scale @ w + b) @ v + c >= 0

    return predict


def signed_counts(s):
    """Strong heuristic. Pool paths and assume every signed count must match."""
    c = dict(zip(STATIC + STATE, s['x'].T, strict=True))
    return (s['reach'] & (c['active_on_required_positive'] == c['required_keys'])
            & (c['active_on_blocker_negative'] == c['blocker_keys'])
            & (c['active_on_required_negative'] == 0) & (c['active_on_blocker_positive'] == 0))


def scores(delta, pred):
    changed = delta != 0
    tp, tn = int(sum(pred & changed)), int(sum(~pred & ~changed))
    fp, fn = int(sum(pred & ~changed)), int(sum(~pred & changed))
    return dict(tp=tp, tn=tn, fp=fp, fn=fn, errors=fp+fn,
                missed_gains=int(sum((delta > 0) & ~pred)),
                missed_losses=int(sum((delta < 0) & ~pred)),
                accuracy=round((tp+tn) / len(pred), 6),
                f1_change=round(2*tp / (2*tp+fp+fn), 6) if 2*tp+fp+fn else None)


def run():
    ds = data()
    x, y = ds['train']['x'], ds['train']['delta'] != 0
    trained = fit(x, y)
    ablated = fit(x[:, :len(STATIC)], y)
    train_rows = set(map(tuple, x))
    # Post hoc sensitivity analysis. Only the training partition determines
    # the mask. A constant column could extrapolate via untrained weights.
    used = np.ptp(x, axis=0) > 0
    static = used & (np.arange(len(used)) < len(STATIC))
    varied = fit(x[:, used], y)
    varied_static = fit(x[:, static], y)
    result = {}
    for split, s in ds.items():
        features, delta = s['x'], s['delta']
        predictions = dict(majority=np.full(len(delta), y.mean() >= 0.5),
                           reachable=s['reach'], reachable_no_prior=s['intact'],
                           mlp_static=ablated(features[:, :len(STATIC)]),
                           mlp=trained(features))
        post_hoc = dict(pooled_signed_counts=signed_counts(s),
                        mlp_drop_constant=varied(features[:, used]),
                        mlp_static_drop_constant=varied_static(features[:, static]))
        rows = list(map(tuple, features))
        novel = np.array([row not in train_rows for row in rows])
        # Post-hoc diagnostic only. Identical features with opposite answers force
        # at least the smaller class count of errors for each conflicting vector.
        overlap = (Counter(row for row, d in zip(rows, delta) if d != 0)
                   & Counter(row for row, d in zip(rows, delta) if d == 0))
        stats = dict(source_families=len(s['sources']), rows=len(delta),
                     unchanged=int(sum(delta == 0)), lost_pass=int(sum(delta < 0)),
                     gained_pass=int(sum(delta > 0)), distinct_vectors=len(set(rows)),
                     conflicting_vectors=len(overlap), min_errors_for_vectors=sum(overlap.values()),
                     scores={k: scores(delta, v) for k, v in predictions.items()},
                     post_hoc={k: scores(delta, v) for k, v in post_hoc.items()})
        if split != 'train':
            stats.update(shared_source_texts_with_train=len(ds['train']['sources'] & s['sources']),
                         rows_matching_train_vectors=int(sum(~novel)),
                         novel_rows=int(sum(novel)),
                         mlp_novel=scores(delta[novel], predictions['mlp'][novel]) if novel.any() else None)
        if split == 'heldout':
            stats['mlp_by_case'] = {}
            for name in SPLITS[split]:
                group = s['case'] == name
                stats['mlp_by_case'][name] = scores(delta[group], predictions['mlp'][group])
        result[split] = stats
    return dict(schema='nabt.witness-revision-probe.v1', authority='NONE',
                target='PASS membership changes after one active witness withdrawal',
                domain='Installed authored graphs, zero or one prior withdrawal, all goals',
                limitations=['Dependent rows within source families', 'No free-text input',
                             'Path alternatives pooled', 'No action or empirical causal inference'],
                split=SPLITS, static_features=STATIC, additional_features=STATE,
                post_hoc_dropped_constant=[k for k, flag in zip(STATIC + STATE, used) if not flag],
                overlap='Full integer input vector, before scaling, against training',
                collision='Both binary labels for a vector within one split',
                min_errors='Sum of minority label counts per vector within one split',
                training=dict(seed=SEED, hidden=HIDDEN, epochs=EPOCHS, threshold=0.5,
                              optimizer='full-batch Adam', learning_rate=0.02), results=result)


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True, allow_nan=False))
