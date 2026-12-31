"""Scoped lexical computation. Public admission belongs to the NTP gateway.

Written digits, sound readings, lexical profiles and attributed usage have
different evidence and domains. In particular the Unicode fallback is never
passed to the sound machine or the learned NTP observer.
"""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from nabt.alphabet import ALPHABET_ID, parse_word
from nabt.codec import encode_cells, decode_number
from nabt.errors import NabtError
from nabt.machine import Machine
from tools.evidence_lifecycle_v1 import ResourceLimit

from . import lexicon
from .proof import LICENSED, DEFER, CONFLICT
from .segment import bare

DATA = Path(__file__).with_suffix(".json")
PIN = "54491b3496b6ed52a1f75752e04a50c3bd2d527d81420bc29c8bc8f7d2a852ec"
MODES = ("ibtida", "wasl", "fasl", "waqf")
SIX = {"CV", "CVV", "CVC", "CVVC", "CVCC", "CVVCC"}
FIELDS = {"text", "mode", "left", "authority", "scene", "withdraw", "query"}


def _load():
    if DATA.is_symlink() or DATA.resolve().parent != Path(__file__).resolve().parent:
        raise ValueError("Escaped Takmil evidence")
    return _checked(DATA.read_bytes())


@lru_cache(maxsize=1)
def _checked(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Takmil evidence changed")
    d = json.loads(raw)
    if d["schema"] != "nabt.takmil.v1":
        raise ValueError("Wrong evidence schema")
    return d


def validate(p):
    if type(p) is not dict or set(p) - FIELDS or type(p.get("text")) is not str or not p["text"].strip():
        raise ValueError("Expected nonempty text and fixed Takmil fields")
    if len(p["text"].encode("utf8")) > 8192:
        raise ResourceLimit("Takmil source budget")
    if p.get("mode", "ibtida") not in MODES or p.get("left", "") not in ("", "وَ"):
        raise ValueError("Unknown performance or left context")
    if p.get("left") and p.get("mode") != "wasl":
        raise ValueError("Unexpected left context")
    for key, count in (("query", 16), ("withdraw", 256)):
        items = p.get(key, [])
        if type(items) is not list or len(items) > count or any(
            type(x) is not str or not x.strip() or len(x) > 192 for x in items
        ):
            raise ValueError("Invalid " + key)
        if key == "withdraw" and len(items) != len(set(items)):
            raise ValueError("Duplicate withdrawal")
    if "scene" in p or "authority" in p:
        if p.get("mode", "ibtida") != "ibtida" or "left" in p:
            raise ValueError("Usage needs original utterance boundaries")
        # Both must be named. A default scene must not license the reading.
        if not all(type(p.get(k)) is str and 0 < len(p[k]) <= 64 for k in ("authority", "scene")):
            raise ValueError("Expected named source and scene")
    return deepcopy(p)


def written(text):
    digits = []
    for ch in text:
        q, low = divmod(ord(ch), 116)
        digits.extend((*divmod(q, 116), low))
    if restore(digits) != text:
        raise ValueError("Spelling round trip failed")
    return {"schema": "nabt.written-unicode116.v1", "digits": digits, "authority": "SPELLING_ONLY"}


def restore(digits):
    if type(digits) is not list or len(digits) % 3 or any(type(x) is not int or not 0 <= x < 116 for x in digits):
        raise ValueError("Invalid scalar digits")
    chars = []
    for i in range(0, len(digits), 3):
        a, b, c = digits[i:i+3]
        n = (a * 116 + b) * 116 + c
        if n > 0x10FFFF or 0xD800 <= n <= 0xDFFF:
            raise ValueError("Not a scalar")
        chars.append(chr(n))
    return "".join(chars)


@lru_cache(maxsize=2)
def _machine(connected):
    return Machine("wasl" if connected else "waqf")


def sound(cells, mode):
    """Partition exactly along vowel-bearing cells, using the installed madd cost."""
    if mode not in MODES:
        raise ValueError("Mode")
    run = _machine(mode in ("wasl", "fasl")).analyse(cells)
    if not run.licensed:
        i = run.blocking_step
        return {"status": DEFER, "reason": run.failure_code, "blocking_step": i,
                "cells": list(run.cells), "final_state": run.final_state, "mode": mode,
                "first_blocker": run.trace[i].as_dict() if i is not None else None}
    q = run.final_state
    if mode == "fasl" and not (1 <= q <= 4 or 6 <= q <= 34 or 67 <= q <= 95):
        return {"status": DEFER, "reason": "SEPARATOR"}
    shapes, cuts = [], []
    for pos, step in enumerate(run.trace):
        if step.cell % 4 < 3:
            shapes.append("CV")
            cuts.append([pos, pos+1])
        else:
            if not shapes:
                raise ValueError("Law admits a closed onset")
            shapes[-1] += "C" if step.weight_delta else "V"
            cuts[-1][1] += 1
    if not shapes or not set(shapes) <= SIX or tuple(x for i, j in cuts for x in run.cells[i:j]) != run.cells:
        raise ValueError("Lossy or unclassified sound analysis")
    return {"status": "SOUND_SHAPE_ONLY", "mode": mode, "shapes": shapes, "cell_spans": cuts,
            "weight": run.consonant_weight, "cells": list(run.cells)}


def _diagnose(text, mode):
    """Try a marked citation only. Never infer a missing case or a performance."""
    try:
        return dict(sound(parse_word(text), mode), projection="STRICT_A116")
    except NabtError as error:
        if error.code == "RESOURCE_LIMIT":
            raise ResourceLimit("Too many sound cells") from error
        failure = {"status": DEFER, "reason": error.code}
    if failure["reason"] not in {"MISSING_VOCALIZATION", "UNSUPPORTED_ORTHOGRAPHY"}:
        return failure
    # Reuse the bounded document reader, excluding its pausal, tanwin, article
    # and taa-marbuta conventions. An unmarked letter must be a matching madd.
    try:
        rows = lexicon._read(text)
    except NabtError:
        return failure
    if not rows or rows[0][0] == "ا":
        return failure
    previous = ""
    for letter, mark, doubled in rows:
        if letter in "ةىٱآ" or mark in ("ً", "ٌ", "ٍ"):
            return failure
        if not mark and (doubled or (previous, letter) not in
                         {("َ", "ا"), ("ِ", "ي"), ("ُ", "و")}):
            return failure
        previous = mark
    try:
        candidate = lexicon.cells(text)
    except ValueError:
        return failure
    return dict(sound(candidate, mode), projection="MARKED_CITATION_ONLY",
                strict_failure=failure["reason"])


def _evidence(book, ids):
    """Withdrawal has global meaning within a request, including aliases."""
    links = book["withdrawals"]
    aliases = book["aliases"]
    def expand(seeds):
        seen, todo = set(), list(seeds)
        while todo:
            k = todo.pop()
            if k in seen:
                continue
            seen.add(k)
            todo.extend(links.get(k, []))
            if k in aliases:
                todo.append(aliases[k])
        return seen
    gone = expand(ids)
    gone.update(k for k, v in aliases.items() if v in gone)
    return gone


def _vector(r, query, rule_live):
    d, q = set(r["parts"]), set(query)
    return [bool(q) and d == q, bool(q) and q < d,
            rule_live and len(query) == 1 and query[0] in r["mental"] and query[0] not in d]


def _lexical(book, form, mode, left, query, gone, known):
    spec = form["modes"][mode]
    if left != spec["left"]:
        return None, [], ["LEFT_CONTEXT_REQUIRED" if spec["left"] else "UNEXPECTED_CONTEXT"]
    cells = spec["cells"]
    path = sound(cells, mode)
    number = encode_cells(cells)
    if path["status"] != "SOUND_SHAPE_ONLY" or str(number) != spec["address"] or list(decode_number(number)) != cells:
        raise ValueError("Carrier is inconsistent with the installed law")
    needs = set(spec["requires"]) | {"law/A116"}
    known.update(needs)
    carrier = dict(path, form=form["id"], left=left, address=str(number),
                   alphabet=ALPHABET_ID, requires=sorted(needs), missing=sorted(needs & gone),
                   status=DEFER if needs & gone else LICENSED)
    readings, gaps = [], []
    if carrier["missing"]:
        gaps.append("CARRIER_SUPPORT_WITHDRAWN")
    for key in form["senses"]:
        r = book["senses"][key]
        move = book["transfers"].get(key)
        req = needs | set(r["requires"])
        if r["form"] != form["id"]:
            req.add("bind." + form["id"] + "." + key)
        if move:
            req.update(move["requires"])
        rule = "rule." + key
        known.update(req)
        if r["mental"]:
            known.add(rule)
        missing = sorted(gone & req)
        mental = r["mental"] if rule not in gone else []
        if missing:
            gaps.append("READING_SUPPORT_WITHDRAWN")
        if rule in gone and r["mental"]:
            gaps.append("MENTAL_RULE_WITHDRAWN")
        readings.append(dict(sense=key, status=DEFER if missing else LICENSED,
            scope=r["scope"], genus=r["path"], kind=r["kind"], parts=r["parts"],
            qualities=r["qualities"], powers=r["powers"], mental=mental,
            refs=r["refs"], requires=sorted(req), missing=missing, transfer=move,
            vector=None if missing else _vector(r, query, rule not in gone)))
    return carrier, readings, gaps


def _usage(book, frame, gone, known):
    route = frame["route"]
    roles = book["required"][route]
    support = {n: set() for n in roles}
    objections, req = set(), {"law/A116"}
    for key in (frame["source"], frame["goal"]):
        if key in book["senses"]:
            req.update(book["senses"][key]["requires"])
    known.update(req)
    for row in frame["receipts"]:
        ref, role = row["ref"], row["role"]
        known.update([ref, *row["deps"]])
        if not row["positive"]:
            objections.add(role)  # Retained until a reviewed revision, even on withdrawal.
        elif ref not in gone and not gone.intersection(row["deps"]):
            support[role].add(ref)
    a, b = frame["focus"], frame["cue"]
    words = frame["words"]
    shape = (frame["source"] != frame["goal"] and frame["target"] and frame["base"]
             and 0 <= a < len(words) and words[a] == frame["base"] and all(words))
    if route == "shared":
        shape = shape and frame["target"] == frame["base"]
        pair = "primaryA", "primaryB"
    else:
        shape = shape and 0 <= b < len(words) and a != b
        pair = "relation", "excludes"
    seq = [c for part in words for c in part]
    if sound(seq, "wasl")["status"] != "SOUND_SHAPE_ONLY":
        raise ValueError("Invalid usage cells")
    missing = sorted(k for k in roles if not support[k])
    if not shape:
        missing.append("OCCURRENCE_OR_FORM")
    for i, j in (("dictionaryA", "dictionaryB"), pair):
        if not any(x != y for x in support[i] for y in support[j]):
            missing.append("DISTINCT_" + i + "_" + j)
    missing.extend(sorted(req & gone))
    status = CONFLICT if objections else DEFER if missing else LICENSED
    return dict(frame, status=status, missing=missing, objections=sorted(objections),
                requires=sorted(req), utterance_address=str(encode_cells(seq)),
                authority_scope="ATTRIBUTED_ANALYSIS_ONLY")


def evaluate(payload):
    p = validate(payload)
    return _evaluate(p, _load())


def _evaluate(p, book):
    text, mode = p["text"], p.get("mode", "ibtida")
    form = book["forms"].get(text)
    gone, known = _evidence(book, p.get("withdraw", [])), set()
    carrier, readings, gaps, applications = None, [], [], []
    if form:
        carrier, readings, gaps = _lexical(book, form, mode, p.get("left", ""), p.get("query", []), gone, known)
    else:
        gaps.append("NO_EXACT_REGISTERED_FORM")
    if "authority" in p:
        for frame in book["usage"]:
            if (frame["text"], frame["authority"], frame["scene"]) == (text, p["authority"], p["scene"]):
                applications.append(_usage(book, frame, gone, known))
        if not applications:
            gaps.append("NO_BOUND_USAGE_WITNESS")
        elif any(a["status"] != LICENSED for a in applications):
            gaps.append("USAGE_UNRESOLVED")
    if any(item not in known and book["aliases"].get(item) not in known and
           not any(book["aliases"].get(k) == item for k in known) for item in p.get("withdraw", [])):
        raise ValueError("Unrecognized or unrelated withdrawal")
    common = None
    if readings:
        first = readings[0]["vector"]
        if first and any(first) and all(r["vector"] == first for r in readings):
            common = first
        if len(readings) > 1:
            gaps.append("READING_NOT_SELECTED")
        if p.get("query") and common is None:
            gaps.append("NO_COMMON_INDICATION")
    diagnostic = None
    if not form and not p.get("left"):
        diagnostic = _diagnose(text, mode)
    if "authority" in p:
        outcomes = {a["status"] for a in applications}
        status = CONFLICT if CONFLICT in outcomes else LICENSED if outcomes == {LICENSED} else DEFER
    else:
        status = LICENSED if readings and all(r["status"] == LICENSED for r in readings) else DEFER
        if p.get("query") and common is None:
            status = DEFER
    ids = {book["aliases"].get(x, x) for x in known} | known
    evidence = {x: book["refs"][x] for x in sorted(ids) if x in book["refs"]}
    return deepcopy(dict(schema="nabt.takmil.result.v1", status=status, text=text, law_sha256=PIN,
        source_sha256=sha256(text.encode()).hexdigest(), written=written(text),
        carrier=carrier, sound_diagnostic=diagnostic, readings=readings, applications=applications,
        evidence=evidence, common_vector=common, chosen=None, withdraw=sorted(p.get("withdraw", [])),
        gaps=sorted(set(gaps)), scope="REGISTERED_PROFILES_OR_ATTRIBUTED_USE",
        world_truth_established=False, neural_selection_permitted=False, all_arabic_complete=False))

def project_document(terms, withdrawals):
    """Run the installed lexical calculation at exact citation boundaries.

    Each observed term is treated in isolation. A lexical answer cannot certify
    syntax, a contextual reading or identity of an individual in a document.
    """
    book = _load()
    known, gone = set(), _evidence(book, withdrawals)
    index = {}
    for surface in book["forms"]:
        index.setdefault(bare(surface), []).append(surface)
    totals = {"terms": len(terms), "registered": 0, "live": 0, "ambiguous": 0,
              "spelling_only": 0, "unregistered": 0}
    for t in terms:
        word = t["surface"]
        form = book["forms"].get(word)
        if form is None:
            candidates = index.get(bare(word), [])
            totals["spelling_only" if candidates else "unregistered"] += 1
            t["takmil"] = {"status": DEFER, "lookup_only": candidates}
            continue
        totals["registered"] += 1
        path, senses, _ = _lexical(book, form, "ibtida", "", [], gone, known)
        profiles = []
        for s in senses:
            r = book["senses"][s["sense"]]
            answers = None
            if s["status"] == LICENSED:
                targets = [r["parts"], [r["parts"][0]], *([x] for x in r["mental"])]
                answers = [{"target": x, "vector": _vector(r, x, bool(s["mental"]))} for x in targets]
            profiles.append({"sense": s["sense"], "missing": s["missing"], "status": s["status"],
                             "indications": answers})
        ready = all(s["status"] == LICENSED for s in senses)
        totals["live"] += int(ready)
        totals["ambiguous"] += int(len(senses) > 1)
        t["takmil"] = {"status": LICENSED if ready else DEFER, "carrier": path,
                       "readings": profiles, "chosen": None}
    if any(x not in known and book["aliases"].get(x) not in known for x in withdrawals):
        raise ValueError("Unexpected document lexical withdrawal")
    return dict(totals, law_sha256=PIN, scope="ISOLATED_CITATIONS_ONLY", withdraw=sorted(withdrawals))
