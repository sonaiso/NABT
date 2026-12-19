"""Small neural proposal experiment; never a license or execution authority."""
from __future__ import annotations

import warnings
from typing import Any

from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline

from learning import gate_label


def _text(row: dict[str, str]) -> str:
    # Same non-leaking feature boundary as the NB baseline.
    return (row.get("input_fixture", "") + " " + row.get("expected_invariant", "")).replace("_", " ")


def benchmark_mlp(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Leave one transition family out; fixed seed, no label-derived features."""
    families = sorted({r["transition_id"] for r in rows})
    truth: list[str] = []
    predicted: list[str] = []
    folds = []
    for family in families:
        train = [r for r in rows if r["transition_id"] != family]
        held = [r for r in rows if r["transition_id"] == family]
        model = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True),
            MLPClassifier(hidden_layer_sizes=(8,), activation="relu", solver="lbfgs",
                          alpha=1.0, max_iter=250, random_state=42),
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            model.fit([_text(r) for r in train], [gate_label(r["expected_status"]) for r in train])
        fold_truth = [gate_label(r["expected_status"]) for r in held]
        fold_pred = [str(x) for x in model.predict([_text(r) for r in held])]
        truth.extend(fold_truth)
        predicted.extend(fold_pred)
        folds.append({"held_out_family": family, "targets": fold_truth, "predictions": fold_pred})
    labels = ("ALLOW_PROPOSAL", "BLOCK_PROPOSAL")
    scores = {}
    for label in labels:
        tp = sum(a == label and b == label for a, b in zip(truth, predicted))
        fp = sum(a != label and b == label for a, b in zip(truth, predicted))
        fn = sum(a == label and b != label for a, b in zip(truth, predicted))
        scores[label] = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    accuracy = sum(a == b for a, b in zip(truth, predicted)) / max(len(truth), 1)
    return {
        "model": "scikit-learn MLPClassifier(hidden_layer_sizes=(8,))",
        "split": "leave-one-transition-family-out",
        "n_examples": len(rows),
        "n_families": len(families),
        "accuracy": accuracy,
        "macro_f1": sum(scores.values()) / 2,
        "predictions": predicted,
        "targets": truth,
        "folds": folds,
        "authority": "REVIEW_ONLY; cannot license, select, or execute",
        "promotion_status": "BLOCKED_INSUFFICIENT_DATA_OR_EVIDENCE",
    }
