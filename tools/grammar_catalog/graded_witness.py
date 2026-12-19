"""A116 observation transport for the existing single-word NTP owner.

The work identifier belongs to the attesting original, not an export.
The governor table and case checker remain the sole owners. No score or
lexical shape changes the licensing ledger.
"""
from dataclasses import dataclass
from itertools import product
from nabt import governors
from nabt.codec import encode_cells, decode_number

LAW = "nabt.witness-observation.v1"


def _nat(n):
    if type(n) is not int or n < 0:
        raise ValueError("Nonnegative integer required")
    return n


@dataclass(frozen=True)
class Observation:
    work: int
    edition: int
    position: int
    cells: tuple
    alternative: int
    delta: int


def pack(item):
    if type(item) is not Observation or type(item.cells) is not tuple or type(item.delta) is not int:
        raise ValueError("Expected exact observation and integer increment")
    return (_nat(item.work), _nat(item.edition), _nat(item.position), encode_cells(item.cells),
            _nat(item.alternative), item.delta)


def unpack(row):
    if type(row) is not tuple or len(row) != 6:
        raise ValueError("Bad observation")
    work, edition, pos, n, alt, delta = row
    record = Observation(work, edition, pos, decode_number(_nat(n)), alt, delta)
    if pack(record) != row:
        raise ValueError("Noncanonical observation")
    return record


def governor_windows(roles):
    """Preserve all attested guides. Case requirements are observations."""
    windows = []
    entries = governors.installed_table().entries
    for item in (roles or {}).get("alternatives", ()):
        parent = item["witness"]
        if parent["kind"] != "governor_guide":
            continue
        i = _nat(parent["row_id"])
        if not 1 <= i <= len(entries):
            raise ValueError("Unknown governor")
        e = entries[i - 1]
        if (parent["source_sha256"] != governors.EXPECTED_TABLE_SHA256 or
                (e.row_id, e.label, e.class_code) != (i, parent["label"], parent["class_code"])):
            raise ValueError("Stale governor binding")
        windows.append({"inventory": governors.LAW_ID, "row_id": i, "label": e.label,
                        "match": item["match"], "template": item["template"],
                        "assignment": governors.check_assignment(e.class_code, {}),
                        "requires": ["attested_use", "scope", "grammatical_assignment",
                                     "predicate_evidence", "speech_context"]})
    return {"schema": LAW, "candidates": windows, "activated": False, "speech_selected": False,
            "root_selected": False, "meaning_selected": False, "authority": "NONE"}


def assignment_census():
    """Each runtime row under all relevant partial assignments.

    Independently enumerate all completions and compare exact results against
    the installed checker. The separate category filter is not conflated with
    the equations. Both speech modes require independent contextual evidence.
    """
    rows = []
    table = governors.installed_table()
    for e in table.entries:
        cls = table.classes[e.class_code]
        relevant = sorted({u for alt in cls.alternatives for u, _ in alt} |
                          {u for pair in cls.links for u in pair})
        allowed = []
        for marks in product(range(4), repeat=len(relevant)):
            a = dict(zip(relevant, marks))
            if (all(a[i] == a[j] for i, j in cls.links)
                    and any(all(a[i] == v for i, v in branch) for branch in cls.alternatives)):
                allowed.append(a)
        counts = {"complete": 0, "partial": 0, "incompatible": 0}
        for marks in product((None, 0, 1, 2, 3), repeat=len(relevant)):
            a = dict(zip(relevant, marks))
            checked = governors.check_assignment(e.class_code, a)
            compatible = any(all(v is None or other[k] == v for k, v in a.items()) for other in allowed)
            satisfied = (all(a[i] is not None and a[i] == a[j] for i, j in cls.links)
                         and any(all(a[i] == v for i, v in branch) for branch in cls.alternatives))
            if compatible != bool(checked["viable"]) or satisfied != bool(checked["complete"]):
                raise ValueError("Governor projection changed")
            counts["complete" if satisfied else "partial" if compatible else "incompatible"] += 1
        rows.append({"inventory": governors.LAW_ID, "row": e.row_id, "label": e.label,
                     "class": cls.code, "implicit": e.implicit, "roles": relevant, "counts": counts,
                     "empty_constraints": not relevant, "assignments": 5**len(relevant),
                     "report": "NEEDS_USE", "insha": "NEEDS_USE"})
    return rows
