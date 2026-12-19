"""Finite spelling spaces, conditional templates and retained lexical evidence.

Only the first space is exhausted here. A dictionary heading, a matching
template and even an authored sense are three different kinds of evidence.
None of them assigns that sense to the present occurrence.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from itertools import product
import json

from nabt import alphabet, derivation, nominal, words
from tools import lexical_testimony
from tools.lexical_training import verb_reading, verb_sources
from . import morphology_matrix as matrix


def _partition(letters, weak, n):
    """Count four disjoint classes. Equal final letters leave n-1 free slots."""
    size, strong = len(letters), len(set(letters) - set(weak))
    total, no_weak = size**n, strong**n
    equal = size**(n - 1) if n >= 2 else 0
    both = equal - strong**(n - 1) if n >= 2 else 0
    return {"total": total, "weak_letters": weak, "disjoint": {
        "neither": no_weak - (equal - both), "weak_only": total - no_weak - both,
        "equal_final_pair_only": equal - both, "both": both}}


def finite_spaces():
    """Alif is a written carrier but outside the radical alphabet."""
    return {f"{n}c": {
        "carrier_strings": _partition(alphabet.CARRIERS, "اوي", n),
        "radical_strings": _partition(derivation.RADICALS, "وي", n),
        "marks_per_carrier_string": len(alphabet.HARAKAT)**n,
        "raw_marked_strings": alphabet.ALPHABET_SIZE**n,
    } for n in range(1, 6)}


def _maqayis():
    edition = matrix.edition((matrix.ROOT / lexical_testimony.SOURCES["maqayis"][2]).read_bytes())
    return edition.inventory(), [b for b in edition.blocks if b.heading_status == "ROOT_HEADER_CANDIDATE"]


def _lexicon():
    # The owners cache by zero arguments. Check their pinned inputs again
    # before using those caches, including after a file has been withdrawn.
    verb_sources.checked(verb_sources.DICTIONARY,
                         "e93f4054f3cddb826a7b3fafd01eac8c4b39b25ed2d92ece7ea093b755776691")
    verb_sources.checked(verb_sources.LANE,
                         "6a82de0e56251c699aefa4e2851e5f7abe5fa4841c0edcc6249c2a98180c6989")
    return verb_sources.lexicon()


def _senses():
    rows = json.loads(verb_sources.checked(lexical_testimony.CATALOG, lexical_testimony.CATALOG_SHA))
    return [r for r in rows["senses"] if r["citation"]["work"] in ("maqayis", "lisan")]


def _sources():
    """Independently defer missing deposits. Never replace them with zero counts."""
    status = {}

    def read(name, loader):
        try:
            data = loader()
        except OSError:
            status[name] = "UNAVAILABLE"
        except ValueError:
            status[name] = "REJECTED"
        else:
            status[name] = "AVAILABLE"
            return data

    maqayis = read("maqayis", _maqayis)
    lexicon = read("mukhtar_lane", _lexicon)
    senses = read("authored_senses", _senses)
    tabs = read("matrix", lambda: matrix.workbook(matrix.sealed(matrix.BOOK)))
    definitions = read("definitions", lambda: json.loads(matrix.sealed(matrix.DEFINITIONS)))
    read("verb_rules", lambda: verb_sources.checked(verb_reading.RULES, verb_reading.RULE_SHA))
    read("studies", lambda: verb_sources.checked(verb_sources.STUDIES, verb_sources.STUDY_SHA))
    return status, maqayis, lexicon, senses, tabs, definitions


def _canonical(key):
    return all(c in derivation.RADICALS for c in key)


def _keys(keys):
    distinct = set(keys)
    aligned = [key for key in distinct if _canonical(key)]
    triples = [key for key in aligned if len(key) == 3]
    return {
        "distinct": len(distinct),
        "by_length": dict(sorted(Counter(str(len(k)) for k in distinct).items())),
        "radical_alphabet_by_length": dict(sorted(Counter(str(len(k)) for k in aligned).items())),
        "outside_radical_alphabet": len(distinct) - len(aligned),
        "triliteral_shape_classes": dict(sorted(Counter(map(verb_sources.root_type, triples)).items())),
        "triliteral_equal_final_pair": sum(k[1] == k[2] for k in triples),
    }


def _patterns(patterns):
    groups = {}
    for p in patterns:
        # Participle templates share family I, so retain their distinct ids.
        key = p["id"] if p["id"] in ("nominal.faail", "nominal.mafool") else p["family"]
        groups.setdefault(p["form"], {}).setdefault(key, []).append(p["id"])
    return groups


def _domains(patterns, maq, lex):
    """Intersect dictionary keys with each installed domain once per spelling.

    These are counts of possible inputs to the formal generator. Two
    different templates can generate the same spelling.
    """
    domains = {}
    for pattern in patterns:
        group = pattern["arity"], pattern["root_domain"]
        domains.setdefault(group, []).append(pattern)
    sources = {}
    if maq is not None:
        sources["maqayis"] = {b.heading for b in maq[1]}
    if lex is not None:
        sources["mukhtar_lane"] = set(lex[0])
    rows = []
    for (arity, domain), group in sorted(domains.items()):
        size = len(derivation.RADICALS)**arity
        if domain != "radicals28_shape_only":
            size = sum(derivation._root_ok("".join(chars), group[0])
                       for chars in product(derivation.RADICALS, repeat=arity))
        rows.append({"arity": arity, "root_domain": domain, "admissible_strings": size,
                     "template_count_by_origin": dict(Counter(p["source_kind"] for p in group)),
                     "formal_input_pairs": size * len(group),
                     "eligible_keys_by_source": {
                         name: sum(derivation._root_ok(key, group[0]) for key in keys)
                         for name, keys in sources.items()}})
    return rows


_OBLIGATIONS = (
    "ONE_AND_TWO_CARRIER_FORMS_REQUIRE_LEXICAL_ROLE_AND_UNDERLYING_ROOT_EVIDENCE",
    "UNREVIEWED_HEADINGS_HOMONYMS_AND_MISSING_DICTIONARY_SENSES",
    "ROOT_FAMILY_AND_MASDAR_SENSE_ALIGNMENT",
    "FROZEN_NOUN_LINEAGES_TIME_PLACE_AND_LEXICAL_EXCEPTIONS",
    "WEAK_GEMINATE_AND_PASSIVE_REALIZATION_BEYOND_INSTALLED_RULES",
    "CONTEXTUAL_TENSE_AGREEMENT_CASE_DIPTOTE_AND_COUNTED_NOUN",
    "COMPLETE_STANDARD_ARABIC_COVERAGE",
)


def inventory():
    """Return exact denominators of individual deposits, without summing overlapping sources."""
    status, maq, lex, senses, tabs, definitions = _sources()
    evidence = {}
    if maq is not None:
        info, blocks = maq
        evidence["maqayis"] = {**info, "candidate_spellings": _keys(b.heading for b in blocks)}
    if lex is not None:
        heads, witnesses = lex
        evidence["mukhtar_lane"] = {
            "seat_folded_keys": _keys(heads), "root_family_pairs": len(witnesses),
            "witness_rows_by_source": dict(Counter(
                w["source"] for rows in witnesses.values() for w in rows))}
        if maq is not None:
            evidence["exact_common_radical_keys"] = len(
                {b.heading for b in maq[1] if _canonical(b.heading)} & heads.keys())
    if senses is not None:
        evidence["authored_senses"] = dict(Counter(r["citation"]["work"] for r in senses))
    if status["studies"] == "AVAILABLE":
        evidence["study_rows"] = {name: sum(map(len, table.values())) for name, table in zip(
            ("root_records", "form_II", "imperative"), verb_sources.studies())}
    if status["verb_rules"] == "AVAILABLE":
        recipes = verb_reading.tables()[2]
        evidence["cell_recipes"] = {"masks": len(recipes), "rows": sum(map(len, recipes.values()))}
    if tabs is not None:
        evidence["concept_rows_by_category"] = dict(Counter(r["E"] for r in tabs["مصفوفة المفاهيم"]))
        evidence["lineage_rows"] = len(tabs["السلاسل"])
    if definitions is not None:
        evidence["definition_rows"] = len(definitions["readings"])
    law = nominal.nominal_catalog()
    numeral_rows = law["table"]["numeral_rows"]
    catalog = derivation.pattern_catalog()
    return {"alphabet_id": alphabet.ALPHABET_ID, "finite_spaces": finite_spaces(),
            "derivation_law": {k: catalog[k] for k in ("law_id", "table_sha256", "radicals", "authority")},
            "formal_templates": _patterns(catalog["patterns"]),
            "generator_domains": _domains(catalog["patterns"], maq, lex),
            "conditional_nominal_laws": {
                **{k: law[k] for k in ("genders", "numbers", "forms", "definiteness", "authority")},
                "inflection_classes": [r["label"] for r in words.installed_table()[0]],
                "numeral_rows": len(numeral_rows),
                "cardinals": sorted({r["quantity"] for r in numeral_rows})},
            "source_status": status, "evidence": evidence,
            "open_obligations": list(_OBLIGATIONS), "all_roots_enumerated": False,
            "all_senses_enumerated": False, "semantic_license": False}


def _blocks(maq, key):
    if maq is None:
        return None
    return [asdict(b) for b in maq[1] if b.heading == key]


def _matrix_rows(text, tabs, definitions):
    if tabs is None:
        return None
    matches = []
    for row in tabs["مصفوفة المفاهيم"]:
        if row["B"] != text:
            continue
        links, readings = None, None
        if definitions is not None:
            ids = {k for k, v in definitions["lineage_examples"].items() if row["A"] in v}
            links = [r["A"] for r in tabs["السلاسل"] if r["A"] in ids]
            readings = [{"heading": r["heading"], "utf8_span": [r["start"], r["stop"]]}
                        for r in definitions["readings"] if r["id"] == row["A"]]
        matches.append({"id": row["A"], "pattern": row["C"], "root": row["D"],
                        "category": row["E"], "conditions": [row.get("L"), row.get("P")],
                        "lineage_examples": links, "definition_references": readings})
    return matches


def observe(text):
    """Observe one written word without taking a root, authority or sense from the caller."""
    if type(text) is not str or not text or any(c.isspace() for c in text):
        raise ValueError("Expected one written word")
    occurrences = derivation.read_derivation(text)["occurrences"]
    if len(occurrences) != 1 or occurrences[0]["surface"] != text:
        raise ValueError("Expected one complete written occurrence")
    status, maq, lex, senses, tabs, definitions = _sources()
    patterns = occurrences[0]["candidates"]
    recipes = list(verb_reading.cell_readings(text)) if status["verb_rules"] == "AVAILABLE" else None
    rows = _matrix_rows(text, tabs, definitions)
    families = {(p["root"], p["family"]) for p in patterns if p["form"] != "nominal"}
    families.update((r["root"], r["family"]) for r in recipes or ())
    roots = {p["root"] for p in patterns} | {r for r, _ in families}
    roots.update(r["root"] for r in rows or () if _canonical(r["root"]))
    candidates = []
    for root in sorted(roots):
        candidates.append({
            "root": root,
            "weak_profile": nominal.weak_root_profile(root) if len(root) == 3 else None,
            "maqayis_blocks": _blocks(maq, root),
            "indexed_heading": lex[0].get(root) if lex is not None else None,
            "retained_sense_ids": [r["id"] for r in senses if r["root"] == root]
            if senses is not None else None,
        })
    # Literal lookup keeps short spellings visible even when no derivational
    # template applies. Do not expand shadda or restore a dropped radical.
    written = "".join(c for c in text if c not in "ًٌٍَُِّْ")
    noun = nominal.read_nominal(text)["occurrences"][0]["readings"]
    return deepcopy({
        "surface": text, "alphabet_id": alphabet.ALPHABET_ID, "source_status": status,
        "derivation_law_id": derivation.LAW_ID,
        "indexed_heading_scope": "FIRST_MUKHTAR_LANE_SPELLING_PER_HAMZA_SEAT_FOLDED_KEY",
        "written_lookup": {"key": written, "maqayis_blocks": _blocks(maq, written),
                           "authority": "LITERAL_UNMARKED_HEADING_ONLY"},
        "pattern_matches": patterns, "cell_recipes": recipes,
        "cell_scope": "PROJECTED_A116_CELLS_ONLY",
        "root_candidates": candidates, "matrix_rows": rows,
        "masdar_families": [{"root": root, "family": family, **verb_sources.masdar(root, family)}
                            for root, family in sorted(families)]
        if lex is not None and status["studies"] == "AVAILABLE" else None,
        "nominal_readings": [{k: r[k] for k in ("axes", "blockers", "declension_class",
                                                "semantic_jamid_mushtaq", "authority")} for r in noun],
        "sense_scope": "RETAINED_REFERENCES_ONLY_REQUIRES_LEXICAL_TESTIMONY",
        "open_obligations": list(_OBLIGATIONS), "root_licensed": False, "semantic_license": False,
    })
