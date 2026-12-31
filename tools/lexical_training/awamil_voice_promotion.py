"""A fixed, scoped parameter refresh of the installed voice proposal head.

This gate compares every retained case, reloads plain JSON weights, and
recomputes results. A report's status field cannot authorize promotion.
Authored fixture scores are not population calibration or external truth.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from hashlib import sha256
import json
import math
from pathlib import Path

from tools.grammar_catalog.operations import ROOT, exact_terms
from . import awamil_voice as net
from .train_awamil_occurrence import rows, fingerprint

DIRECTORY = ROOT / "evidence/awamil_voice_promotion_v0_6"
PROTOCOL_SHA = "8abeca4280033bff936b2cab4114653b46f97b14186c1f9c30c5aa6370615321"
HELDOUT_SHA = "dca6c7b4351d89ed687ecc75bd739c920201cc510751a9ed8c91bd85f5c254c6"
PARENT_SHA = "c19312d9c43783d60932a225fdc5930f16e4e1154ecefe05ec0bbdaedac4e706"
TRAIN_SHA = "3a6e85bfea480b80f8198c905f846aece1ad1839f671e034624155fda6b52e7a"
TOLERANCE = 1e-12
FIELDS = ("voice", "polarity", "patient_surface")


def wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fixed(path, expected):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Pinned promotion input changed: " + str(path))
    return json.loads(raw)


def inputs():
    policy = fixed(DIRECTORY / "protocol.json", PROTOCOL_SHA)
    holdout = fixed(DIRECTORY / "heldout.json", HELDOUT_SHA)
    parent = fixed(ROOT / policy["parent_path"], PARENT_SHA)
    train = [r for r in rows("train") if r["relation"].startswith("event_")]
    if len(train) != 40 or fingerprint(train) != TRAIN_SHA:
        raise ValueError("Training partition changed")
    if len(holdout["cases"]) != 24 or len(holdout["outside_frame"]) != 8:
        raise ValueError("Incomplete frozen transfer set")
    seen = {r["text"] for r in train}
    if seen.intersection(r["text"] for r in holdout["cases"]):
        raise ValueError("Training text in transfer set")
    return policy, parent, train, holdout


def parameters(weights):
    result = []
    for key, shape in (("voice", (7,)), ("scope", (3,)), ("patient", (2, 4))):
        value = weights[key]
        if type(value) is not list or len(value) != shape[0]:
            raise ValueError("Wrong weight shape")
        if len(shape) == 2:
            if any(type(r) is not list or len(r) != shape[1] for r in value):
                raise ValueError("Wrong weight shape")
            value = [x for row in value for x in row]
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
            raise ValueError("Invalid numeric parameter")
        result.extend(float(x) for x in value)
    return result


def fit():
    """Warm start once from the parent; no test or development selection."""
    import numpy as np
    policy, parent, obs, _ = inputs()
    feats = [net.evidence(r["text"]) for r in obs]
    voices = np.array([f[0] for f in feats], dtype=np.float64)
    scopes = np.array([f[1] for f in feats], dtype=np.float64)
    target_v = np.array(["passive" in r["relation"] for r in obs], dtype=np.float64)
    target_s = np.array([r["relation"].endswith("deny") for r in obs], dtype=np.float64)
    v = np.array(parent["voice"], dtype=np.float64)
    s = np.array(parent["scope"], dtype=np.float64)
    lr = policy["learning_rate"]
    for _ in range(policy["voice_scope_iterations"]):
        v -= lr * voices.T @ (1 / (1 + np.exp(-voices @ v)) - target_v) / len(obs)
        s -= lr * scopes.T @ (1 / (1 + np.exp(-scopes @ s)) - target_s) / len(obs)
    query = np.stack((np.ones(len(obs)), 1 / (1 + np.exp(-voices @ v))), axis=1)
    keys = np.zeros((len(obs), 2, 4))
    valid = np.zeros((len(obs), 2), dtype=bool)
    ys = []
    for i, (row, (_, _, k, terms)) in enumerate(zip(obs, feats, strict=True)):
        keys[i, :len(k)] = k
        valid[i, :len(k)] = True
        target = exact_terms(row["text"])[row["dependent"] - 1]["utf8_span"]
        ys.append(next(j for j, term in enumerate(terms) if term["utf8_span"] == target))
    patient = np.array(parent["patient"], dtype=np.float64)
    for _ in range(policy["patient_iterations"]):
        scores = np.einsum("bi,ij,bkj->bk", query, patient, keys)
        scores[~valid] = -1e6
        prob = np.exp(scores - scores.max(axis=1, keepdims=True))
        prob /= prob.sum(axis=1, keepdims=True)
        prob[np.arange(len(obs)), ys] -= 1
        patient -= lr * np.einsum("bi,bk,bkj->ij", query, prob, keys) / len(obs)
    candidate = deepcopy(parent)
    candidate.update(voice=v.tolist(), scope=s.tolist(), patient=patient.tolist())
    candidate["promotion"] = {"protocol_sha256": PROTOCOL_SHA, "parent_sha256": PARENT_SHA,
                              "training_sha256": TRAIN_SHA, "authority": "NONE"}
    return candidate


def signature(text):
    value = net.evidence(text)
    return wire(value[:3]) if value is not None else None


def probabilities(text, weights):
    value = net.evidence(text)
    if value is None:
        raise ValueError("Positive fixture is outside the written frame")
    voice, scope, keys, terms = value
    p_voice = net.sigmoid(net.dot(weights["voice"], voice))
    p_deny = net.sigmoid(net.dot(weights["scope"], scope))
    query = [1.0, p_voice]
    scores = [net.dot(query, [net.dot(row, key) for row in weights["patient"]]) for key in keys]
    scaled = [math.exp(x - max(scores)) for x in scores]
    total = sum(scaled)
    return p_voice, p_deny, [x / total for x in scaled], terms


def evaluate(weights, cases, train_signatures):
    records = []
    for row in cases:
        prediction = net.infer(row["text"], weights)
        v, s, ps, terms = probabilities(row["text"], weights)
        truth = {"voice": row["voice"], "polarity": row["polarity"], "patient_surface": row["patient"]}
        correct = {k: prediction.get(k) == truth[k] for k in FIELDS}
        targets = [int(t["surface"] == row["patient"]) for t in terms]
        if sum(targets) != 1:
            raise ValueError("Patient fixture must identify exactly one occurrence")
        brier = ((v - int(row["voice"] == "passive")) ** 2 +
                 (s - int(row["polarity"] == "deny")) ** 2 +
                 sum((p - y) ** 2 for p, y in zip(ps, targets, strict=True))) / 3
        records.append({"id": row.get("id", row["text"]), "text": row["text"],
                        "correct": correct, "joint": all(correct.values()), "brier": brier,
                        "training_feature_signature_seen": signature(row["text"]) in train_signatures,
                        "prediction": prediction})
    strata = {}
    for label, seen in (("seen_signature", True), ("unseen_signature", False)):
        subset = [r for r in records if r["training_feature_signature_seen"] is seen]
        strata[label] = {"n": len(subset), "joint": sum(r["joint"] for r in subset),
                        "mean_brier": sum(r["brier"] for r in subset) / len(subset) if subset else None}
    return {"n": len(records), "joint": sum(r["joint"] for r in records),
            "mean_brier": sum(r["brier"] for r in records) / len(records),
            "strata": strata, "cases": records}


def verify(candidate_path):
    policy, parent, train, holdout = inputs()
    raw = Path(candidate_path).read_bytes()
    if len(raw) > 32768:
        raise ValueError("Candidate exceeds resource contract")
    candidate = json.loads(raw)
    before, after = parameters(parent), parameters(candidate)
    expected_meta = {"protocol_sha256": PROTOCOL_SHA, "parent_sha256": PARENT_SHA,
                     "training_sha256": TRAIN_SHA, "authority": "NONE"}
    if candidate.get("promotion") != expected_meta:
        raise ValueError("Candidate is not bound to this fixed promotion protocol")
    if candidate.get("schema") != parent["schema"] or candidate.get("training_sha256") != TRAIN_SHA:
        raise ValueError("Candidate identity mismatch")
    reproduced_artifact = fit()
    inherited_keys = set(parent) - {"voice", "scope", "patient"}
    if set(candidate) != set(reproduced_artifact) or any(candidate[k] != parent[k] for k in inherited_keys):
        raise ValueError("Candidate metadata differs from its fixed parent")
    reproduced = parameters(reproduced_artifact)
    max_difference = max(abs(a - b) for a, b in zip(after, reproduced, strict=True))
    historic = fixed(ROOT / "evidence/awamil_occurrence_v1/contrast.json",
                     "e9e3c033643587ded4e6677dba2878cc7fa13a5407b191325d8028f1f12cdf0a")["heldout"]
    transfer_raw = (ROOT / "evidence/awamil_occurrence_v1/voice_transfer.tsv").read_bytes()
    if sha256(transfer_raw).hexdigest() != "790b889152aa6fc14f8007aada1b2f32c2d957444036fc6de39e9064df05c642":
        raise ValueError("Published regression inventory changed")
    historic = historic + list(csv.DictReader(transfer_raw.decode().splitlines(), delimiter="\t"))
    if len(historic) != 10:
        raise ValueError("Incomplete published regression inventory")
    sets = {"published_regression": historic, "frozen_authored_transfer": holdout["cases"]}
    seen = {signature(r["text"]) for r in train}
    measured = {}
    reasons = []
    all_predictions = []
    for name, cases in sets.items():
        baseline, current = evaluate(parent, cases, seen), evaluate(candidate, cases, seen)
        losses = [{"id": a["id"], "component": k} for a, b in zip(baseline["cases"], current["cases"], strict=True)
                  for k in FIELDS if a["correct"][k] and not b["correct"][k]]
        if losses:
            reasons.append(name + ":PARENT_CORRECT_COMPONENT_LOST")
        if current["mean_brier"] > baseline["mean_brier"] + TOLERANCE:
            reasons.append(name + ":BRIER_WORSENED")
        measured[name] = {"baseline": baseline, "candidate": current, "lost_components": losses}
        all_predictions.extend((r["text"], net.infer(r["text"], candidate)) for r in cases)
    transfer = measured["frozen_authored_transfer"]
    if not transfer["candidate"]["mean_brier"] < transfer["baseline"]["mean_brier"] - TOLERANCE:
        reasons.append("NO_STRICT_TRANSFER_FIXTURE_SCORE_IMPROVEMENT")
    controls = []
    for text in holdout["outside_frame"]:
        a, b = net.infer(text, parent), net.infer(text, candidate)
        ok = a == b and b == {"status": "OUTSIDE_WRITTEN_FRAME", "authority": "NONE"}
        controls.append({"text": text, "passed": ok, "baseline": a, "candidate": b})
        if not ok:
            reasons.append("OUTSIDE_FRAME_CHANGED")
    reloaded = json.loads(Path(candidate_path).read_bytes())
    reload_parity = all(net.infer(text, reloaded) == prediction for text, prediction in all_predictions)
    changed = sum(a != b for a, b in zip(before, after, strict=True))
    if not changed:
        reasons.append("NO_PARAMETER_UPDATE")
    if max_difference > TOLERANCE:
        reasons.append("TRAINING_UPDATE_NOT_REPRODUCED")
    if not reload_parity:
        reasons.append("RELOAD_MISMATCH")
    if any(p["authority"] != "NONE" for _, p in all_predictions):
        reasons.append("MODEL_GAINED_AUTHORITY")
    return {"schema": "nabt.awamil-voice-promotion.v0_6", "accepted": not reasons, "reasons": reasons,
            "acceptance_scope": "NUMERIC_QUALITY_GATE_ONLY_OWNER_REPLAY_REQUIRED_BEFORE_ACTIVATION",
            "deployment_admitted_by_this_report": False,
            "scope": policy["scope"], "parent_sha256": PARENT_SHA, "candidate_sha256": sha256(raw).hexdigest(),
            "protocol_sha256": PROTOCOL_SHA, "heldout_sha256": HELDOUT_SHA, "training_sha256": TRAIN_SHA,
            "training_examples": len(train), "training_unique_feature_signatures": len(seen),
            "training_iterations": policy["voice_scope_iterations"] + policy["patient_iterations"],
            "parameter_group_updates": 2 * policy["voice_scope_iterations"] + policy["patient_iterations"],
            "parameter_count": len(after), "changed_values": changed,
            "changed_over_tolerance": sum(abs(a-b) > TOLERANCE for a,b in zip(before,after,strict=True)),
            "weight_delta_l2": math.sqrt(sum((a-b)**2 for a,b in zip(before,after,strict=True))),
            "training_reproduction_max_abs_error": max_difference, "reload_exact": reload_parity,
            "sets": measured, "outside_frame": controls,
            "independent_population_calibration": False, "external_semantic_adjudication": False,
            "general_arabic_proved": False, "general_fde_neural_admission": False,
            "inference_authority": "NONE"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("train", "verify"))
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists():
        raise ValueError("Do not overwrite the first evaluation")
    if args.operation == "train":
        candidate = fit()
        args.candidate.parent.mkdir(parents=True, exist_ok=True)
        with args.candidate.open("x") as stream:
            stream.write(wire(candidate) + "\n")
    # The selected candidate bytes are written before the first heldout inference.
    report = verify(args.candidate)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("x") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(wire({k: report[k] for k in ("accepted", "reasons", "candidate_sha256", "changed_values", "weight_delta_l2")}))
    raise SystemExit(0 if report["accepted"] else 2)


if __name__ == "__main__":
    main()
