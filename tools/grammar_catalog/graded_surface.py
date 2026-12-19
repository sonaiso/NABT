"""One-word A116 proposals with reversible alignment to the exact written source.

The mode controls the ending at an independent word onset. The installed
acquisition owner is retained, even when an illustrative lexical projection is
available for a deferred spelling. No projection licenses an Arabic reading.
"""
from hashlib import sha256

from nabt.alphabet import ALPHABET_ID, parse_word, render_word
from tools import aligned_acquisition as aligned, connected_acquisition_v3 as article
from tools.lexical_training.ntp_recursive import MAX_CELLS

SCHEMA = "nabt.graded-surface.v1"
# Author profiles for exact forms listed in nabt.discourse_reader. These are
# hypotheses about pronunciation, not assertions by the discourse reader.
# Each output segment corresponds to one original grapheme (possibly silent).
_PROFILES = {
    "هَذَا": ("هَاْ", "ذَ", "اْ"),
    "هَذِهِ": ("هَاْ", "ذِ", "هِ"),
    "ذَلِكَ": ("ذَاْ", "لِ", "كَ"),
    "هَؤُلَاءِ": ("هَاْ", "ءُ", "لَ", "اْ", "ءِ"),
    "أُولَئِكَ": ("ءُ", "", "لَاْ", "ءِ", "كَ"),
    "الَّذِي": ("ءَ", "لْلَ", "ذِ", "يْ"),
    "الَّتِي": ("ءَ", "لْلَ", "تِ", "يْ"),
    "الَّذِينَ": ("ءَ", "لْلَ", "ذِ", "يْ", "نَ"),
}


def _kwargs(digest, mode):
    return {"source_id": digest, "scope": SCHEMA, "ending": mode}


def _hypothesis(text, mode, pieces):
    # Only these explicit spellings share a proposed expansion. Never normalize
    # the retained source, infer a missing vowel, or modify the owner's pieces.
    key = text.replace("لَّ", "لَّ")
    if key == "أُولَٰئِكَ":
        key = "أُولَئِكَ"
    if key in _PROFILES:
        segments = _PROFILES[key]
        if mode == "waqf" and not segments[-1].endswith("ْ"):
            segments = (*segments[:-1], segments[-1][:-1] + "ْ")
        return "AUTHORED_LEXICAL_PROJECTION", [list(parse_word(x)) if x else [] for x in segments]
    if (any(p["raw"] == "آ" for p in pieces) and
            all(p["status"] == "LICENSED" or p["raw"] == "آ" for p in pieces)):
        return "AUTHORED_MADDA_PROJECTION", [
            list(parse_word("ءَاْ")) if p["raw"] == "آ" else p["cells"] for p in pieces]
    return None, None


def project(text, mode="wasl"):
    """Internal proposal only. Every accepted bridge retains the original bytes."""
    report = {"schema": SCHEMA, "alphabet_id": ALPHABET_ID, "source": None,
              "mode": mode if type(mode) is str else None, "onset": "word_initial",
              "cells": None, "strict_text": None, "witnesses": [], "pending": [],
              "authority": "NONE", "native_verified": False, "semantic_rank_promoted": False}

    def stop(code, status="REJECT"):
        return dict(report, status=status, code=code,
                    pending=[code] if status == "DEFER" else [])

    if type(mode) is not str or mode not in ("waqf", "wasl"):
        return stop("INVALID_MODE")
    if type(text) is not str or not text:
        return stop("INVALID_TEXT")
    if len(text) > MAX_CELLS * 4:
        return stop("RESOURCE_LIMIT", "DEFER")
    try:
        raw = text.encode("utf-8", errors="strict")
    except UnicodeError:
        return stop("INVALID_UNICODE")
    digest = sha256(raw).hexdigest()
    report.update(source=text, source_sha256=digest)
    if any(c.isspace() or c in aligned._SEPARATORS for c in text):
        return stop("WORD_BOUNDARY_NOT_ALLOWED")

    args = _kwargs(digest, mode)
    first = aligned.propose_acquisition(text, **args)
    report["owner"] = first
    if "error" in first:
        return stop(first["error"], "DEFER" if first["status"] == "RESOURCE_EXHAUSTED" else "REJECT")
    pieces = first["pieces"]
    if first["status"] == "INVALID_INPUT":
        return stop(next(p["rule"] for p in pieces if p["status"] == "INVALID_INPUT"))
    for i, p in enumerate(pieces[:-1]):
        if any(m in p["raw"] for m in "ًٌٍ"):
            if not ("ً" in p["raw"] and i == len(pieces)-2 and pieces[-1]["raw"] in ("ا", "ى")):
                return stop("MEDIAL_TANWIN_UNSUPPORTED", "DEFER")

    if article._article_shaped(pieces):
        selected = article.propose_acquisition(text, onset="word_initial", **args)
        report["first_owner"] = first
        if "error" in selected:
            return stop(selected["error"], "DEFER")
        report["owner"] = selected["acquisition"]
        pieces = report["owner"]["pieces"]
        # Do not import a partially supplied lexical completion as marked input.
        if any(p["rule"] == "MISSING_VOCALIZATION" for p in first["pieces"]):
            return stop("MISSING_VOCALIZATION", "DEFER")

    owner = report["owner"]
    if owner["status"] == "ACQUIRED":
        parts = [p["cells"] for p in pieces]
        rule = "INSTALLED_PROPOSAL"
        pending = ["NATIVE_REPLAY"]
    elif owner["status"] == "DEFER":
        rule, parts = _hypothesis(text, mode, pieces)
        debts = list(dict.fromkeys(p["rule"] for p in pieces if p["status"] == "DEFER"))
        if parts is None:
            return dict(stop(debts[0], "DEFER"), pending=debts)
        pending = [*debts, "INDEPENDENT_PROJECTION_WITNESS"]
    else:
        return stop("INVALID_ACQUISITION")
    return _render(report, rule, parts, pending)


def _render(report, rule, parts, pending, piece_rules=None):
    """Use the owner's original byte spans, including for silent graphemes."""
    def defer(code):
        return dict(report, status="DEFER", code=code, pending=[code],
                    cells=None, strict_text=None, witnesses=[])

    raw = report["source"].encode("utf-8")
    owner = report["owner"]
    pieces = owner["pieces"]
    cells = [a for part in parts for a in part]
    if len(cells) > MAX_CELLS:
        return defer("RESOURCE_LIMIT")
    if not cells or (rule == "INSTALLED_PROPOSAL" and cells != owner["words"][0]["cells"]):
        return defer("OWNER_PAYLOAD_MISMATCH")
    witnesses = []
    byte = offset = 0
    for i, (piece, part) in enumerate(zip(pieces, parts, strict=True)):
        end = piece["byte_end"]
        if piece["byte_start"] != byte or piece["raw"].encode("utf-8") != raw[byte:end]:
            return defer("SOURCE_MISMATCH")
        if piece_rules is not None:
            witness_rule = piece_rules.get(i, piece["rule"])
        else:
            witness_rule = piece["rule"] if rule == "INSTALLED_PROPOSAL" else rule
        witnesses.append({"raw": piece["raw"], "byte_start": byte, "byte_end": end,
                          "cell_start": offset, "cell_end": offset + len(part),
                          "rule": witness_rule})
        byte, offset = end, offset + len(part)
    if byte != len(raw):
        return defer("SOURCE_MISMATCH")
    return dict(report, status="PROJECTED", code=rule, cells=cells, strict_text=render_word(cells),
                witnesses=witnesses, pending=pending)


# Same written head classes as dictionary_reading.forms. Keep the semantic
# dictionary and its downstream inference imports out of this diagnostic path.
_SUN = frozenset("تثدذرزسشصضطظلن")
_MOON = frozenset("ءأإؤئبجحخعغفقكمهوي")


def _article_hypothesis(primary, pieces, raw):
    """Keep v3's article abstention, even when v1 parsed a marked suffix."""
    if len(raw) < 4 or any(c in primary["source"] for c in "ًٌٍ"):
        return []
    pending = [*primary["pending"], "INDEPENDENT_PROJECTION_WITNESS"]
    parts = [p["cells"] for p in pieces]
    rules = {i: p["rule"] for i, p in enumerate(pieces)}
    prefix = int(raw[0] in ("وَ", "فَ"))
    if (raw[prefix:-2] == ["ا", "ل"] and raw[-2] in ("لَّ", "لَّ")
            and raw[-1] in ("هُ", "هَ", "هِ")):
        # The shadda spells the entire geminate, not a third lām. The long
        # vowel needs a lexical witness, since no alif is written after it.
        code = "CONDITIONAL_DIVINE_NAME"
        pending.extend(["DIVINE_NAME_LEXICON_REQUIRED", "OMITTED_ALIF_REQUIRED",
                        "HAMZAT_WASL_REQUIRED", "LAM_ASSIMILATION_REQUIRED"])
        if prefix:
            pending.append("PREFIX_SEGMENTATION_REQUIRED")
        final = raw[-1] if primary["mode"] == "wasl" else "هْ"
        parts[prefix:] = [([] if prefix else list(parse_word("ءَ"))), [],
                          list(parse_word("لْلَاْ")), list(parse_word(final))]
        rules.update({prefix: "CONDITIONAL_SILENT_WASL" if prefix else "CONDITIONAL_ARTICLE_ONSET",
                      prefix + 1: "CONDITIONAL_ASSIMILATED_LAM",
                      prefix + 2: "CONDITIONAL_GEMINATE_WITH_OMITTED_ALIF",
                      prefix + 3: "CONDITIONAL_DIVINE_NAME_ENDING"})
    else:
        pending.append("DEFINITE_ARTICLE_AND_NOUN_EVIDENCE_REQUIRED")
        if any(p["status"] != "LICENSED" for p in pieces[2:]):
            return []
        if raw[:2] == ["لِ", "ل"]:
            pending.extend(["PREFIX_SEGMENTATION_REQUIRED", "CONTRACTED_ARTICLE_REQUIRED"])
            code = "CONDITIONAL_CONTRACTED_SUN_ARTICLE"
        elif raw[0] == "ا" and primary["code"] == "ARTICLE_READING_NOT_LICENSED":
            pending.append("HAMZAT_WASL_REQUIRED")
            rules[0], parts[0] = "CONDITIONAL_ARTICLE_ONSET", list(parse_word("ءَ"))
            code = "CONDITIONAL_SUN_ARTICLE"
        else:
            return []
        if raw[1] == "ل" and raw[2][0] in _SUN and pieces[2]["rule"] == "SHADDA":
            pending.append("LAM_ASSIMILATION_REQUIRED")
            rules[1], parts[1] = "CONDITIONAL_ASSIMILATED_LAM", []
        elif raw[1] == "لْ" and raw[2][0] in _MOON and pieces[1]["status"] == "LICENSED":
            code = "CONDITIONAL_MOON_ARTICLE"
        else:
            return []
    candidate = _render(primary, code, parts, pending, rules)
    return [candidate] if candidate["status"] == "PROJECTED" else []


def alternatives(proposal):
    """Conditional readings only. The primary projection and its owner survive unchanged.

    A following sukūn (including the first half of a geminate) can expose
    ambiguity between written madd and an elided onset after a proclitic.
    A successful syllable trace cannot distinguish the lexical readings.
    """
    if not isinstance(proposal, dict) or proposal.get("code") not in (
            "INSTALLED_PROPOSAL", "PLURAL_ALIF_REQUIRED", "MADDA_REQUIRED",
            "LONG_VOWEL_CONTEXT_REQUIRED", "MAQSURA_CONTEXT_REQUIRED",
            "ARTICLE_READING_NOT_LICENSED", "MISSING_VOCALIZATION",
            "ORTHOGRAPHIC_LEXICON_REQUIRED"):
        return []
    # Recompute from the original text before reusing any spans or cell values.
    primary = project(proposal.get("source"), proposal.get("mode"))
    if primary != proposal:
        return []
    pieces = primary.get("first_owner", primary["owner"])["pieces"]
    if len(pieces) < 3:
        return []
    raw = [p["raw"] for p in pieces]
    if "first_owner" in primary or primary["code"] == "MISSING_VOCALIZATION":
        return _article_hypothesis(primary, pieces, raw) if primary["status"] == "DEFER" else []
    parts = [p["cells"] for p in pieces]
    rules, codes = {}, []
    pending = list(primary["pending"]) if primary["status"] == "DEFER" else []
    last = len(pieces) - 1

    if (len(pieces) > 3 and raw[0] in ("وَ", "فَ") and raw[1] == "ا"
            and pieces[1]["rule"] == "LONG_VOWEL"
            and (raw[2][1:] == "ْ" or pieces[2]["rule"] == "SHADDA")):
        rules[1], parts[1] = "CONDITIONAL_SILENT_WASL", []
        codes.append("HAMZAT_WASL")
        pending.extend(["PREFIX_SEGMENTATION_REQUIRED", "HAMZAT_WASL_REQUIRED",
                        "LEXICAL_OR_IMPERATIVE_EVIDENCE_REQUIRED"])
    elif (len(pieces) > 3 and raw[:3] == ["بِ", "ا", "لْ"] and raw[3][0] in _MOON
          and not any(c in primary["source"] for c in "ًٌٍ")
          and pieces[1]["rule"] == "LONG_VOWEL_CONTEXT_REQUIRED"):
        rules[1], parts[1] = "CONDITIONAL_SILENT_WASL", []
        codes.append("PREFIXED_ARTICLE")
        pending.extend(["PREFIX_SEGMENTATION_REQUIRED", "HAMZAT_WASL_REQUIRED",
                        "DEFINITE_ARTICLE_AND_NOUN_EVIDENCE_REQUIRED"])

    if (pieces[-1]["rule"] == "PLURAL_ALIF_REQUIRED" and raw[-2:] == ["و", "ا"]
            and pieces[-2]["rule"] == "LONG_VOWEL"):
        if raw[0] == "آ" and pieces[0]["rule"] == "MADDA_REQUIRED":
            rules[0], parts[0] = "AUTHORED_MADDA_PROJECTION", list(parse_word("ءَاْ"))
            codes.append("MADDA")
        rules[last], parts[last] = "CONDITIONAL_SILENT_PLURAL_ALIF", []
        codes.append("PLURAL_ALIF")
        pending.append("PLURAL_WAW_MORPHOLOGY_REQUIRED")
    elif (raw[-1] == "ى" and pieces[-1]["rule"] == "MAQSURA_CONTEXT_REQUIRED"
          and "ً" in raw[-2] and pieces[-2]["rule"] == "TANWIN_WASL"):
        # The ordinary tanwīn owner treats only a support ا as word-final.
        # At pause keep the vowel but replace the proposed nūn by long alif.
        rules[last], parts[last] = "CONDITIONAL_SILENT_MAQSURA", []
        if primary["mode"] == "waqf":
            rules[last-1], parts[last-1] = "CONDITIONAL_TANWIN_WAQF", parts[-2][:-1]
            rules[last], parts[last] = "CONDITIONAL_MAQSURA_WAQF", list(parse_word("اْ"))
        codes.append("MAQSURA_TANWIN")
        pending.append("MAQSUR_NOUN_EVIDENCE_REQUIRED")

    if not rules or any(p["status"] != "LICENSED" and i not in rules
                        for i, p in enumerate(pieces)):
        return []
    pending.append("INDEPENDENT_PROJECTION_WITNESS")
    result = _render(primary, "CONDITIONAL_" + "_".join(codes), parts, pending, rules)
    return [result] if result["status"] == "PROJECTED" else []


def verify_native(text, mode="wasl"):
    """Independent integration probe. Re-run original owner(s) on the raw word."""
    proposal = project(text, mode)
    out = {"verified": False, "authority": "NONE", "owner_reply": None,
           "first_owner_reply": None, "status": proposal["status"]}
    if "owner" not in proposal or proposal["status"] == "REJECT":
        return out
    args = _kwargs(proposal["source_sha256"], mode)
    checked = aligned.acquire(text, **args)
    if "first_owner" in proposal:
        out["first_owner_reply"] = checked
        if not checked["verified"] or checked["status"] not in ("DEFER", "ACQUIRED"):
            return dict(out, status="DEFER")
        if aligned._wire(checked["acquisition"]) != aligned._wire(proposal["first_owner"]):
            return dict(out, status="DEFER")
        checked = article.acquire(text, onset="word_initial", **args)
    out["owner_reply"] = checked
    if (not checked["verified"] or checked["status"] != "ACQUIRED"
            or proposal["status"] != "PROJECTED" or proposal["code"] != "INSTALLED_PROPOSAL"
            or aligned._wire(checked["acquisition"]) != aligned._wire(proposal["owner"])):
        return dict(out, status="DEFER")
    return dict(out, status="VERIFIED_PROJECTION", verified=True)
