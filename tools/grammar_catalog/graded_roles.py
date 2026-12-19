"""Source navigation for proposed functions of one uncut Arabic spelling.

Whole templates, affix *examples* and possible word readings have separate
sources. Equal spellings are never a proof of boundaries, reference, role,
root, or even uniqueness. The installed word reader keeps its own decision.
"""
from __future__ import annotations

import ast
from hashlib import sha256
from importlib.resources import files

from nabt import governors, word_reader
from nabt.alphabet import ALPHABET_SIZE, CARRIERS, HARAKAT, cell_id, render_word
from nabt.errors import NabtError
from tools.arabic_training.sign_annotations import SOURCE_PINS
from tools.arabic_training.sign_curriculum import declared_roles

SCHEMA = "nabt.graded-role-witnesses.v1"
_AFFIX_PIN = "2e9929f28a698509f5c01721a8be396fd704527f2b7095641f725e2a59a5abf1"
_DISCOURSE_PIN = "6e8a996fd69f14193d7ac89682d69054b4865e548fa7ae81901b9280e9db921d"
_BOOKS = {**SOURCE_PINS, "mukhtar_sihah":
          "e93f4054f3cddb826a7b3fafd01eac8c4b39b25ed2d92ece7ea093b755776691"}

# These are authored spelling guides to the row numbers of the pinned table.
# The labels include metalanguage, e.g. "لام الأمر". Never compare this
# label to a word in order to decide a role or to apply a governor.
_GOVERNORS = {
    1: "إِنَّ أَنَّ كَأَنَّ لَكِنَّ لَيْتَ لَعَلَّ",
    7: "كَانَ أَصْبَحَ أَضْحَى أَمْسَى بَاتَ صَارَ ظَلَّ لَيْسَ",
    20: "ظَنَّ حَسِبَ خَالَ زَعَمَ عَدَّ جَعَلَ رَأَى وَجَدَ عَلِمَ دَرَى",
    30: "كَادَ أَوْشَكَ عَسَى طَفِقَ شَرَعَ بَدَأَ",
    36: "مِنْ إِلَى عَنْ عَلَى فِي بِ لِ كَ حَتَّى رُبَّ مُذْ مُنْذُ خَلَا عَدَا حَاشَا",
    51: "وَ فَ ثُمَّ أَوْ أَمْ بَلْ لَكِنْ حَتَّى",
    59: "لَمْ لَمَّا لَا لِ أَنْ لَنْ كَيْ إِذَنْ لِ حَتَّى فَ وَ",
    71: "إِنْ مَنْ مَا مَهْمَا مَتَى أَيْنَ أَيْنَمَا أَنَّى حَيْثُمَا كَيْفَمَا",
    81: "إِذَا لَوْ لَوْلَا لَوْمَا أَ هَلْ مَنْ مَا مَاذَا أَيُّ كَمْ كَيْفَ أَيْنَ مَتَى",
    95: "يَا أَيَا هَيَا آ وَ تَ",
}
_CLASS = ("", "kana", "inna", "zanna", "subjunctive", "jussive", "kada",
          "preposition", "conjunction", "purpose", "conditional_jussive",
          "conditional", "interrogative", "vocative")
_SPECIFIC = {59: "negative_jussive", 60: "negative_jussive", 61: "prohibition",
             62: "imperative_lam", 64: "negative_subjunctive", 69: "causal_fa",
             70: "accompaniment_waw", 99: "oath", 100: "oath"}

# Explicit authored realizations of particular examples. Declared role,
# attachment, position and interpretation obligations are preserved below.
_AFFIX_GUIDES = {
    "conjunction": "وَ فَ", "preposition": "بِ لِ كَ وَ تَ",
    "interrogative": "أَ", "future_particle": "سَ",
    "imperfect_prefix": "أَ نَ يَ تَ أُ نُ يُ تُ",
    "attached_subject_pronoun": "نَا تُمَا تُمْ تُنَّ نَ",
    "attached_object_pronoun": "نَا كُمَا كُمْ كُنَّ هُ هِ هَا هُمَا هُمْ هُنَّ",
    "attached_genitive_pronoun": "نَا كُمَا كُمْ كُنَّ هُ هِ هَا هُمَا هُمْ هُنَّ",
    "independent_pronoun": "أَنَا نَحْنُ أَنْتَ أَنْتِ أَنْتُمَا أَنْتُمْ أَنْتُنَّ هُوَ هِيَ هُمَا هُمْ هُنَّ إِيَّايَ إِيَّاكَ إِيَّاكِ",
    "attention_ha": "هَذَا هَذِهِ هَؤُلَاءِ",
    "deictic_address_kaf": "ذَلِكَ تِلْكَ", "deictic_distance_lam": "ذَلِكَ تِلْكَ",
}
# Inclusive physical lines. Vocalization and indexing of roles are authored
# pointers to these rules. They are not quotations of fully marked words.
_RULES = (
    ("qatr", 49, 52, "built_adverb", "أَمْسِ", "hijazi_usage"),
    ("qatr", 49, 52, "built_adverb", "قَبْلُ بَعْدُ", "omitted_genitive_intended"),
    ("qatr", 69, 72, "masdariyya", "مَا", "nominalized_clause"),
    ("qatr", 132, 135, "demonstrative_lexeme", "ذَا ذِي تِي تَا أُولَاءِ هَٰذَا أُولَٰئِكَ", "deictic_reference"),
    ("qatr", 137, 143, "relative_lexeme", "مَنْ مَا أَيُّ", "relative_clause_and_return_or_licensed_omission"),
    ("qatr", 137, 143, "relative_lexeme", "ذَا", "after_interrogative_man_or_ma relative_clause"),
    ("qatr", 181, 184, "negative_hijazi", "مَا", "hijazi_subject_first no_blocker"),
    ("qatr", 181, 184, "negative_poetic", "لَا", "verse indefinite_arguments"),
    ("qatr", 201, 205, "negative_genus", "لَا", "adjacent_indefinite construction"),
    ("qatr", 297, 300, "time_adverb", "يَوْمَ حِينًا أُسْبُوعًا", "governed_temporal_in"),
    ("qatr", 297, 300, "place_adverb", "أَمَامَ فَوْقَ عِنْدَ لَدَى", "governed_locative_in"),
    ("qatr", 403, 408, "negative_conjunction", "لَا", "following_affirmation coordinated_terms"),
    ("alfiyya", 823, 832, "verb_noun", "صَهْ صَهٍ مَهْ شَتَّانَ آمِينَ هَيْهَاتَ وَيْ", "stands_for_verb valency"),
    ("alfiyya", 926, 932, "prevention_by_existence", "لَوْلَا لَوْمَا", "nominal_condition consequent"),
    ("alfiyya", 926, 932, "exhortation", "لَوْلَا لَوْمَا", "explicit_or_recoverable_verb"),
    ("sibawayhi", 11429, 11431, "sound_noun", "غَاقِ حَاءِ", "sound_imitation"),
    ("sibawayhi", 18467, 18468, "time_adverb", "إِذْ", "past_time"),
)
# No root field is derived from these written forms. In particular the entry
# for دم records competing historical analyses within the same passage.
_SHORT = {"يد": ("يَد", 13883, 13885), "خد": ("خَدّ", 3387, 3387),
          "دم": ("دَم", 4172, 4175), "أخ": ("أَخ", 207, 209),
          "عم": ("عَمّ", 8651, 8651), "أب": ("أَب", 100, 102),
          "أم": ("أُمّ", 558, 559)}


def _check(ok):
    if not ok:
        raise NabtError("INSTALLED_CONTRACT_FAILED", "Role source identity differs", status="DEFER")


def _windows():
    """Replay source bytes and index only the requested spans."""
    windows = {(book, lo, hi) for book, lo, hi, *_ in _RULES}
    windows.update(("mukhtar_sihah", lo, hi) for _, lo, hi in _SHORT.values())
    result = {}
    for book, pin in _BOOKS.items():
        raw = files("nabt").joinpath("data/source_evidence", book + ".txt").read_bytes()
        _check(sha256(raw).hexdigest() == pin)
        offsets = [0]
        for line in raw.splitlines(keepends=True):
            offsets.append(offsets[-1] + len(line))
        for key in sorted(windows):
            source, lo, hi = key
            if source != book:
                continue
            _check(1 <= lo <= hi < len(offsets))
            start, end = offsets[lo - 1], offsets[hi]
            result[key] = {"kind": "passage", "source": source, "source_sha256": pin,
                           "lines": [lo, hi], "start_byte": start, "end_byte": end,
                           "span_sha256": sha256(raw[start:end]).hexdigest()}
    return result


def _discourse(windows):
    # Read only the two literal tuples without running a second discourse
    # analysis or loading its corpus. The source hash pins the field order.
    raw = files("nabt").joinpath("discourse_reader.py").read_bytes()
    _check(sha256(raw).hexdigest() == _DISCOURSE_PIN)
    fields = {"_DEMONSTRATIVES": ("demonstrative_lexeme", (132, 135), "deictic_reference"),
              "_RELATIVES": ("relative_lexeme", (137, 143), "relative_clause_and_return_or_licensed_omission")}
    for item in ast.parse(raw).body:
        if not isinstance(item, ast.Assign) or not isinstance(item.targets[0], ast.Name):
            continue
        name = item.targets[0].id
        if name in fields:
            role, lines, condition = fields.pop(name)
            for i, (form, gender, number, construction, endings) in enumerate(ast.literal_eval(item.value)):
                witness = {"kind": "discourse_paradigm", "source": "src/nabt/discourse_reader.py",
                           "source_sha256": _DISCOURSE_PIN, "table": name, "index": i,
                           "rule": windows[("qatr", *lines)]}
                yield _row(role, form, witness, [condition, "agreement"], gender=gender,
                           number=number, construction=construction, endings=list(endings))
    _check(not fields)


def _row(role, form, witness, requirements, **features):
    return {"role": role, "template": form, "witness": witness,
            "requirements": list(requirements), "features": features}


def _rows():
    policy = word_reader.replay_policy()
    for entry in policy["entries"]:
        for i, form in enumerate(entry["forms"]):
            witness = {"kind": "word_policy", "source_sha256": word_reader.EXPECTED_POLICY_SHA256,
                       "entry": entry["id"], "index": i, "rules": entry["rule_ids"]}
            yield _row(entry["id"], form["text"], witness, ["word_reader", "context"],
                       construction=entry["construction"], lexical=entry["features"])
    windows = _windows()
    yield from _discourse(windows)
    table = governors.installed_table()
    for start, forms in _GOVERNORS.items():
        for i, form in enumerate(forms.split(), start):
            entry = table.entries[i - 1]
            _check(entry.row_id == i)
            cls = table.classes[entry.class_code]
            witness = {"kind": "governor_guide", "source_sha256": governors.EXPECTED_TABLE_SHA256,
                       "row_id": i, "label": entry.label, "class_code": cls.code, "class_name": cls.name}
            yield _row(_SPECIFIC.get(i, _CLASS[cls.code]), form, witness,
                       ["independent_interpreted_source", "scope", "governor_assignment"],
                       alternatives=[[list(a) for a in branch] for branch in cls.alternatives],
                       links=[list(link) for link in cls.links])
    affixes = declared_roles()
    _check(affixes["source_sha256"] == _AFFIX_PIN)
    for d in affixes["declarations"]:
        key = d["key"]
        for form in d["examples"] + _AFFIX_GUIDES.get(key, "").split():
            if key == "tanwin":  # combining marks cannot form an independent written run
                continue
            exemplar = next((ex for ex in d["examples"] if word_reader._matches(
                word_reader._clusters(ex), word_reader._clusters(form))), None)
            _check(exemplar is not None)
            witness = {"kind": "affix_example" if form in d["examples"] else "affix_guide",
                       "source": affixes["source_path"], "source_sha256": _AFFIX_PIN,
                       "key": key, "example": exemplar, "label": d["label"]}
            yield _row(key, form, witness, d["requirements"], positions=d["positions"], layer=d["layer"])
    for book, lo, hi, role, forms, requires in _RULES:
        for form in forms.split():
            yield _row(role, form, windows[book, lo, hi], requires.split())
    for spelling, (stem, lo, hi) in _SHORT.items():
        for mark in ("", "َ", "ُ", "ِ", "ْ", "ٌ", "ٍ"):
            # No missing tanwin alif is silently supplied.
            yield _row("short_written_noun", stem + mark, windows["mukhtar_sihah", lo, hi],
                       ["lexeme", "context", "ending_or_pause", "independent_root_evidence"],
                       spelling=spelling, written_carriers=2)


def _indexed_rows():
    # The four A116 spellings are separate authored comparison guides.
    # No automatic insertion of sukun in the source or in arbitrary templates.
    long_guides = {"مَا": "مَاْ", "لَا": "لَاْ", "فِي": "فِيْ", "نَا": "نَاْ"}
    try:
        for index, row in enumerate(_rows()):
            yield {"row": index, **row, "a116_guide": long_guides.get(row["template"])}
    except (OSError, ValueError, KeyError, SyntaxError, TypeError, IndexError) as error:
        raise NabtError("INSTALLED_CONTRACT_FAILED", "Role sources could not be replayed",
                        status="DEFER") from error


def _scope():
    return {"schema": SCHEMA, "authority": "NONE", "root_licensed": False,
            "semantic_selection": False, "role_licensed": False, "complete": False}


def lookup(text: str) -> dict:
    """Find compatible examples for *one* spelling. Never infer an affix cut.

    Missing marks allow more candidate templates. Supplied marks are never
    discarded. Each hit is a source witness, so multiple hits need not mean
    multiple distinct senses. No first-hit selection or ranking is applied.
    """
    if type(text) is not str or not text:
        raise NabtError("INVALID_WORD_SOURCE", "One nonempty spelling is required")
    owner = word_reader.read_words(text)
    observed = word_reader._clusters(text)
    alternatives = []
    for row in _indexed_rows():
        form = row["template"]
        target = word_reader._clusters(form)
        if word_reader._matches(observed, target):
            match = ("EXACT_BYTES" if text == form else
                     "SAME_MARK_SETS" if word_reader._matches(target, observed)
                     else "PARTIAL_MARKING")
        elif row["a116_guide"] == text:
            match = "EXPLICIT_A116_GUIDE"
        else:
            continue
        alternatives.append({**row, "match": match})
    pending = ["independent_context_and_boundaries", "sense_selection", "root_evidence"]
    if not alternatives:
        pending.append("no_compatible_installed_template")
    if len({r["role"] for r in alternatives}) > 1:
        pending.append("multiple_role_labels")
    if any(r["match"] == "PARTIAL_MARKING" for r in alternatives):
        pending.append("missing_marks")
    return {**_scope(), "status": "DEFER", "surface": text,
            "source_sha256": owner["source_sha256"], "word_owner": owner,
            "written_carriers": len(observed), "alternatives": alternatives, "pending": pending}


def inventory(*, include_rows=False) -> dict:
    """Index explicit carrier/mark positions, never functions of isolated bits.

    A role on a longer template describes the context in which the cell
    occurred. Illustrative spellings and installed templates are counted
    separately. A missing observation is a gap, not a negative judgment.
    """
    cells = {str(i): {"surface": render_word([i]), "roles": set(), "examples": [],
                      "occurrences": 0, "installed_occurrences": 0, "standalone_roles": set()}
             for i in range(ALPHABET_SIZE)}
    rows = list(_indexed_rows())
    counts = {}
    skipped = 0
    for row in rows:
        kind = row["witness"]["kind"]
        counts[kind] = counts.get(kind, 0) + 1
        clusters = word_reader._clusters(row["template"])
        for position, (carrier, marks, _, _) in enumerate(clusters):
            # No seat folding, shadda expansion, tanwin reduction or inferred
            # long-vowel spelling here. Those need a separate surface witness.
            if carrier not in CARRIERS or len(marks) != 1 or not marks.issubset(HARAKAT):
                skipped += 1
                continue
            cell = cells[str(cell_id(carrier, HARAKAT.index(next(iter(marks)))))]
            cell["roles"].add(row["role"])
            if len(clusters) == 1:
                cell["standalone_roles"].add(row["role"])
            cell["occurrences"] += 1
            cell["installed_occurrences"] += int(kind in ("word_policy", "discourse_paradigm", "affix_example"))
            if len(cell["examples"]) < 3:
                cell["examples"].append({"row": row["row"], "position": position,
                                         "template": row["template"], "role": row["role"],
                                         "source_kind": kind})
    for cell in cells.values():
        cell["roles"] = sorted(cell["roles"])
        cell["standalone_roles"] = sorted(cell["standalone_roles"])
    missing = [int(k) for k, v in cells.items() if not v["occurrences"]]
    result = {**_scope(), "status": "DEFER", "cells": cells, "covered_cells": len(cells) - len(missing),
              "uncovered_cells": len(missing), "uncovered_ids": missing, "skipped_clusters": skipped,
              "installed_cells": sum(bool(v["installed_occurrences"]) for v in cells.values()),
              "example_limit_per_cell": 3, "witness_count": len(rows), "counts": counts,
              "role_count": len({r["role"] for r in rows}), "short_spellings": list(_SHORT),
              "pending": ["unlisted_senses", "independent_segmentation_and_context",
                          "multiword_governors_15_to_19", "tanwin_requires_host",
                          "unattested_cells", "dictionary_and_root_closure"]}
    if include_rows:
        result["rows"] = rows
    return result
