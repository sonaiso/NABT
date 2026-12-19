"""NTP owner for progressive Arabic observation, without semantic promotion."""
from functools import lru_cache

from nabt.errors import NabtError, resource_limit
from . import graded_contacts, graded_census, graded_morphology, graded_roles, graded_segments as sg
from . import graded_surface as surface
from . import graded_bytes, graded_partial, graded_word_check, graded_witness

# Explicit order and independent premises. Absence of an exhaustive source
# certificate is not a proof that a spelling, role or sense is impossible.
STAGES = (
    ("alphabet", ("contact_classes", "carrier_mark_bijection")),
    ("cell_roles", ("context_partition", "all_cell_functions_adjudicated")),
    ("CV", ("CV", "CV_roles")),
    ("CVV", ("CVV", "CVV_roles")),
    ("CVC", ("CVC", "CVC_roles")),
    ("CVVC", ("CVVC", "CVVC_roles")),
    ("short_forms", ("pairs_exhausted", "quota_2c2v", "short_lexicon", "weak_and_doubled_readings")),
    ("closed_classes", ("builtins_before_roots", "time_and_place", "attached_and_free_roles")),
    ("terminal_clusters", ("CVCC", "CVVCC", "cluster_lexical_readings")),
    ("occurrence", ("source_projection", "native_replay", "legal_path", "context_resolution")),
    ("root", ("dictionary_closure", "root_witness", "root_derivation")),
    ("morphology", ("verbal_system", "masdar_and_nominals", "inflection_and_number", "lineages")),
    ("meaning", ("source_totality", "independent_sense_coverage", "preservation", "counterexample_audit")),
    ("training", ("independent_holdout", "retention", "baseline_improvement", "owner_release")),
)


def _ledger(supported, contradicted=frozenset()):
    """Recompute the conjunction from scratch. Negative evidence dominates."""
    out = {}
    blocked = None
    for stage, needs in STAGES:
        missing = [k for k in needs if k not in supported]
        conflict = [k for k in needs if k in contradicted]
        if blocked is None and (missing or conflict):
            blocked = stage
        out[stage] = {"passed": blocked is None, "blocked_by": blocked, "missing": missing,
                      "opposed": conflict, "observed": [k for k in needs if k in supported]}
    return out


@lru_cache(maxsize=1)
def _structural():
    c = graded_census.census()
    fibers = sg.fibers()
    facts = set()
    if len(sg.GROUPS) == 15 and {f["place_group"] for f in fibers} == set(range(15)):
        facts.add("contact_classes")
    if (len({(f["carrier"], f["mark"]) for f in fibers}) == 29 * 4
            and all(f["cell"] == 4*f["carrier_id"] + f["mark_id"] == i
                    and int(f["bits7"], 2) == i for i, f in enumerate(fibers))):
        facts.add("carrier_mark_bijection")
    if all(sorted(q for qs in f["contexts"].values() for q in qs) == list(range(97)) for f in fibers):
        facts.add("context_partition")
    for name, row in c["families"].items():
        if row["waqf"] > 0 and row["candidates"] == row["dead"] + row["rerouted_to_CVV"] + row["waqf"]:
            facts.add(name)
    if sum(r["raw"] for r in c["carrier_pairs"]["disjoint"].values()) == 116**2:
        facts.add("pairs_exhausted")
    if all(len(row) == 6 and sum(row.values()) == c["bands"]["2c"]["moving_" + mode]
           + c["families"]["CVVC"][mode] for mode, row in c["quota_2c2v"].items()):
        facts.add("quota_2c2v")
    return frozenset(facts)


def validate(inputs):
    if type(inputs) is not dict or set(inputs) != {"text", "mode"}:
        raise ValueError("Expected exactly one source token and its boundary mode")
    text, mode = inputs["text"], inputs["mode"]
    if type(mode) is not str or mode not in sg.MODES or type(text) is not str or not text:
        raise ValueError("Invalid source or boundary mode")
    if len(text) > 4 * surface.MAX_CELLS:
        raise resource_limit("Spelling exceeds the projection budget")
    text.encode("utf-8", "strict")
    if any(c.isspace() for c in text):
        raise ValueError("Exactly one word is required")
    return text, mode


def _reading(proposal, mode):
    shape = None
    status = proposal["status"]
    syllables = []
    if status == "PROJECTED":
        shape = sg.inspect(proposal["cells"], mode)
        status = ("UNLICENSED_SHAPE" if not shape["admitted"] else
                  "SEGMENTED" if proposal["code"] == "INSTALLED_PROPOSAL" else "HYPOTHESIS")
        for part in shape["syllables"]:
            left, right = part["cell_span"]
            # Shadda can be shared by two syllables. Zero-width pieces
            # (silent spelling) stay in the complete alignment only.
            indices = [i for i, w in enumerate(proposal["witnesses"])
                       if max(left, w["cell_start"]) < min(right, w["cell_end"])]
            syllables.append(dict(part, witness_indices=indices))
    return {"projection": proposal, "status": status, "path": shape, "syllables": syllables}


def _observe(reader, text):
    try:
        return reader(text)
    except NabtError as exc:
        return {"status": "DEFER", "pending": [exc.code]}
    except ValueError as exc:
        if str(exc) != "Expected one complete written occurrence":
            raise
        return {"status": "DEFER", "pending": ["UNSUPPORTED_WRITTEN_OCCURRENCE"]}


def execute(inputs):
    text, mode = validate(inputs)
    primary = surface.project(text, "waqf" if mode == "waqf" else "wasl")
    reading = _reading(primary, mode)
    others = [_reading(p, mode) for p in surface.alternatives(primary)]
    facts = set(_structural())
    opposed = set()
    if primary["code"] == "INSTALLED_PROPOSAL":
        facts.add("source_projection")
        if primary["native_verified"]:
            facts.add("native_replay")
        (facts if reading["path"]["admitted"] else opposed).add("legal_path")
    # The written spelling, never the projection or the first candidate,
    # is independently observed by both owners even when the shape fails.
    roles = morph = None
    if primary["status"] != "REJECT" and primary["code"] != "RESOURCE_LIMIT":
        roles = _observe(graded_roles.lookup, text)
        morph = _observe(graded_morphology.observe, text)
    contact = (graded_contacts.review(primary, mode)
               if reading["status"] == "UNLICENSED_SHAPE" else None)
    exact_source = graded_bytes.identity(text)
    if primary["source_sha256"] != exact_source["source_sha256"]:
        raise ValueError("The source projection lost the exact address")
    masked = graded_partial.count(text)
    if masked["counts"] is not None:
        masked["counts"] = {m: str(n) for m, n in masked["counts"].items()}
    boundaries = graded_word_check.check(text)
    if boundaries[mode]["primary"]["status"] != reading["status"]:
        raise ValueError("Boundary audit disagrees with the retained owner")
    ledger = _ledger(facts, opposed)
    return dict(reading, text=text, mode=mode, schema="nabt.graded-arabic.v1",
                source_identity=exact_source, literal_marks=masked, four_modes=boundaries,
                governor_observation=graded_witness.governor_windows(roles),
                alternatives=others, contact_review=contact, roles=roles, morphology=morph, stages=ledger,
                authority="NO_SEMANTIC_PROMOTION", world_truth_established=False,
                root_licensed=ledger["root"]["passed"], complete_arabic=ledger["meaning"]["passed"],
                neural_selection_permitted=ledger["training"]["passed"])
