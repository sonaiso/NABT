"""Executable finite contract cases for installed composition adapters.

This is a case inventory for conformance tests, not theorem authority. Its
keys are checked against operation_runtime.specifications() so a newly
installed operation cannot silently miss the gateway/replay gate.
"""
from __future__ import annotations

from copy import deepcopy

from . import gateway, operation_rag
from .operation_runtime import specifications


WORD = "كَتَبَ"
LESSON_SOURCES = [
    {"id": "property", "text": "«كأس أ» هو «هش»."},
    {"id": "law", "text": "كل «هش» هو «قابل للكسر»."},
    {"id": "event_positive", "text": "«حادثة أ» هو «وقوع الكسر»."},
    {"id": "event_negative", "text": "ليس «حادثة أ» هو «وقوع الكسر»."},
    {"id": "state", "text": "«كأس أ» هو «مكسور»."},
]

# One bounded, reviewable request per currently installed adapter.
APPLICATION_CASES = {
    "encode": {"text": WORD},
    "decode": {"number": "1144809"},
    "contrast": {"texts": [WORD, "كُتِبَ"]},
    "analyse": {"text": WORD},
    "effect": {"text": WORD},
    "compose_effects": {"texts": [WORD, "كُتِبَ"]},
    "count": {"weight": 1},
    "rank": {"text": WORD},
    "unrank": {"weight": 1, "rank": "0"},
    "derivation": {"text": WORD},
    "person": {"text": WORD},
    "program": {"request": {"task": "word_shape", "text": WORD}},
    "lesson": {
        "lesson": {
            "schema": "ntl.update-memory.v1",
            "family": "breaking",
            "entity": "كأس أ",
            "event": "حادثة أ",
            "scope": "trial",
            "sources": LESSON_SOURCES,
            "active": ["property", "law"],
            "updates": [{"op": "withdraw", "source_id": "law"}],
        }
    },
}


def installed_operation_ids() -> set[str]:
    return set(specifications())


def validate_case_coverage() -> None:
    if installed_operation_ids() != set(APPLICATION_CASES):
        missing = sorted(installed_operation_ids() - set(APPLICATION_CASES))
        stale = sorted(set(APPLICATION_CASES) - installed_operation_ids())
        raise ValueError(f"Composition case coverage mismatch: missing={missing}, stale={stale}")


def io_request(operation: str, inputs: dict) -> dict:
    validate_case_coverage()
    if operation not in APPLICATION_CASES or inputs != APPLICATION_CASES[operation]:
        raise ValueError("Request does not match the pinned application contract case")
    return {
        "schema": gateway.REQUEST_SCHEMA,
        "route": "operation",
        "payload": {
            "schema": operation_rag.REQUEST_SCHEMA,
            "query": "check installed operation " + operation,
            "operation": operation,
            "inputs": deepcopy(inputs),
        },
    }


def run_a116_case() -> tuple[dict, dict]:
    request = {
        "schema": gateway.REQUEST_SCHEMA,
        "route": "ntp",
        "payload": {"operation": "forward", "input": {"text": "كُتِبَ"}},
    }
    return request, gateway.run(request)

