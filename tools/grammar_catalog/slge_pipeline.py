"""Composable, source-bound SLGE pilot over the installed orchestration owners.

This module does not parse Arabic independently. It composes existing owner
receipts and exposes a deliberately small, non-evaluating Python operation
registry. A missing owner license, source binding, or task contract stops the
pipeline with DEFER.
"""
from copy import deepcopy
from hashlib import sha256
import json

from .slge_support import projection_review


SCHEMA = "nabt.slge-pipeline.v1"
PROFILE = "universal-v1"
MAX_TEXT_BYTES = 262144
OPERATIONS = {
    "count_source_bytes": {
        "contract_id": "slge.count-source-bytes.v1",
        "scope": "exact UTF-8 encoding of the original request text",
        "source_refs": ["RawInput.raw_text", "docs/SLGE_PIPELINE_V1_AR.md"],
        "test_refs": ["tests/test_slge_pipeline.py::test_source_byte_count_is_exact_and_fixed_operation_only"],
        "evidence_kind": "source_identity",
    },
    "count_licensed_occurrences": {
        "contract_id": "slge.count-licensed-occurrences.v1",
        "scope": "occurrences accepted by the installed orchestration morphology owner",
        "source_refs": ["tools/grammar_catalog/orchestration.py::_lexical",
                        "owner_reports.morphology"],
        "test_refs": ["tests/test_slge_pipeline.py::test_occurrence_count_requires_exact_source_bound_owner"],
        "evidence_kind": "owner_license",
    },
}


def validate_profile(profile, task=None):
    if profile != PROFILE:
        raise ValueError("Unknown SLGE pipeline profile")
    if task is None:
        return None
    if type(task) is not dict or set(task) != {"operation"}:
        raise ValueError("slge_task must name one installed operation only")
    operation = task["operation"]
    if type(operation) is not str or operation not in OPERATIONS:
        raise ValueError("Unknown SLGE operation")
    return deepcopy(task)


def _digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def _licensed(reading):
    return (type(reading) is dict and not reading.get("annotation_only", False)
            and not reading.get("obligations", [])
            and (bool(reading.get("support_records"))
                 or (reading.get("operator_qualified") is True
                     and bool(reading.get("operator_rule"))))
            and reading.get("segmentation", {}).get("licensed") is True)


def _count_licensed(report, source):
    if (type(report) is not dict or report.get("source_id") != source["id"]
            or report.get("source_sha256") != source["sha256"]):
        return None
    occurrences = report.get("occurrences")
    if type(occurrences) is not list:
        return None
    count = sum(any(_licensed(reading) for reading in occurrence.get("readings", []))
                for occurrence in occurrences if type(occurrence) is dict
                and type(occurrence.get("readings", [])) is list)
    return {"value": count, "evidence_ref": "/owner_reports/morphology",
            "evidence_sha256": _digest(report), "source_sha256": source["sha256"],
            "license_scope": "INSTALLED_MORPHOLOGY_OWNER"}


def _execute(task, source, reports):
    """Execute a fixed operation; never evaluate caller-supplied code or AST."""
    if task is None:
        return {"status": "NOT_SELECTED", "authority": "NONE"}
    operation = task["operation"]
    contract = OPERATIONS[operation]
    if operation == "count_source_bytes":
        return {"status": "EXECUTED", "value": len(source["text"].encode("utf-8")),
                "evidence_ref": "/source", "evidence_sha256": source["sha256"],
                "source_sha256": source["sha256"], "contract_id": contract["contract_id"],
                "scope": contract["scope"]}
    report = reports.get("morphology")
    value = _count_licensed(report, source)
    if value is None:
        return {"status": "DEFER", "reason": "SOURCE_BOUND_MORPHOLOGY_LICENSE_UNAVAILABLE",
                "authority": "NONE", "contract_id": contract["contract_id"]}
    return {"status": "EXECUTED", **value, "contract_id": contract["contract_id"],
            "scope": contract["scope"]}


def _frame(report, task):
    owners = report.get("owner_reports", {})
    syntax = owners.get("syntax", {})
    mantuq = owners.get("mantuq")
    acts = mantuq.get("speech_acts") if isinstance(mantuq, dict) else None
    clauses = syntax.get("clauses", []) if type(syntax) is dict else []
    return {
        "status": "SOURCE_RELATIVE" if clauses else "DEFER",
        "speech_acts": deepcopy(acts) if isinstance(acts, list) else [],
        "clauses": deepcopy(clauses),
        "claims": deepcopy(syntax.get("claims", [])) if type(syntax) is dict else [],
        "typed_task": deepcopy(task),
        "task_origin": "EXPLICIT_TYPED_INPUT" if task else "NOT_SUPPLIED",
        "world_truth_established": False,
    }


def _domains(report):
    owner_reports = report.get("owner_reports", {})
    graph = owner_reports.get("concept", {}) if isinstance(owner_reports, dict) else {}
    if not isinstance(graph, dict):
        graph = report.get("owner_reports", {}).get("concept_graph", {})
    nodes = graph.get("concept_graph", {}).get("nodes", []) if isinstance(graph, dict) else []
    memberships = []
    for node in nodes if isinstance(nodes, list) else []:
        if not isinstance(node, dict):
            continue
        paths = node.get("domain_paths")
        if not isinstance(paths, list) or not paths:
            paths = node.get("domains")
        if isinstance(paths, list) and paths:
            memberships.append({"concept_id": node.get("id"), "candidates": deepcopy(paths),
                                "status": "PROPOSED_OWNER_OUTPUT"})
    return {"memberships": memberships, "exclusive": False,
            "status": "CANDIDATES_ONLY" if memberships else "DEFER_NO_DOMAIN_MEMBERSHIP_OWNER_OUTPUT"}


def compose(request, report):
    """Attach the end-to-end stage trace to an existing orchestration receipt."""
    task = validate_profile(request.get("slge_profile"), request.get("slge_task"))
    source = report.get("source", {})
    if (type(source) is not dict or type(source.get("text")) is not str
            or len(source["text"].encode("utf-8")) > MAX_TEXT_BYTES
            or source.get("sha256") != sha256(source["text"].encode("utf-8")).hexdigest()):
        raise ValueError("SLGE requires the original source-bound orchestration receipt")

    reports = report.get("owner_reports", {})
    ledger = report.get("dispatch_ledger", [])
    parse_status = ("OWNER_REPORTS_PRESERVED_WITH_LIMITS" if reports else "DEFER")
    frame = _frame(report, task)
    domains = _domains(report)
    retrieved = [{"owner": row.get("name"), "record_id": row.get("record_id"),
                  "result_ref": row.get("owner_result_ref"),
                  "result_sha256": row.get("owner_result_sha256"),
                  "source_sha256": row.get("source_sha256"), "status": row.get("result")}
                 for row in ledger if type(row) is dict]
    execution = _execute(task, source, reports)
    evidence_ref = execution.get("evidence_ref")
    if evidence_ref == "/source":
        evidence_ok = execution.get("evidence_sha256") == source["sha256"]
    elif evidence_ref == "/owner_reports/morphology":
        morphology = reports.get("morphology")
        evidence_ok = (type(morphology) is dict
                       and morphology.get("source_id") == source["id"]
                       and morphology.get("source_sha256") == source["sha256"]
                       and execution.get("evidence_sha256") == _digest(morphology))
    else:
        evidence_ok = False
    guard_ok = (execution.get("status") == "EXECUTED" and evidence_ok
                and execution.get("source_sha256") == source["sha256"]
                and type(execution.get("value")) is int and execution["value"] >= 0
                and execution.get("contract_id") in {v["contract_id"] for v in OPERATIONS.values()})
    guard = {"status": "PASS_WITHIN_CONTRACT" if guard_ok else "BLOCKED_OR_DEFERRED",
             "source_binding_valid": True, "operation_contract_valid": guard_ok,
             "world_truth_established": False, "external_action_authorized": False}
    outcome = ({"status": "answer_supported", "value": execution["value"],
                "scope": execution["scope"], "evidence_ref": execution["evidence_ref"]}
               if guard_ok else {"status": "abstain", "reason": execution.get("reason", "NO_LICENSED_OPERATION")})
    event = {"event_type": "knowledge_update_proposal", "status": "PROPOSAL_ONLY",
             "automatic_update": False, "source_sha256": source["sha256"],
             "operation_contract_id": execution.get("contract_id"),
             "result_digest": _digest(outcome), "guard_status": guard["status"]}
    return {
        "schema": SCHEMA, "profile": PROFILE,
        "projection_review": projection_review(frame["speech_acts"], domains["memberships"]),
        "source": {"id": source["id"], "sha256": source["sha256"],
                   "text": source["text"], "preserved_exactly": True},
        "stages": [
            {"id": "raw_input", "status": "PRESERVED", "source_sha256": source["sha256"]},
            {"id": "multi_reading_parse", "status": parse_status,
             "owner_reports_ref": "/owner_reports", "owner_reports_sha256": _digest(reports),
             "stopped_at": report.get("stopped_at"),
             "unexecuted_layers": deepcopy(report.get("unexecuted_layers", []))},
            {"id": "intent_proposition_frame", "status": frame["status"], "value": frame},
            {"id": "multi_domain_membership", "status": domains["status"], "value": domains},
            {"id": "documented_retrieval", "status": "OWNER_RECEIPTS_ONLY" if retrieved else "NO_RETRIEVAL",
             "items": retrieved},
            {"id": "rule_and_operation_contract", "status": "CONTRACT_SELECTED" if task else "NO_CONTRACT_SELECTED",
             "contract": deepcopy(OPERATIONS[task["operation"]]) if task else None},
            {"id": "restricted_python", "status": execution["status"], "execution": execution,
             "interpreter": "FIXED_OPERATION_REGISTRY_NO_EVAL"},
            {"id": "guardian", "status": guard["status"], "value": guard},
            {"id": "result_and_update_effect", "status": outcome["status"],
             "outcome": outcome, "update_event": event},
        ],
        "outcome": outcome, "update_event": event,
        "coverage": {"language": "inherited from installed orchestration owners",
                     "domain_policies": "no new domain policy is asserted",
                     "operations": sorted(OPERATIONS),
                     "held_out_evaluation": "NOT_MEASURED",
                     "general_arabic_parser_claim": False},
        "automatic_learning": False, "world_truth_established": False,
    }
