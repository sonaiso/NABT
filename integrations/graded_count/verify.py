"""Check the separate Lean integration and compare every bounded DP cell."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from shutil import which
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORMAL = ROOT / "formal"
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from nabt.machine import MAX_WEIGHT, STATE_COUNT, Machine
from tools.grammar_catalog import graded_count as graded
from tools.lexical_training.ntp_recursive import MAX_CELLS


def compare(lines):
    data = iter(lines)
    checks = 0

    def check(expected, name):
        nonlocal checks
        observed = json.loads(next(data, "null"))
        if (type(observed) is not list or observed != list(expected)
                or json.dumps(observed) != json.dumps(expected)):
            raise ValueError(f"Lean export mismatch at {name}")
        checks += 1

    classes, rows, flags = graded.projection()
    check(classes, "partition")
    waqf = Machine()
    check([waqf.pot(q) for q in range(STATE_COUNT)], "potentials")
    for i, row in enumerate(rows):
        check([list(t) for t in row], f"multiplicities {i}")
    for wasl in (False, True):
        m = Machine("wasl" if wasl else "waqf")
        check([int(f[int(wasl)]) for f in flags], m.mode)
        labels = ("UNLICENSED_SHAPE", "COUNTED", "DEFER")
        for q in range(STATE_COUNT):
            check([labels.index(graded.disposition(m.final(q), w)) for w in range(MAX_CELLS + 1)],
                  ("processing", m.mode, q))
        for f in range(3 * MAX_WEIGHT + 3):
            for w in range(MAX_WEIGHT + 1):
                check([graded._count(wasl, f, w, i) for i in range(13)], (m.mode, f, w))
        for q in range(STATE_COUNT):
            for w in range(MAX_WEIGHT + 1):
                if graded.cardinality(m, w, q) != m.count(w, q):
                    raise ValueError(f"Owner count mismatch at {(m.mode, q, w)}")
    if next(data, None) is not None:
        raise ValueError("Trailing export data")
    return {"checked_lines": checks, "dp_cells": 2 * 51 * 17 * 13,
            "runtime_histograms": STATE_COUNT,
            "processing_decisions": 2 * STATE_COUNT * (MAX_CELLS + 1),
            "state_grades": 2 * STATE_COUNT * (MAX_WEIGHT + 1), "classes": len(rows),
            "scope": "finite execution comparison with theorem-backed Lean lookup"}


def verify(lake):
    subprocess.run([lake, "build", "Nabt.BoundedLaw", "Nabt.MeaningPreservation",
                    "Nabt.NabtNtlNtpComposition"], cwd=FORMAL, check=True, stdout=sys.stderr)
    lean = Path(which(lake) or lake).absolute().with_name("lean")
    with tempfile.TemporaryDirectory(prefix="graded-") as work:
        env = dict(os.environ, LEAN_PATH=os.pathsep.join([work, str(FORMAL / ".lake/build/lib/lean")]))
        failures = []
        for name in ("CountProof", "Certificate", "MeaningProof", "Export"):
            if failures and name == "Export":
                raise ValueError("Lean verification failed in " + ", ".join(failures))
            src = HERE / (name + ".lean")
            if re.search(r"\b(sorry|admit|axiom|unsafe|native_decide)\b", src.read_text(encoding="utf-8")):
                raise ValueError(f"Disallowed proof construct in {name}")
            print(f"Checking {name}", file=sys.stderr, flush=True)
            cmd = [lean, "-j2", "-o", str(Path(work) / (name + ".olean")), src.name]
            with subprocess.Popen(cmd, cwd=HERE, env=env, text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as proc:
                for line in proc.stdout:
                    print(line, end="", file=sys.stderr, flush=True)
                    if "sorryAx" in line or "uses `sorry`" in line:
                        raise ValueError("Unchecked proof dependency")
                if proc.wait():
                    if name in ("Certificate", "MeaningProof"):
                        failures.append(name)
                        continue
                    raise subprocess.CalledProcessError(proc.returncode, cmd)
        # Run the compiled exporter once without elaborating its proofs again.
        runner = Path(work) / "Run.lean"
        runner.write_text("import Export\ndef main : IO Unit := exportCounts\n", encoding="utf-8")
        data = subprocess.run([lean, "--run", runner.name], cwd=work, env=env,
                              stdout=subprocess.PIPE, text=True, check=True).stdout
        return compare(line for line in data.splitlines() if line.startswith("["))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", default="lake")
    print(json.dumps(verify(parser.parse_args().lake)))
