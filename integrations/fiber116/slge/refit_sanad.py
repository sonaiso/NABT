"""Reproduce the frozen Sanad116 three-way projection refit from a pinned cache.
No executable code or pickle is loaded from the archive. The holdout is opened by
evaluate only, after the selected model is serialized and its digest fixed.
"""

import io
import json
import sys
import zipfile
from hashlib import sha256
from pathlib import Path

import numpy as np
from tools.grammar_catalog import sanad116 as policy
from tools.grammar_catalog import sanad_allam as net

ARCHIVE = "2824128350c5f2ce67c771e72dd8b4808cb35120f237eae092e66e38dd866fa3"
TRAIN = "7ab111dcba0543b30c396d91c8b3cc43783ae2bcac45c80c959eeb2abea5f60d"
TEST = "2304a9aa5abfdacbbb12b4908c27ab0f9b4a5d6b8702424317a9a51bc5a61a90"
PREVIOUS = "c6c2e0be430fae52db4dcf11aed9929621e0e06cf009698226f13cb70d3c02c4"
SURFACE = "d58d4db76447af01c5263603c8e7d944fc31f1c4caa634bdc21e6dbe1be85d7a"
ADAPTER = "7c6d15c48d4e1fde24324a24573d9b67ad914aff82fb5e5f7af3ee8b66b02f32"
UNIT = 10**7


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def read(z, name, pin):
    b = z.read(name)
    require(sha256(b).hexdigest() == pin, name)
    return b


def save(p, data):
    p.write_text(
        json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def arrays(blob):
    with np.load(io.BytesIO(blob), allow_pickle=False) as data:
        return dict(data)


def inputs(z, train):
    items = json.loads(
        read(
            z,
            "R/" + ("train" if train else "blind") + "_tri.json",
            TRAIN if train else TEST,
        )
    )
    ts = [
        r["base"] + "، " + r[k] + "."
        for r in items
        for k in ("ok", "missing", "barred")
    ]
    if not train:
        ts += ts[::3] + [r["base"] + "." for r in items]
    a = arrays(z.read("tri_" + ("train" if train else "eval") + ".npz"))
    terms = [net.chars(t) for t in ts]
    require(
        list(a["keys"]) == [sha256(t.encode()).hexdigest() for t in ts], "text order"
    )
    require(
        np.array_equal(np.diff(a["words"]), [len(t) + 1 for t in terms]),
        "word boundaries",
    )
    require(
        len(a["x"]) == len(a["z"]) == a["words"][-1] and a["words"][0] == 0,
        "state alignment",
    )
    adapter = arrays(read(z, "trainwork/trained/model/adapted.npz", ADAPTER))
    _, ctx = net.forward(a["x"], net.fp(a["z"]), a["norm"], adapter)
    cpu = json.loads(read(z, "R/release/contrast.json", SURFACE))
    require(cpu["unit"] == UNIT and cpu["neural_multiplier"] == 1, "surface scale")
    h = ctx[-1]
    out = []
    s = []
    for i, (t, words) in enumerate(zip(ts, terms, strict=True)):
        feats = policy.sparse(t, words, net.encode)
        require(bool(feats) == (train or i < 120), "unexpected scope")
        if not feats:
            continue
        l, r = a["words"][i : i + 2]
        s.append(policy.logits(feats, cpu))
        out.append(policy.neural_features(np, h[l:r], policy.segment(t), words))
    return np.asarray(out), np.asarray(s), items


def scores(x, model):
    return np.rint((x @ model["W"] + model["B"]) * UNIT).astype(np.int64)


def pred(scores):
    return np.array(
        [int(row.argmax()) if (row == row.max()).sum() == 1 else 3 for row in scores]
    )


def metrics(p):
    gold = np.arange(len(p)) % 3
    conf = np.zeros((3, 4), int)
    np.add.at(conf, (gold, p), 1)
    return {
        "n": len(p),
        "correct": int((p == gold).sum()),
        "per_class": np.diag(conf).tolist(),
        "triples": int((p == gold).reshape(-1, 3).all(1).sum()),
        "confusion": conf.tolist(),
        "false_sufficient": int(conf[1:, 0].sum()),
        "blocked_as_sufficient": int(conf[2, 0]),
        "tie_defer": int(conf[:, 3].sum()),
    }


# Per-block RMS centering gives each of the four frozen representations equal
# starting scale. Compare emphasis on mean, onset, terminal word and EOS.
SCALES = [(1, 1, 1, 1), (2, 1, 1, 1), (1, 2, 1, 1), (1, 1, 2, 1), (1, 1, 1, 2)]


def normalized(x, train, scales):
    mu = x[train].mean(0)
    norm = np.sqrt(np.mean(np.sum((x[train] - mu).reshape(-1, 4, 4096) ** 2, 2), 0))
    require(np.all(norm > 0), "constant block")
    weights = np.repeat(scales / (norm * np.linalg.norm(scales)), 4096)
    return (x - mu) * weights, mu, weights


def contrast_root(n, gamma):
    p = np.ones((3, 3)) / 3
    return np.kron(np.eye(n // 3), p + np.sqrt(1 + 3 * gamma) * (np.eye(3) - p))


def solve_kernel(kernel, lam, gamma):
    n = len(kernel)
    d = contrast_root(n, gamma)
    return d.T @ np.linalg.solve(
        d @ kernel @ d.T + lam * np.eye(n), d @ np.eye(3)[np.arange(n) % 3]
    )


def key(m):
    return (
        m["correct"]
        + m["triples"]
        - m["false_sufficient"]
        - m["blocked_as_sufficient"],
        min(m["per_class"]),
        m["correct"],
        -m["false_sufficient"],
    )


def cv(x, families):
    folds = np.repeat(families % 5, 3)
    grid = {}
    for scales in SCALES:
        cache = []
        for k in range(5):
            tr = folds != k
            q, _, _ = normalized(x, tr, scales)
            cache.append((tr, q[tr] @ q[tr].T, q[~tr] @ q[tr].T))
        for lam in (0.03, 0.3, 3.0):
            for gamma in (0.0, 3.0, 9.0):
                p = np.zeros((len(x), 3))
                for tr, K, E in cache:
                    p[~tr] = E @ solve_kernel(K, lam, gamma)
                grid[(scales, lam, gamma)] = metrics(pred(p))
    best = max(grid, key=lambda v: key(grid[v]))
    return best, grid


def fit(x, settings):
    scales, lam, gamma = settings
    q, mu, weights = normalized(x, np.ones(len(x), bool), scales)
    W = (q.T @ solve_kernel(q @ q.T, lam, gamma)) * weights[:, None]
    return {"W": W, "B": -mu @ W}


def calibration(x, s, model):
    for a in (0.1, 0.2, 0.4, 0.8, 1.6):
        for b in (0.0, 0.0125, 0.025, 0.05, 0.10):
            params = {"W": a * model["W"], "B": a * model["B"] + [0, b, 0]}
            yield (a, b), metrics(pred(s + scores(x, params))), params


def train(z, dest):
    x, s, items = inputs(z, True)
    require(len(x) == 180 and x.shape[1] == 16384, "training size")
    tr = np.arange(len(x)) // 3 % 4 != 3
    ids = np.array([int(r["id"]) - 1 for i, r in enumerate(items) if i % 4 != 3])
    require(np.array_equal(np.bincount(ids), [3] * 15), "training family counts")
    old = arrays(read(z, "R/release/projection.npz", PREVIOUS))
    baseline = metrics(pred(s[~tr] + scores(x[~tr], old)))
    _, grid = cv(x[tr], ids)
    short = sorted(grid, key=lambda v: key(grid[v]), reverse=True)[:10]
    selected = None
    for k in short:
        model = fit(x[tr], k)
        for (a, b), m, params in calibration(x[~tr], s[~tr], model):
            if (
                m["false_sufficient"] > baseline["false_sufficient"]
                or m["blocked_as_sufficient"] > baseline["blocked_as_sufficient"]
                or m["correct"] < baseline["correct"]
                or m["triples"] < baseline["triples"]
            ):
                continue
            score = (
                m["correct"] + m["triples"],
                -m["false_sufficient"],
                -m["blocked_as_sufficient"],
                min(m["per_class"]),
                -b,
                key(grid[k]),
            )
            if selected is None or score > selected[0]:
                selected = score, k, a, b, m, params
    require(selected is not None, "validation guard")
    _, k, a, b, m, params = selected
    dest.mkdir(parents=True, exist_ok=False)
    model_path = dest / "projection.npz"
    np.savez(model_path, **params)
    seal = {
        "archive": ARCHIVE,
        "train": TRAIN,
        "holdout": TEST,
        "adapter": ADAPTER,
        "surface": SURFACE,
        "previous": PREVIOUS,
        "projection": sha256(model_path.read_bytes()).hexdigest(),
        "dev_before": baseline,
        "dev_after": m,
        "train_n": int(tr.sum()),
        "dev_n": int((~tr).sum()),
        "group_folds": 5,
        "candidates": len(grid),
        "family_cv": grid[k],
        "shortlist": len(short),
        "scales": k[0],
        "ridge": k[1],
        "gamma": k[2],
        "a": a,
        "incomplete_offset": b,
        "changed": sum(int(np.count_nonzero(params[n] != old[n])) for n in ("W", "B")),
    }
    olddev = pred(s[~tr] + scores(x[~tr], old))
    newdev = pred(s[~tr] + scores(x[~tr], params))
    seal["dev_guarded"] = metrics(guard(olddev, newdev))
    seal["guard_decided_after_historical_test"] = True
    save(dest / "selection.json", seal)
    print(json.dumps(seal))


FROZEN = "b832780dcf8c1ac2766315426c3ef68647820f99285b65b3466e9cf6c51f18cf"


def paired(old, new):
    gold = np.arange(len(old)) % 3
    a = old == gold
    b = new == gold
    change = (b.astype(int) - a.astype(int)).reshape(-1, 3).sum(1)
    ref = {0: 1}
    for delta in change.tolist():
        updated = {}
        for k, v in ref.items():
            for t in (k + delta, k - delta):
                updated[t] = updated.get(t, 0) + v
        ref = updated
    return {
        "gains": int((~a & b).sum()),
        "losses": int((a & ~b).sum()),
        "changed_predictions": int((old != new).sum()),
        "triads_better": int((change > 0).sum()),
        "triads_worse": int((change < 0).sum()),
        "paired_triad_randomization_p": sum(
            v for t, v in ref.items() if abs(t) >= abs(change.sum())
        )
        / (2 ** len(change)),
    }


def guard(incumbent, candidate):
    labels = (*policy.LABELS3, "DEFER_TIE")
    selected = np.array(
        [
            labels.index(policy.guarded_state(labels[a], labels[b]))
            for a, b in zip(incumbent, candidate, strict=True)
        ]
    )
    require(
        np.array_equal(selected == 0, (incumbent == 0) & (candidate == 0)),
        "guard invariant",
    )
    return selected


def evaluate(z, dest):
    model = (dest / "projection.npz").read_bytes()
    require(
        sha256(model).hexdigest() == FROZEN,
        "expected sealed projection before opening test",
    )
    new = arrays(model)
    old = arrays(read(z, "R/release/projection.npz", PREVIOUS))
    x, s, items = inputs(z, False)
    require(x.shape == (120, 16384), "test / replay / withdrawal sizes")
    known = json.loads(read(z, "R/train_tri.json", TRAIN))
    forms = lambda rows: {
        net.norm(r["base"] + "، " + r[k] + ".")
        for r in rows
        for k in ("ok", "missing", "barred")
    }
    require(not (forms(known) & forms(items)), "normalized overlap")
    require(
        not (
            {net.norm(r["base"]) for r in known} & {net.norm(r["base"]) for r in items}
        ),
        "claim overlap",
    )
    history = {
        net.norm(r["text"])
        for f in ["train", "dev", "veto_train", "veto_dev"]
        for r in json.loads(z.read("trainwork/data/" + f + ".json"))
    }
    require(not forms(items) & history, "prior overlap")
    prior = json.loads(z.read("R/results/predictions.json"))[:90]
    h1, h2 = scores(x, old), scores(x, new)
    first, second = pred(s + h1), pred(s + h2)
    require(
        [policy.LABELS3[i] for i in first[:90]] == [r["hybrid"] for r in prior],
        "historical parity",
    )
    require(
        np.array_equal(first[90:], first[:90:3])
        and np.array_equal(second[90:], second[:90:3]),
        "restoration",
    )
    require(all(policy.segment(r["base"] + ".") is None for r in items), "withdrawal")
    guarded = guard(first, second)
    require(np.array_equal(guarded[90:], guarded[:90:3]), "guarded restoration")
    out = {
        "projection": FROZEN,
        "parent": PREVIOUS,
        "n": 90,
        "groups": 30,
        "old_train_dev_overlap": 0,
        "base_overlap": 0,
        "labels": list(policy.LABELS3),
        "extra_column": "DEFER",
        "surface": metrics(pred(s[:90])),
        "deep_old": metrics(pred(h1[:90])),
        "deep_new": metrics(pred(h2[:90])),
        "paired": paired(first[:90], second[:90]),
        "dropped_out_of_scope": len(items),
        "restored_predictions": len(items),
        "guard_decided_after_historical_test": True,
        "guard_activations": int((guarded[:90] != second[:90]).sum()),
        "guarded_paired": paired(first[:90], guarded[:90]),
    }
    for key, p in [
        ("old", first[:90]),
        ("new", second[:90]),
        ("guarded", guarded[:90]),
    ]:
        stats = metrics(p)
        stats["correct_and_topic"] = sum(
            bool(r["exact_topic"]) and int(v) == i % 3
            for i, (r, v) in enumerate(zip(prior, p, strict=True))
        )
        stats["by_kind"] = {
            kind: metrics(p[np.repeat([r["kind"] == kind for r in items], 3)])
            for kind in ["condition", "blocker"]
        }
        out[key] = stats
    out["predictions"] = [
        {
            "group": i // 3,
            "truth": i % 3,
            "old": int(a),
            "new": int(b),
            "guarded": int(guarded[i]),
        }
        for i, (a, b) in enumerate(zip(first[:90], second[:90], strict=True))
    ]
    import csv

    with (dest / "predictions.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=("group", "truth", "old", "new", "guarded"),
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(out.pop("predictions"))
    save(dest / "evaluation.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "predictions"}))


if __name__ == "__main__":
    mode, path, dest = sys.argv[1:]
    with Path(path).open("rb") as f:
        from hashlib import file_digest

        require(file_digest(f, "sha256").hexdigest() == ARCHIVE, "unrecognized archive")
    with zipfile.ZipFile(path) as z:
        {"train": train, "evaluate": evaluate}[mode](z, Path(dest))
