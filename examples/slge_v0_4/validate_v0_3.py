"""Reproduce the v0.3 unit, corpus, graph, and tool-availability report."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from assembly import SLGEAssembly
from corpus_benchmark import benchmark
from process_runtime import Scope

ROOT = Path(__file__).resolve().parent


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=ROOT, text=True, capture_output=True,
    )
    output = proc.stdout + proc.stderr
    match = re.search(r"Ran (\d+) tests? in ([0-9.]+)s", output)
    test_summary = {
        "command": "python3 -m unittest discover -s tests -v",
        "exit_code": proc.returncode,
        "tests_run": int(match.group(1)) if match else None,
        "reported_seconds": float(match.group(2)) if match else None,
        "passed": proc.returncode == 0 and "OK" in output,
    }
    corpus = benchmark()
    source = (ROOT / "example.slge").read_text(encoding="utf-8")
    assembly = SLGEAssembly(Scope("validation", "fixture", "actual", "v0.3"))
    assembled = assembly.compile_and_run(source, {"x": 3, "y": 4})
    tools = {
        "lean": shutil.which("lean"), "lake": shutil.which("lake"),
        "mlir_opt": shutil.which("mlir-opt"),
        "torch": bool(importlib.util.find_spec("torch")),
        "jax": bool(importlib.util.find_spec("jax")),
        "scallopy": bool(importlib.util.find_spec("scallopy")),
        "problog": bool(importlib.util.find_spec("problog")),
    }
    report = {
        "package": "SLGE Algebraic Language v0.3 prototype",
        "python_version": sys.version,
        "tests": test_summary,
        "assembled_smoke": {
            "result": assembled.result,
            "output_node": assembled.output_node,
            "node_count": len(assembled.graph["nodes"]),
            "status": assembled.graph["nodes"][assembled.output_node]["status"],
        },
        "corpus_benchmark": corpus,
        "toolchain_availability": tools,
        "claims": {
            "formal_lean_proved": False,
            "arabic_free_text_evaluated": False,
            "causal_gold_corpus_evaluated": False,
            "external_ntp_connector_executed": False,
        },
    }
    out = ROOT / "reports/validation_summary_v0.3.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tests": test_summary, "smoke": report["assembled_smoke"],
                      "learning": corpus["learned_proposer"],
                      "baseline": corpus["majority_baseline"],
                      "corpus_size": corpus["n_transition_cases"],
                      "toolchain": tools, "report": str(out)}, ensure_ascii=False, indent=2))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
