"""Source-bound reading proposals over NABT's existing Arabic owner.

This adapter extends the fixed-example FDE interface to independently supplied
text. It is not a parser or an evidence approver. All grammatical decisions,
residuals and alternatives come from the installed governor/Arabic reader.
Proposition identities reuse ``nabt.obligations.Proposition``. No source
assertion, imperative, question, definition or conditional becomes world
evidence merely by being read.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json

from nabt.errors import NabtError, resource_limit
from nabt.governor_reader import read_arabic
from nabt.obligations import Proposition
from nabt.text_ir import span_dict
from nabt.text_morphology import read_text_morphology
from nabt.word_reader import _scan
from .fde import N

REQUEST_SCHEMA = "nabt.fde-language.request.v1"
RESULT_SCHEMA = "nabt.fde-language-analysis.v1"
POLICY_ID = "nabt.fde-language-proposals.v1"
MAX_TEXT_BYTES = 8_192
MAX_REPORT_BYTES = 2_000_000
OWNER = "nabt.governor_reader.read_arabic"


def _wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def validate(payload):
    """Only exact source and scope are inputs; no caller analysis or authority."""
    required = {"schema", "text"}
    if (type(payload) is not dict or not required <= payload.keys()
            or set(payload) - required - {"source_id", "scope"}):
        raise NabtError("INVALID_LANGUAGE_REQUEST", "Expected schema/text and optional source_id/scope")
    if payload["schema"] != REQUEST_SCHEMA or type(payload["text"]) is not str:
        raise NabtError("INVALID_LANGUAGE_REQUEST", "Unknown schema or non-string text")
    try:
        raw = payload["text"].encode("utf-8", "strict")
    except UnicodeError as error:
        raise NabtError("INVALID_UTF8", "Text must contain Unicode scalar values") from error
    if len(raw) > MAX_TEXT_BYTES:
        raise resource_limit("FDE language input exceeds its byte budget", maximum=MAX_TEXT_BYTES)
    # The existing owner validates exact source IDs, scopes and empty input.
    return deepcopy(payload)


def _proposition(document, record, kind, content):
    span = record.span
    identity = Proposition(
        name=kind + ":" + record.analysis_id,
        source=document.source.source_id + ":" + document.source.sha256,
        occurrence=f"utf8:{span.start}:{span.end}",
        reading=document.reader_version + ":" + record.analysis_id,
        context=document.scope,
        definition=_wire(content).decode(),
        policy=POLICY_ID + ":" + document.language_id,
    )
    return {
        "identity": identity.as_dict(), "kind": kind, "content": content,
        "span": span_dict(span),
        "surface": span.extract(document.source).decode("utf-8"),
        "component_spans": [span_dict(s) for s in record.component_spans],
        "owner_analysis_id": record.analysis_id,
        "reading_eligible_for_review": document.accepted and kind == "assertion",
        "world_support": asdict(N) | {"name": N.name},
        "world_evidence_admitted": False,
    }


def analyze(payload):
    """Replay the original text and retain the complete owner result.

    A document residual blocks *all* review candidates, including parsed
    prefixes. Inert candidates remain visible so a caller can understand the
    failure without obtaining a premise through partial acceptance.
    """
    request = validate(payload)
    reading = read_arabic(request["text"], source_id=request.get("source_id", "input"),
                          scope=request.get("scope", "default"))
    document = reading.document
    propositions = []
    for fact in document.facts:
        propositions.append(_proposition(document, fact, "assertion", fact.atom.as_dict()))
    for rule in document.rules:
        propositions.append(_proposition(document, rule, "conditional", {
            "kind": rule.kind, "body": [a.as_dict() for a in rule.body], "head": rule.head.as_dict()}))
    for query in document.queries:
        propositions.append(_proposition(document, query, "question", query.atom.as_dict()))

    # This existing scanner is a source partition, not morphological analysis.
    # Its quotation policy can differ from UD orthographic tokenization.
    try:
        partition = {"status": "PARTITIONED", "segments": _scan(document.source), "residual": None}
    except NabtError as error:
        if error.code == "RESOURCE_LIMIT":
            raise
        partition = {"status": "DEFER", "segments": [], "residual": error.as_dict()}
    owner_report = reading.as_dict()
    # Morphology is a second existing owner view, not a licence inferred from
    # the syntactic result. Its unknown axes, candidate attachments and
    # unsplit-run scope stay intact. No new lexical descriptions are supplied.
    try:
        morphology = {"status": "REPLAYED", "report": read_text_morphology(
            request["text"], source_id=document.source.source_id, scope=document.scope), "residual": None}
    except NabtError as error:
        if error.code == "RESOURCE_LIMIT":
            raise
        morphology = {"status": "OWNER_RESIDUAL", "report": None, "residual": error.as_dict()}
    review_ids = [p["identity"]["proposition_id"] for p in propositions if p["reading_eligible_for_review"]]
    result = {
        "schema": RESULT_SCHEMA, "policy_id": POLICY_ID, "request": request,
        "status": "READING_PROPOSED" if document.accepted else "DEFER",
        "source": {"source_id": document.source.source_id, "sha256": document.source.sha256,
                   "raw_text": document.raw_text, "byte_length": len(document.source.raw_bytes)},
        "source_partition": partition,
        "owner": OWNER, "owner_report": owner_report,
        "morphology_owner": "nabt.text_morphology.read_text_morphology", "morphology": morphology,
        "propositions": propositions, "review_candidate_ids": review_ids,
        "alternatives": [{"step": index, **alternative.as_dict()}
                         for index, step in enumerate(reading.steps) for alternative in step.alternatives],
        "pending_obligations": [{"step": index, "span": span_dict(step.span), "code": code}
                                for index, step in enumerate(reading.steps) for code in step.obligations],
        "authority": "SOURCE_BOUND_READING_PROPOSALS_ONLY",
        "truth_boundaries": {
            "exact_input_preserved": True, "source_assertion_is_world_evidence": False,
            "independent_premise_evidence_required": True, "caller_authority_accepted": False,
            "all_arabic_complete": False, "general_morphosyntax_complete": False,
            "world_truth_established": False, "fde_ledger_modified": False,
        },
        "reuse": {"reading_owner": OWNER, "source_owner": "nabt.learning.source_evidence",
                  "proposition_owner": "nabt.obligations.Proposition",
                  "partition_owner": "nabt.word_reader._scan", "support_owner": "nabt.cognitive_fde.fde.N"},
    }
    if len(_wire(result)) > MAX_REPORT_BYTES:
        raise resource_limit("FDE language report exceeds its byte budget", maximum=MAX_REPORT_BYTES)
    return result


def verify(report, *, expected_request):
    """Compare fresh owner replay against an independently retained request."""
    try:
        expected = analyze(expected_request)
        valid = type(report) is dict and _wire(report) == _wire(expected)
    except (NabtError, TypeError, ValueError, KeyError, UnicodeError, RecursionError):
        valid = False
    return {"schema": "nabt.fde-language-verification.v1", "valid": valid,
            "status": "REPLAY_MATCH" if valid else "REPLAY_MISMATCH",
            "authority": "READING_REPLAY_ONLY", "world_truth_established": False}


# The external gateway is responsible for wrapping this fixed owner. This alias
# is not an additional external acceptance boundary.
run = analyze
