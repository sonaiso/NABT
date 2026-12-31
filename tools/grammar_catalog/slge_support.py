"""Fixed support paths. A successful calculation grants no semantic license."""
from hashlib import sha256
import json
from pathlib import Path

from .slge15 import route

DATA = Path(__file__).with_name("data") / "slge_support_v1.json"
PIN = "73e8437783356e98a6c78de8b0a223297073ff675df073d3d820f91f01a80214"
CASES = ("prior", "prior_direct", "loan", "loan_unknown", "loan_reserved")


def _minimal(sets):
    unique = set(map(frozenset, sets))
    return [sorted(s) for s in sorted(unique, key=lambda v: (len(v), sorted(v)))
            if not any(other < s for other in unique)]


def _review(paths, live, refuted):
    # Sparse U rows, with t equal to the number of distinct premises.
    # OR applies only to alternate paths for the very same output.
    result = {}
    for key, alternatives in paths.items():
        rows, gaps = [], []
        for need in _minimal(alternatives):
            if not need:
                raise ValueError("Empty proof path")
            status = route([-1 if w in refuted else int(w in live) for w in need])
            rows.append({"requires": need, "threshold": len(need), "hits": len(live.intersection(need)),
                         "status": status, "blockers": sorted(refuted.intersection(need))})
            if status != "REFUTED_ROUTE":
                gaps.append(set(need) - live)
        supported = any(row["status"] == "SUPPORTED_ROUTE" for row in rows)
        result[key] = {"paths": rows, "status": "SUPPORTED" if supported else "DEFER" if gaps else "BLOCKED",
                       "minimal_repairs": [] if supported else _minimal(gaps)}
    return result


def projection_review(acts, memberships):
    # These are presence checks on owner outputs, not a second admission gate.
    names = ("owner_reports.mantuq.speech_acts", "owner_reports.concept.domain_membership")
    live = {name for name, value in zip(names, (acts, memberships)) if value}
    return {"authority": "PROJECTION_PRESENCE_ONLY",
            "outputs": _review({"speech_acts": [[names[0]]], "domain_candidates": [[names[1]]]},
                               live, set())}


def _inputs(payload):
    if (type(payload) is not dict or set(payload) - {"case", "withdraw", "pending"}
            or payload.get("case") not in CASES):
        raise ValueError("Expected a fixed SLGE teaching case")
    raw = DATA.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Stale SLGE support matrix")
    data = json.loads(raw)
    case = payload["case"]
    plan = data[case.split("_")[0]]
    initial = {w for family in plan["paths"].values() for row in family for w in row}
    if case == "prior":
        initial.remove("direct")
    if case in ("loan_unknown", "loan_reserved"):
        initial.remove("-.حجز")
    for key in ("withdraw", "pending"):
        ids = payload.get(key, [])
        if (type(ids) is not list or len(ids) > len(initial)
                or any(type(w) is not str or w not in initial for w in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("Expected distinct installed witness IDs")
    cut = set(payload.get("withdraw", []))
    pending = set(payload.get("pending", []))
    if not pending <= cut:
        raise ValueError("An unreviewed return must refer to a withdrawal")
    return data["source_sha256"], plan, initial, cut, pending


def validate(payload):
    _inputs(payload)


def evaluate(payload):
    source, plan, initial, cut, pending = _inputs(payload)
    refuted = {"-.حجز"} if payload["case"] == "loan_reserved" else set()
    before = _review(plan["paths"], initial, refuted)
    after = _review(plan["paths"], initial - cut, refuted)
    lost = sorted(k for k in after if before[k]["status"] == "SUPPORTED"
                  and after[k]["status"] != "SUPPORTED")
    levels = []
    for ids in plan["levels"]:
        levels.append({"outputs": ids, "added": [k for k in ids if after[k]["status"] == "SUPPORTED"],
                       "unavailable": [k for k in ids if after[k]["status"] != "SUPPORTED"]})
    return {"schema": "nabt.slge.matrix.v1", "case": payload["case"], "source_sha256": source,
            "matrix_sha256": PIN, "levels": levels, "outputs": after, "lost": lost,
            "withdrawn": sorted(cut - pending), "pending_review": sorted(pending),
            "live": sorted(initial - cut), "refuted": sorted(refuted),
            "authority": "FIXED_TEACHING_CASE_ONLY", "world_truth_established": False,
            "automatic_learning": False, "external_action_authorized": False}
