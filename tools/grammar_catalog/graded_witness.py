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


# Internal replay of one question over an independently retained inventory.
# This is an observation, never part of the external admission decision.
PROJECTION_LAW = "nabt.witness-projection.v1"


def project_readings(inventory, observations, live):
    """Return only a shared observed answer. Missing support keeps a slot open.

    inventory = tuple of reading IDs for one occurrence and question.
    observations[reading] = (value, tuple of nonempty witness-ID tuples).
    Each tuple is conjunctive. Separate tuples are alternatives. Caller must
    keep identity, scope and the inventory fixed across withdrawal replays.
    No selection, truth, or completeness of the supplied inventory follows.
    """
    def name(x):
        if type(x) is not str or not x.strip():
            raise ValueError("Nonempty identifiers and values required")
        return x

    def names(xs):
        if type(xs) is not tuple or len({name(x) for x in xs}) != len(xs):
            raise ValueError("Expected a tuple of distinct names")
        return set(xs)

    keys, active = names(inventory), names(live)
    if type(observations) is not dict or not {name(k) for k in observations} <= keys:
        raise ValueError("Observation outside reading inventory")
    supported, unresolved = {}, []
    for key in inventory:
        if key not in observations:
            unresolved.append(key)
            continue
        row = observations[key]
        if type(row) is not tuple or len(row) != 2 or type(row[1]) is not tuple:
            raise ValueError("Invalid reading observation")
        value, paths = row
        name(value)
        usable = False
        for path in paths:
            if not path:
                raise ValueError("Empty witness path")
            if names(path) <= active:
                usable = True
        if usable:
            supported[key] = value
        else:
            unresolved.append(key)
    values = set(supported.values())
    if not keys:
        state = "EMPTY"
    elif len(values) > 1:
        state = "DIVERGENT"
    elif unresolved:
        state = "OPEN"
    else:
        state = "COMMON"
    return {"law": PROJECTION_LAW, "authority": "NONE", "status": state,
            "answer": next(iter(values)) if state == "COMMON" else None,
            "unresolved": unresolved, "observed": supported}


# Internal observation of the same A116 owner. It cannot activate a stage.
AWZAN_LAW = "nabt.awzan.lineage.v15"


def contact_path(cell):
    """An ordered refinement, not the concatenation of place bits and mark."""
    from nabt.alphabet import cell_parts
    from .graded_segments import PLACE, GROUPS
    letter, state = cell_parts(cell)
    place = PLACE[letter]
    slot = GROUPS[place].index(letter)
    return (place, slot, state)


def from_contact(place, slot, state):
    from nabt.alphabet import cell_id
    from .graded_segments import GROUPS
    if (_nat(place) >= len(GROUPS) or _nat(slot) >= len(GROUPS[place])
            or _nat(state) >= 4):
        raise ValueError("No point in that fiber")
    return cell_id(GROUPS[place][slot], state)


def lineage_chain(cells):
    """Return all refinements and preserve every position, even when it repeats."""
    from nabt.alphabet import validate_cells
    from nabt.machine import Machine, DEAD_STATE
    from .graded_segments import atom_role
    data = validate_cells(cells)
    machine = Machine()
    start, n, rows = 0, 0, []
    for i, a in enumerate(data):
        g, k, h = contact_path(a)
        if from_contact(g, k, h) != a:
            raise ValueError("Contact mismatch")
        q, delta = machine.transition(start, a)
        role = None if q == DEAD_STATE else atom_role(a, delta)
        rows.append((i, format(a, "07b"), g, k, h, start, role, q))
        n = 116 * n + a + 1
        start = q
    if encode_cells(data) != n or decode_number(n) != data:
        raise ValueError("Sequence mismatch")
    return {"law": AWZAN_LAW, "observations": tuple(rows), "address": n,
            "authority": "NONE"}


def bound_sites(live, spelling, root, role):
    """Exact site IDs include work, edition and position. No cross-site joins."""
    def sites(rows):
        if type(rows) is not tuple:
            raise ValueError("Expected a tuple of coordinates")
        for coord in rows:
            if type(coord) is not tuple or len(coord) != 3:
                raise ValueError("Expected a qualified coordinate")
            for field in coord:
                _nat(field)
        if len(set(rows)) != len(rows):
            raise ValueError("Repeated coordinate")
        return set(rows)
    groups = [sites(xs) for xs in (live, spelling, root, role)]
    return tuple(sorted(set.intersection(*groups)))


def cell_signature(cell):
    """The finite, categorical traits of this installation, in A116 order."""
    from nabt.alphabet import cell_parts
    c, h = cell_parts(cell)
    flow = ("ءقكجطتدب", "هغخحشصضزسظثذف", "ع", "ل", "نم", "ر", "وي", "ا")
    group, = (i for i, letters in enumerate(flow) if c in letters)
    return (contact_path(cell)[0], int(c in "هحخكشستصثف"), group, int(c in "صضطظ"), h)


def matching_cells(profile):
    """None leaves a question open. Empty means a conflict with this table."""
    if type(profile) is not tuple or len(profile) != 5:
        raise ValueError("Five coordinates required")
    for v, n in zip(profile, (15, 2, 8, 2, 4)):
        if v is not None and _nat(v) >= n:
            raise ValueError("Trait outside the configured inventory")
    return tuple(a for a in range(116)
                 if all(v is None or v == z for v, z in zip(profile, cell_signature(a))))
