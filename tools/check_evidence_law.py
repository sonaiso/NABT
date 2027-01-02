"""Finite regression only. No requests, external inputs, licenses or writes.

Run once the EvidenceLaw Lean module has been built. This test compares
the fixed policy projection and leaves evidence extraction to its owner.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("independent", "live", "scoped", "opposition", "cover", "tie", "floor",
          "previous", "contrast", "reverse", "closed", "checked", "no_weaker",
          "regression", "external_auth")
LABELS = {"c": "CERTAIN", "p": "PREFERRED", "s": "SEARCH", "x": "CONFLICT", "d": "DEFER"}


def run():
    from nabt.cognitive_fde import evidence_law as law

    if Path(law.__file__).resolve() != ROOT / "src/nabt/cognitive_fde/evidence_law.py":
        raise ValueError("Unexpected classifier source")
    if tuple(law.FIELDS) != FIELDS:
        raise ValueError("Classifier schema changed")
    capture = subprocess.run(
        ["lake", "env", "lean", "--run", "EvidenceLawProbe.lean"],
        cwd=ROOT / "formal", check=True, timeout=180, capture_output=True, text=True,
    )
    raw = capture.stdout.strip()
    if len(raw) != 65536 or not set(raw).issubset(LABELS):
        raise ValueError("Malformed Lean action stream")
    counts = Counter()
    for mask, tag in enumerate(raw):
        features = [(mask >> bit) & 1 for bit in range(14)]
        features.insert(6, mask >> 14)
        if law.classify(features) != LABELS[tag]:
            raise ValueError(f"Classifier mismatch at {mask}")
        counts[LABELS[tag]] += 1
    return {
        "authority": "NONE",
        "scope": "14 Boolean guards and 2-bit rank ceiling",
        "matched": len(raw),
        "label_counts": dict(counts),
        "action_stream_sha256": sha256(raw.encode("ascii")).hexdigest(),
    }


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This regression accepts no arguments")
    print(json.dumps(run(), sort_keys=True))
