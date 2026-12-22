"""Audit the project governance corpus and evaluate learned proposals by group CV."""
from __future__ import annotations

import csv
import json
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any

from learning import ALLOWED_STATUSES, BLOCKED_STATUSES, MultinomialNaiveBayes, gate_label
from neural_learning import benchmark_mlp
from assembly import SLGEAssembly
from process_runtime import Scope

BASE = Path(__file__).resolve().parent


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def _f1(y_true: list[str], y_pred: list[str], label: str) -> float:
    tp = sum(a == label and b == label for a, b in zip(y_true, y_pred))
    fp = sum(a != label and b == label for a, b in zip(y_true, y_pred))
    fn = sum(a == label and b != label for a, b in zip(y_true, y_pred))
    if 2 * tp + fp + fn == 0:
        return 0.0
    return 2 * tp / (2 * tp + fp + fn)


def benchmark() -> dict[str, Any]:
    transitions = [r for r in read_csv(BASE / "governance/transition_tests.csv") if r.get("transition_id")]
    sources = [r for r in read_csv(BASE / "governance/source_coverage.csv")
               if any((v or "").strip() for v in r.values())]
    statuses = Counter(r["expected_status"] for r in transitions)
    groups: dict[str, list[dict[str, str]]] = {}
    for row in transitions:
        groups.setdefault(row["transition_id"], []).append(row)

    y_true = [gate_label(r["expected_status"]) for r in transitions]
    y_pred_raw: list[str] = [""] * len(transitions)
    y_pred_selective: list[str] = [""] * len(transitions)
    confidences: list[float] = [0.0] * len(transitions)
    for group, held_out in groups.items():
        train = [r for r in transitions if r["transition_id"] != group]
        model = MultinomialNaiveBayes().fit(train)
        for row in held_out:
            index = transitions.index(row)
            raw = model.predict(row, abstain_below=0.0)
            selective = model.predict(row, abstain_below=0.55)
            y_pred_raw[index] = raw.label
            y_pred_selective[index] = selective.label
            confidences[index] = selective.confidence
    raw_accuracy = sum(a == b for a, b in zip(y_true, y_pred_raw)) / max(len(y_true), 1)
    raw_macro_f1 = sum(_f1(y_true, y_pred_raw, label)
                       for label in ("ALLOW_PROPOSAL", "BLOCK_PROPOSAL")) / 2
    selected = [(truth, pred) for truth, pred in zip(y_true, y_pred_selective) if pred != "ABSTAIN"]
    selective_accuracy = sum(a == b for a, b in selected) / max(len(selected), 1)
    selective_coverage = len(selected) / max(len(transitions), 1)
    majority_correct = 0
    for group, held_out in groups.items():
        train = [r for r in transitions if r["transition_id"] != group]
        counts = Counter(gate_label(r["expected_status"]) for r in train)
        majority = sorted(counts, key=lambda k: (counts[k], k), reverse=True)[0]
        majority_correct += sum(gate_label(r["expected_status"]) == majority for r in held_out)
    majority_accuracy = majority_correct / max(len(transitions), 1)
    linked_fields = ["source_refs", "lean_test_id", "python_test_id", "bridge_test_id"]
    linked = {field: sum(bool((r.get(field) or "").strip()) for r in transitions)
              for field in linked_fields}
    valid_polarity = sum(
        (r["polarity"] == "positive" and r["expected_status"] in ALLOWED_STATUSES) or
        (r["polarity"] == "negative" and r["expected_status"] in BLOCKED_STATUSES)
        for r in transitions
    )
    example_source = (BASE / "example.slge").read_text(encoding="utf-8")
    assembly = SLGEAssembly(Scope("benchmark", "local-fixture", "actual", "v0.3"))
    run_times_ms = []
    assembled = None
    for _ in range(50):
        started = time.perf_counter()
        assembled = assembly.compile_and_run(example_source, {"x": 3, "y": 4})
        run_times_ms.append((time.perf_counter() - started) * 1000)
    ordered_times = sorted(run_times_ms)
    p95_index = max(0, int(0.95 * len(ordered_times)) - 1)
    assembly_smoke = {
        "source": "example.slge",
        "inputs": {"x": 3, "y": 4},
        "expected_and_observed_result": assembled.result,
        "graph_nodes": len(assembled.graph["nodes"]),
        "control_trace": assembled.control_trace,
        "timed_runs": len(run_times_ms),
        "median_ms": statistics.median(run_times_ms),
        "p95_ms": ordered_times[p95_index],
    }
    return {
        "benchmark_version": "0.2",
        "corpus": "SLGE v0.2 governance transition fixtures",
        "corpus_warning": "These are design fixtures, not an Arabic semantic or causal gold corpus.",
        "assembled_runtime_smoke": assembly_smoke,
        "n_transition_cases": len(transitions),
        "n_transition_families": len(groups),
        "polarity_counts": dict(Counter(r["polarity"] for r in transitions)),
        "expected_status_counts": dict(statuses),
        "polarity_status_consistency": {"correct": valid_polarity, "total": len(transitions)},
        "source_coverage_rows_nonempty": len(sources),
        "source_coverage_mapped_rule_ids": sum(bool((r.get("rule_id") or "").strip()) for r in sources),
        "transition_linkage": {"linked": linked, "total": len(transitions)},
        "learning_task": "predict ALLOW_PROPOSAL vs BLOCK_PROPOSAL from fixture and invariant text",
        "split": "leave-one-transition-family-out; transition id, stage, polarity and expected label excluded from features",
        "learned_proposer": {
            "raw_accuracy": raw_accuracy, "raw_macro_f1": raw_macro_f1,
            "selective_accuracy": selective_accuracy, "selective_coverage": selective_coverage,
            "abstention_threshold": 0.55,
            "raw_predictions": y_pred_raw, "selective_predictions": y_pred_selective,
            "confidence": confidences, "targets": y_true,
        },
        "neural_proposer": benchmark_mlp(transitions),
        "majority_baseline": {"accuracy": majority_accuracy},
        "license_boundary": "Predictions are PROPOSED only; deterministic LicenseVector gates authorize separately.",
    }


def main() -> None:
    report = benchmark()
    output = BASE / "reports/assembly_measurement_v0.3.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"report: {output}")


if __name__ == "__main__":
    main()
