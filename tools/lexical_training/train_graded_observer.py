"""Internal deterministic training and replay. No external answer or licensing authority."""
from collections import Counter
from itertools import product
from pathlib import Path

from nabt.alphabet import ALPHABET_ID, cell_id
from nabt.machine import Machine
from . import graded_observer as observer, outcome_model as ntl

SEED = "nabt-graded-v1/20261219"
EPOCHS = 8
REPORT = Path(__file__).resolve().parents[2] / "evidence/graded_count/learning.json"
# Frozen design, before owner labelling. Only weak carriers are shared.
PARTITIONS = {
    "train": {"letters": "بتكمدفس", "prefixes": [[], [1]]},
    "holdout": {"letters": "جنحقصرلع", "prefixes": [[0, 3, 1], [2, 0, 3, 2]]},
}


def digest(obj):
    return ntl.digest_bytes(ntl.serialize(obj))


def samples(split):
    """Enumerate a finite synthetic contrast matrix without filtering by answers."""
    spec = PARTITIONS[split]
    letters = spec["letters"]
    words = set()
    for prefix, n, shift in product(spec["prefixes"], (3, 4), range(3)):
        start = [cell_id(letters[i], m) for i, m in enumerate(prefix)]
        for bits in product((0, 1), repeat=n):
            for weak in ("", "ا", "و", "ي"):
                for pos in (range(n) if weak else (-1,)):
                    tail = [cell_id(weak if i == pos else letters[(shift + i + 4) % len(letters)],
                                    3 if bit else (shift + i) % 3) for i, bit in enumerate(bits)]
                    words.add(tuple(start + tail))
    return sorted(words)


def partition():
    train, holdout = (samples(k) for k in ("train", "holdout"))
    if (set(train) & set(holdout) or set(map(len, train)) & set(map(len, holdout))
            or set(PARTITIONS["train"]["letters"]) & set(PARTITIONS["holdout"]["letters"])):
        raise ValueError("Overlapping evaluation groups")
    return train, holdout


def labels(words):
    owners = [Machine(m) for m in observer.MODES]
    return [tuple(owner.analyse(word).licensed for owner in owners) for word in words]


def fit(words, gold):
    """Task-local integer perceptron. Freeze each baseline before fitting its residual."""
    rows = [observer.features(word) for word in words]
    order = [sorted(range(len(words)), key=lambda i: ntl.digest_bytes(
        f"{SEED}/{epoch}/".encode() + bytes(words[i]))) for epoch in range(EPOCHS)]
    heads, updates = {}, {}
    for column, mode in enumerate(observer.MODES):
        head = {"base": [0] * len(rows[0][0]), "residual": [0] * len(rows[0][1])}
        updates[mode] = {}
        for part, name in enumerate(("base", "residual")):
            errors = []
            for indices in order:
                mistakes = 0
                for i in indices:
                    error = int(gold[i][column]) - int(observer.score(head, *rows[i]) > 0)
                    if error:
                        mistakes += 1
                        for j, value in enumerate(rows[i][part]):
                            head[name][j] += error * value
                errors.append(mistakes)
            updates[mode][name] = errors
        heads[mode] = head
    return {"schema": observer.SCHEMA, "alphabet_id": ALPHABET_ID, "features": observer.FEATURES,
            "authority": "NONE", "release_policy": "REVIEW_ONLY", "seed": SEED, "epochs": EPOCHS,
            "train_sha256": digest(list(zip(words, gold))), "heads": heads}, updates


def protected():
    """Rerun installed NTL predictions on original transfer documents and frozen keys."""
    import json
    from tools.grammar_catalog.interpretation_chains import parse
    from .train_outcome_v2 import annotated_answer

    weights = ntl.load()
    raw = (ntl.DATA / "transfer.json").read_bytes()
    transfer = json.loads(raw)
    records, correct = [], 0
    for case in transfer["cases"]:
        problem = {k: case[k] for k in ("axis", "unit", "days")}
        problem["text"] = transfer["documents"][case["doc"]]
        status, _, rows = parse(problem["text"])
        if status != "PARSED":
            raise ValueError("Protected document could not be read")
        result = ntl.predict(weights, case["skill"], problem, rows)
        records.append([case["id"], result])
        correct += int(result == annotated_answer(case, problem, rows))
    return {"model_sha256": ntl.digest_bytes((ntl.DATA / "model.json").read_bytes()),
            "transfer_sha256": ntl.digest_bytes(raw), "predictions_sha256": digest(records),
            "count": len(records), "correct": correct}


def evaluate(words, predictions):
    answers = labels(words)
    def accuracy(p):
        return {"both_correct": sum(a == b for a, b in zip(answers, p, strict=True)),
                **{mode: {"correct": sum(a[j] == b[j] for a, b in zip(answers, p, strict=True)),
                           "false_positive": sum(not a[j] and b[j] for a, b in zip(answers, p, strict=True)),
                           "false_negative": sum(a[j] and not b[j] for a, b in zip(answers, p, strict=True))}
                   for j, mode in enumerate(observer.MODES)}}
    full = predictions["ordered"]
    errors = [{"cells": list(w), "owner": list(a), "prediction": list(b)}
              for w, a, b in zip(words, answers, full, strict=True) if a != b]
    comparisons = {}
    for name, reference in predictions.items():
        if name == "ordered":
            continue
        pairs = [(b == a, f == a) for a, b, f in zip(answers, reference, full, strict=True)]
        comparisons[name] = {"gained": pairs.count((False, True)), "lost": pairs.count((True, False)),
                             "both_right": pairs.count((True, True)), "both_wrong": pairs.count((False, False))}
    return {"count": len(words), "cells_sha256": digest(words), "labels_sha256": digest(answers),
            "joint_change_from": comparisons, "error_axes": list(observer.MODES),
            "lengths": dict(sorted(Counter(str(len(w)) for w in words).items())),
            "joint_counts_wasl_waqf": dict(sorted(Counter(f"{int(a)}{int(b)}" for a, b in answers).items())),
            "metrics": {name: accuracy(p) for name, p in predictions.items()},
            "ordered_errors": len(errors), "first_counterexamples": errors[:4]}


def train():
    before = protected()
    train_words, holdout = partition()
    gold = labels(train_words)
    majority = Counter(gold).most_common(1)[0][0]
    model, changes = fit(train_words, gold)
    # Freeze the checkpoint before evaluating any holdout labels.
    checkpoint = ntl.serialize(model)
    def propose(words):
        out = {"train_majority": [majority] * len(words), "unordered_plus_last": [], "ordered": []}
        for word in words:
            base, ordered = observer.features(word)
            heads = [model["heads"][m] for m in observer.MODES]
            out["unordered_plus_last"].append(tuple(ntl.dot(h["base"], base) > 0 for h in heads))
            out["ordered"].append(tuple(observer.score(h, base, ordered) > 0 for h in heads))
        return out
    predictions = propose(holdout)
    prediction_digest = digest(predictions)
    nonzero = {mode: {key: sum(v != 0 for v in weights) for key, weights in head.items()}
               for mode, head in model["heads"].items()}
    report = {"schema": "nabt.graded-observer-evaluation.v1", "authority": "NONE",
              "nonzero_from_zero_initialization": nonzero,
              "protocol": "ordered residual on frozen train-only unordered+last perceptron",
              "transfer_limit": "Only two holdout prefix families and shared weak carriers. Correlated suffix variants.",
              "model_sha256": ntl.digest_bytes(checkpoint), "seed": SEED, "epochs": EPOCHS,
              "owner_law_sha256": Machine("wasl").table_sha256,
              "scope": "SYNTHETIC_FIXED_STRUCTURAL_SPLIT_NOT_NATURAL_ARABIC_OR_BLIND_CERTIFICATION",
              "partitions": PARTITIONS, "shared_weak_carriers": "اوي", "updates": changes,
              "holdout_predictions_sha256": prediction_digest,
              "train": evaluate(train_words, propose(train_words)), "holdout": evaluate(holdout, predictions)}
    after = protected()
    if before != after:
        raise ValueError("Frozen NTL predictions changed")
    report["ntl_v2_preservation"] = {"before": before, "after": after, "changed": 0,
                                     "scope": "ISOLATED_TASK_NO_SHARED_WEIGHT_UPDATE"}
    return checkpoint, ntl.serialize(report)


if __name__ == "__main__":
    raw_model, raw_report = train()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    observer.MODEL.write_bytes(raw_model)
    REPORT.write_bytes(raw_report)
    print(ntl.digest_bytes(raw_model))
