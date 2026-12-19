"""Graded A116 proposals. No state, acceptance flag, trace or legal class is an input."""
import json
from pathlib import Path

from nabt.alphabet import ALPHABET_ID, cell_parts, validate_cells
from .outcome_model import digest_bytes, dot

MODEL = Path(__file__).with_name("data") / "graded_observer_v1.json"
MODEL_SHA256 = "b27c89f006e13065fcbde1db8156d2ef57130bd00f2f2aa21c1f6e1b27360c41"
MODES = ("wasl", "waqf")
SCHEMA = "nabt.graded-observer.v1"
FEATURES = "a116.mark-order-and-carrier.v1"


def features(cells):
    """Binary unordered controls and local ordered windows, never machine states."""
    pairs = [cell_parts(c) for c in cells]
    marks = [m for _, m in pairs]
    weak = "اوي"
    base = [1] + [int(i in marks) for i in range(4)]
    base += [int(i == marks[-1]) for i in range(4)]
    base += [int(c == pairs[-1][0]) for c in weak]
    # Separate terminal and internal bigrams/trigrams. Keep a complete set
    # of windows for both moving/silent marks, without selecting by labels.
    silent = [int(m == 3) for m in marks]
    ordered = [1, silent[0]]
    for width in (2, 3):
        windows = [0] * (2 << width)
        for end in range(width, len(cells) + 1):
            key = 0
            for bit in silent[end - width:end]:
                key = 2 * key + bit
            windows[(int(end == len(cells)) << width) + key] = 1
        ordered.extend(windows)
    # Weak carriers are paired with the preceding mark or start-of-word.
    weak_context = [0] * 30
    for i, (letter, mark) in enumerate(pairs):
        if letter in weak:
            prev = marks[i - 1] if i else 4
            weak_context[10 * weak.index(letter) + 2 * prev + int(mark == 3)] = 1
    return base, ordered + weak_context


def score(head, base, ordered):
    return dot(head["base"], base) + dot(head["residual"], ordered)


def _load():
    raw = MODEL.read_bytes()
    if digest_bytes(raw) != MODEL_SHA256:
        raise ValueError("Observer checkpoint identity changed")
    model = json.loads(raw)
    if (model["schema"] != SCHEMA or model["alphabet_id"] != ALPHABET_ID
            or model["features"] != FEATURES or model["authority"] != "NONE"
            or model["release_policy"] != "REVIEW_ONLY" or set(model["heads"]) != set(MODES)):
        raise ValueError("Observer checkpoint contract changed")
    for head in model["heads"].values():
        for name, size in (("base", 12), ("residual", 56)):
            if len(head[name]) != size or any(type(v) is not int for v in head[name]):
                raise ValueError("Invalid observer parameters")
    return model


def predict(cells):
    """Observation attached to an owner receipt. Positive margins never license a reading."""
    values = validate_cells(cells)
    out = {"schema": SCHEMA, "alphabet_id": ALPHABET_ID, "authority": "NONE",
           "release_policy": "REVIEW_ONLY", "scores": None, "predictions": None,
           "model_sha256": None, "length_in_experiment": 3 <= len(values) <= 8}
    if not values:
        return dict(out, status="OUTSIDE_TRAINING_SCOPE")
    try:
        model = _load()
    except (OSError, ValueError, KeyError, TypeError):
        return dict(out, status="MODEL_UNAVAILABLE")
    base, ordered = features(values)
    scores = {m: score(model["heads"][m], base, ordered) for m in MODES}
    return dict(out, status="PROPOSED", scores=scores, model_sha256=MODEL_SHA256,
                predictions={m: v > 0 for m, v in scores.items()})
