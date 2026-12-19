"""Frozen post-training distribution check without normalization or spelling repair."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from nabt.alphabet import parse_word
from nabt.errors import NabtError
from nabt.machine import Machine
from tools.lexical_training import graded_observer as probe
from tools.lexical_training import train_graded_observer as training

SOURCE = "tools/grammar_catalog/data/ayat_al_dayn/source.txt"
AUTHORED = "evidence/shared_cell_reading_v1/test.json"
ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "evidence/graded_count/transfer.json"


def read(path, digest):
    p = ROOT / path
    data = p.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected source version for {p}")
    return data.decode("utf-8")


def evaluate(words, train, held, majority):
    machines = [Machine(m) for m in probe.MODES]
    unsupported, overlap, held_overlap, usable, errors = Counter(), [], [], [], []
    for number, word in enumerate(words, 1):
        try:
            cells = parse_word(word)
        except NabtError as e:
            unsupported[(e.status, e.code)] += 1
            continue
        if cells in train:
            overlap.append(number)
            continue
        if cells in held:
            held_overlap.append(number)
            continue
        result = probe.predict(cells)
        if result['model_sha256'] != probe.MODEL_SHA256 or result['status'] != 'PROPOSED':
            raise ValueError("Prediction is not from the frozen observer")
        pred = tuple(result["predictions"][m] for m in probe.MODES)
        truth = tuple(machine.analyse(cells).licensed for machine in machines)
        usable.append((cells, truth, pred))
        if pred != truth:
            errors.append({"token": number, "gold": truth, "proposed": pred})

    def stats(rows):
        labels = Counter(a for _, a, _ in rows)
        return {"n": len(rows), "joint_correct": sum(a == b for _, a, b in rows),
                "train_majority_correct": labels[majority],
                "always_accept_both_correct": labels[(True, True)],
                "sample_majority_oracle_only": max(labels.values(), default=0),
                "label_count_wasl_waqf": dict(sorted((f"{int(k[0])}{int(k[1])}", n) for k, n in labels.items())),
                **{mode: {"false_accept": sum(not a[i] and b[i] for _, a, b in rows),
                          "false_reject": sum(a[i] and not b[i] for _, a, b in rows)}
                   for i, mode in enumerate(probe.MODES)}}

    return {"total": len(words), "strict_unreadable": sum(unsupported.values()),
            "skipped": {f"{status}/{code}": n for (status, code), n in sorted(unsupported.items())},
            "train_overlap": overlap, "synthetic_holdout_overlap": held_overlap,
            "scored": stats(usable), "unique": stats(list(set(usable))),
            "lengths_3_to_8": stats([r for r in usable if 3 <= len(r[0]) <= 8]),
            "error_positions_1_based": errors}


def replay():
    ayat = read(SOURCE, "ab7f79ca76a47f5595ecda2cf167b9d07706af62059d9db67166c9424ad3aa1e")
    extra = read(AUTHORED, "6e4e5a4927c5cabaf578970e6e620cf8df8aa79d9eb6409ab8f47b0d71dcb358")
    train, held = training.partition()
    majority = Counter(training.labels(train)).most_common(1)[0][0]
    return training.ntl.serialize({
        "model_sha256": probe.MODEL_SHA256, "train_majority_wasl_waqf": majority,
        "scope": "SOURCE_FIXTURES_VS_SHAPE_OWNER_ONLY",
        "q2_282": evaluate(ayat.split(), set(train), set(held), majority),
        "authored_test": evaluate([r["text"] for r in json.loads(extra)], set(train), set(held), majority)})


if __name__ == "__main__":
    REPORT.write_bytes(replay())
