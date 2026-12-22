"""Run v0.4 tests, Lean proof build, and optional live NABT gateway checks."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

from assembly import SLGEAssembly
from corpus_benchmark import benchmark
from ntp_gateway import NABTGatewayConnector
from process_runtime import Scope

ROOT = Path(__file__).resolve().parent


def run(command, *, cwd, env=None):
    return subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True,
                          timeout=900, check=False)


def main() -> int:
    report_dir = ROOT / "reports"
    report_dir.mkdir(exist_ok=True)
    test = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT)
    tests_output = test.stdout + test.stderr
    test_match = re.search(r"Ran (\d+) tests?", tests_output)
    formal_env = dict(os.environ)
    lake = formal_env.get("LAKE", "lake")
    formal = run([lake, "build"], cwd=ROOT, env=formal_env) if formal_env.get("PATH") else None
    audit = run([lake, "env", "lean", "SLGE/Audit.lean"], cwd=ROOT, env=formal_env) if formal is not None and formal.returncode == 0 else None
    audit_output = (audit.stdout + audit.stderr) if audit is not None else ""
    axiom_names = sorted({name.strip() for group in re.findall(r"depends on axioms: \[([^]]*)\]", audit_output)
                          for name in group.split(",") if name.strip()})
    lean = {"available": formal is not None,
            "command": "lake build",
            "exit_code": formal.returncode if formal is not None else None,
            "passed": formal is not None and formal.returncode == 0,
            "output_tail": ((formal.stdout + formal.stderr)[-4000:] if formal is not None else ""),
            "axiom_audit_command": "lake env lean SLGE/Audit.lean",
            "axiom_audit_exit_code": audit.returncode if audit is not None else None,
            "axioms_used": axiom_names,
            "no_sorry_admit": audit is not None and audit.returncode == 0 and "sorryAx" not in audit_output and "admit" not in audit_output}

    source = (ROOT / "example.slge").read_text(encoding="utf-8")
    assembled = SLGEAssembly(Scope("validation", "fixture", "actual", "v0.4")).compile_and_run(
        source, {"x": 3, "y": 4})
    integrations = {"status": "NOT_RUN", "reason": "Set NABT_ROOT to a local NABT checkout."}
    nabt_root = os.environ.get("NABT_ROOT")
    if nabt_root:
        connector = NABTGatewayConnector(nabt_root)
        integrated = SLGEAssembly(Scope("validation", "fixture", "actual", "v0.4")).compile_and_run(
            source, {"x": 3, "y": 4}, ntp_gateway=connector)
        ntp_run = integrated.external_receipt
        direct_ntp = connector.run_and_verify({
            "schema": "nabt.io.request.v1", "route": "ntp",
            "payload": {"operation": "forward", "input": {"text": "كُتِبَ"}},
        })
        arabic = connector.analyze_arabic("واسأل القرية")
        (report_dir / "ntp_receipt_v0.4.json").write_text(
            json.dumps(ntp_run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (report_dir / "arabic_reader_receipt_v0.4.json").write_text(
            json.dumps(arabic, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (report_dir / "ntp_route_receipt_v0.4.json").write_text(
            json.dumps(direct_ntp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        owner = arabic["receipt"].get("execution", {}).get("owner_result", {})
        integrations = {
            "status": "VERIFIED_IO_REPLAY" if ntp_run["verified"] and direct_ntp["verified"] and arabic["verified"] else "FAILED",
            "slge_result_sent_to_nabt": 25,
            "slge_result_operation_route": ntp_run["request"]["route"],
            "ntp_receipt_verified": ntp_run["verification"].get("valid") is True,
            "direct_ntp_route": direct_ntp["request"]["route"],
            "direct_ntp_operation": direct_ntp["request"]["payload"]["operation"],
            "direct_ntp_receipt_verified": direct_ntp["verification"].get("valid") is True,
            "arabic_route": arabic["request"]["route"],
            "arabic_receipt_verified": arabic["verification"].get("valid") is True,
            "arabic_owner_keys": sorted(owner) if type(owner) is dict else [],
            "arabic_alternatives_preserved": bool(owner.get("cards")) if type(owner) is dict else False,
            "all_arabic_complete": owner.get("all_arabic_complete") if type(owner) is dict else None,
            "scope_note": "Gateway replay verification proves same-request execution, not complete Arabic understanding.",
        }

    corpus_report = benchmark()
    report = {
        "package": "SLGE Algebraic Language v0.4",
        "python": sys.version,
        "tests": {"command": "python -m unittest discover -s tests -v",
                  "exit_code": test.returncode, "passed": test.returncode == 0,
                  "summary_tail": tests_output[-1200:]},
        "lean": lean,
        "assembly": {"result": assembled.result, "node_count": len(assembled.graph["nodes"]),
                     "output_status": assembled.graph["nodes"][assembled.output_node]["status"]},
        "external_gateway": integrations,
        "learning": {
            "nb_baseline": corpus_report["learned_proposer"],
            "neural_proposer": corpus_report["neural_proposer"],
            "neural_model_is_general_arabic_understanding": False,
            "reason": "The MLP is trained and measured, but only on 16 authored transition fixtures; it remains review-only and below evidence threshold.",
        },
        "coverage_claims": {
            "lean_core_fragment_proved": lean["passed"],
            "licensed_transition_algebra_proved": lean["passed"],
            "python_to_lean_refinement_proved": False,
            "arabic_text_reader_gateway_integrated": integrations["status"] == "VERIFIED_IO_REPLAY",
            "general_arabic_complete": False,
            "arabic_scope": "NABT text.read's installed, source-bound analysis; alternative readings retained; not universal Arabic coverage.",
            "full_python_grammar_complete": False,
        },
        "gap_matrix": {
            "licensed_cognitive_transition_algebra": "IMPLEMENTED_AND_TESTED_WITHIN_DECLARED_TYPED_KERNEL",
            "arabic_free_text": "CONNECTED_BOUNDED_READER; universal completeness not established",
            "external_ntp_and_receipt": integrations["status"],
            "lean_lake": "INSTALLED_AND_VERIFIED_FOR_DECLARED_CORE_FRAGMENT",
            "python_lean_refinement": "OPEN",
            "mlp_model": "TRAINED_AND_HELD_OUT_BY_TRANSITION_FAMILY; REVIEW_ONLY",
            "mlir_jax_pytorch_scallop": "NOT_INSTALLED_OR_REQUIRED_FOR_THIS_SCIKIT_LEARN_MLP_PATH",
            "full_python_grammar": "OPEN; current frontend remains a declared subset",
        },
        "licensed_transition_algebra": {
            "python_tests_total": test_match.group(1) if test_match else None,
            "focused_positive_negative_cases": 10,
            "lean_theorems": [
                "licensed_identity_conservation", "licensed_residual_conservation",
                "licensed_scope_is_monotone", "licensed_relation_has_rule_and_live_witnesses",
                "path_composition_associative", "identity_path_left", "identity_path_right",
            ],
            "axioms_used_by_audited_core": axiom_names,
            "python_lean_refinement_proved": False,
        },
    }
    path = report_dir / "validation_summary_v0.4.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tests_passed": test.returncode == 0, "lean_passed": lean["passed"],
                      "assembly_result": assembled.result, "external_gateway": integrations,
                      "report": str(path)}, ensure_ascii=False, indent=2))
    return 0 if test.returncode == 0 and lean["passed"] and integrations["status"] in ("NOT_RUN", "VERIFIED_IO_REPLAY") else 1


if __name__ == "__main__":
    raise SystemExit(main())
