"""Finite AND/OR evidence under a frozen source. No materialized path product."""

import re
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256

from tools.evidence_lifecycle_v1 import ResourceLimit

LICENSED = "LICENSED"
DEFER = "DEFER"
CONFLICT = "CONFLICT"
REJECT = "REJECT"
CLAIMS = {"reference", "attachment", "binding", "condition", "clearance"}
REFERENCE_MODE = "licensed-v1"
TEXT_TARGETS = {"noun", "genus", "property", "attribute", "capability", "event", "proposition", "time", "place"}
ANCHORS = {"speaker", "addressee", "deictic", "time", "place"}
ID = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}")
BASE_FIELDS = {"id", "source_sha256", "span", "claim", "positive"}


def _span(span, text):
    return (
        type(span) is list
        and len(span) == 2
        and all(type(i) is int for i in span)
        and 0 <= span[0] <= span[1] <= len(text)
    )


def validate(payload):
    if (
        type(payload) is not dict
        or "text" not in payload
        or set(payload) - {"text", "witnesses", "withdraw", "reference_mode"}
        or ("reference_mode" in payload and payload["reference_mode"] != REFERENCE_MODE)
    ):
        raise ValueError("Expected text, optional witnesses and withdraw")
    text = payload["text"]
    if type(text) is not str or not text.strip():
        raise ValueError("Expected nonempty source text")
    if len(text.encode("utf8")) > 32768:
        raise ResourceLimit("Source over 32768 UTF-8 bytes")
    ws, gone = payload.get("witnesses", []), payload.get("withdraw", [])
    if type(ws) is not list or type(gone) is not list:
        raise ValueError("Evidence and withdrawal must be arrays")
    if len(ws) > 128 or len(gone) > 512:
        raise ResourceLimit("Evidence budget")
    if not all(type(w) is str and 0 < len(w) <= 160 for w in gone) or len(set(gone)) != len(gone):
        raise ValueError("Bad withdrawal")
    seen = set()
    source = sha256(text.encode()).hexdigest()
    enhanced = "reference_mode" in payload
    claims = CLAIMS | {"anchor"} if enhanced else CLAIMS
    individuals = {}
    for w in ws:
        if type(w) is not dict or type(w.get("claim")) is not str or w["claim"] not in claims:
            raise ValueError("Unknown premise")
        claim = w["claim"]
        extra = {"antecedent"} if claim == "reference" else set() if claim == "attachment" else {"entity"}
        if enhanced and claim == "reference" and "target" in w:
            extra.add("target")
            if type(w["target"]) is not str or w["target"] not in TEXT_TARGETS:
                raise ValueError("Unknown reference target")
        if claim == "anchor":
            if type(w.get("target")) is not str or w["target"] not in ANCHORS:
                raise ValueError("Unknown context role")
            extra.add("target")
            if w["target"] == "deictic":
                extra.add("kind")
                if type(w.get("kind")) is not str:
                    raise ValueError("Expected a deictic profile")
        if (
            set(w) != BASE_FIELDS | extra
            or type(w["id"]) is not str
            or not ID.fullmatch(w["id"])
            or w["id"] in seen
            or w["source_sha256"] != source
            or type(w["positive"]) is not bool
            or not _span(w["span"], text)
        ):
            raise ValueError("Invalid premise or source binding")
        seen.add(w["id"])
        if "antecedent" in w and (not _span(w["antecedent"], text) or w["antecedent"][1] > w["span"][0]):
            raise ValueError("Reference needs a preceding source span")
        if "entity" in w:
            key = tuple(w["span"])
            if (
                type(w["entity"]) is not str
                or not w["entity"].strip()
                or len(w["entity"]) > 80
                or (claim != "anchor" and individuals.setdefault(key, w["entity"]) != w["entity"])
            ):
                raise ValueError("Do not mix individual witnesses at one occurrence")
    return deepcopy(payload)


class Graph:
    def __init__(self, p):
        self.nodes = {}
        self.bound_entities = {}
        self.withdrawn = set(p.get("withdraw", []))
        self.witnesses = defaultdict(list)
        self.known = set()
        for item in p.get("witnesses", []):
            self.witnesses[tuple(item["span"]), item["claim"]].append(item)

    def take(self, span, claim):
        return self.witnesses.pop((tuple(span), claim), [])

    def add(self, key, rule, requires=(), *, state="OK", witnesses=None, law=None):
        if len(self.nodes) >= 4096:
            raise ResourceLimit("Document proof budget")
        if key in self.nodes or len(set(requires)) != len(requires):
            raise ValueError("Broken graph identity")
        if witnesses is not None:
            pos = ["obs." + w["id"] for w in witnesses if w["positive"]]
            neg = ["obs." + w["id"] for w in witnesses if not w["positive"]]
            if law is not None:
                pos.append(law)
        else:
            pos = [law or "support." + key] if state in ("OK", LICENSED, CONFLICT) else []
            neg = ["veto." + key] if state in (REJECT, CONFLICT) else []
        self.known.update(pos + neg)
        yes = bool(set(pos) - self.withdrawn)
        no = bool(set(neg) - self.withdrawn)
        prior = {self.nodes[dep]["status"] for dep in requires}
        if yes and no or CONFLICT in prior:
            status = CONFLICT
        elif no or REJECT in prior:
            status = REJECT
        elif not yes or DEFER in prior:
            status = DEFER
        else:
            status = LICENSED
        self.nodes[key] = dict(
            id=key, rule=rule, requires=list(requires), positive=pos, negative=neg, status=status
        )
        return key

    def status(self, key):
        return self.nodes[key]["status"]

    def close(self):
        if self.witnesses:
            raise ValueError("A witness must target the exact licensed slot in the original source")
        if self.withdrawn - self.known:
            raise ValueError("Unrecognized withdrawal")
        return list(self.nodes.values())
