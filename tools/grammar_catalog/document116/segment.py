"""Preserve every boundary. Conjunctions separate clauses only at an admitted head."""

import re
import unicodedata as ud

from tools.evidence_lifecycle_v1 import ResourceLimit

from ..operations import exact_terms

_END = re.compile(r"[.؟?!۔…\r\n\u2028\u2029]")
_BREAK = re.compile(r"[؛;:]")
_MARKERS = {
    "ولكن": ("وَلَكِنْ", "contrast"),
    "وإذا": ("وَإِذَا", "conditional"),
    "ثم": ("ثُمَّ", "sequence"),
    "ف": ("فَ", "continuation"),
    "و": ("وَ", "coordination"),
    "أو": ("أَوْ", "alternative"),
    "لكن": ("لَكِنْ", "contrast"),
    "بل": ("بَلْ", "correction"),
    "لأن": ("لِأَنَّ", "reported_reason"),
    "لذلك": ("لِذَلِكَ", "reported_consequence"),
}
_PARTICLES = {"لن", "لم", "هل", "لا", "سوف"}
_PUNCT = re.compile(r"^[\s.؟?!۔…؛;:،,]*$")


def bare(s):
    return "".join(c for c in ud.normalize("NFC", s) if not ud.category(c).startswith("M"))


def _token(t):
    return t["codepoint_span"]


def _prefix(s):
    return 1 + len(s[1:]) - len(s[1:].lstrip("ًٌٍَُِّْ"))


def _marker_ok(raw, form):
    # A supplied mark must belong to its source carrier, including shadda.
    def marks(s):
        clusters = []
        for ch in ud.normalize("NFC", s):
            if ud.category(ch).startswith("M") and clusters:
                if ch in clusters[-1]:
                    return []
                clusters[-1].add(ch)
            else:
                clusters.append({ch})
        return clusters

    left, right = marks(raw), marks(form)
    return bool(left) and len(left) == len(right) and all(a <= b for a, b in zip(left, right))


def split(text, *, references=False):
    from .clause import is_verb as verb_candidate
    from functools import partial
    from .lexicon import cells, lookup

    is_verb = partial(verb_candidate, references=True) if references else verb_candidate
    tokens = exact_terms(text)
    if not tokens:
        raise ValueError("A document needs at least one source term")
    if len(tokens) > 512 or any(len(t["surface"]) > 128 for t in tokens):
        raise ResourceLimit("Document term budget")
    words = [bare(t["surface"]) for t in tokens]
    starts = []
    first, last, sentence = 0, 0, 0
    pending = None
    for i, token in enumerate(tokens):
        a, b = _token(token)
        gap = text[last:a]
        decimal = gap == "." and i > 0 and words[i - 1].isdecimal() and token["surface"].isdecimal()
        end = bool(_END.search(gap)) and not decimal
        hard = end or bool(_BREAK.search(gap))
        w = words[i]
        if i and (hard or (re.search("[،,]", gap) and is_verb(w))):
            if end:
                sentence += 1
            first = i
        next_head = (
            i + 1 < len(words)
            and not _END.search(text[b : _token(tokens[i + 1])[0]])
            and not _BREAK.search(text[b : _token(tokens[i + 1])[0]])
        )
        candidate = None
        if (
            w in _MARKERS
            and not (references and w == "ثم" and "َ" in token["surface"][:2])
            and next_head
            and (
                w not in {"و", "ف", "أو", "بل"}
                or i == first
                or is_verb(words[i + 1])
                or words[i + 1] in _PARTICLES
            )
        ):
            candidate = (w, a, b)
        elif (
            len(w) > 1
            and w[0] in "وف"
            and not is_verb(w)
            and (
                is_verb(w[1:])
                or w[1:] in _PARTICLES
                or (
                    i == first
                    and not lookup(w)
                    and (
                        lookup(w[1:])
                        or references and w[1:] in {"هو", "هي", "هذا", "هذه", "ذلك", "تلك", "أنا", "نحن"}
                        or w[1:]
                        in {
                            "في",
                            "من",
                            "إلى",
                            "على",
                            "عن",
                            "قبل",
                            "بعد",
                            "أمام",
                            "خلف",
                            "تحت",
                            "عند",
                            "فوق",
                            "بين",
                        }
                    )
                )
            )
        ):
            candidate = (w[0], a, a + _prefix(token["surface"]))
        if candidate and pending is None:
            key, lo, hi = candidate
            form, relation = _MARKERS[key]
            pending = dict(
                surface=text[lo:hi],
                span=[lo, hi],
                operator=form,
                cells=cells(form),
                relation=relation,
                compatible=_marker_ok(text[lo:hi], form),
            )
            first = i if hi < b else i + 1
            if hi == b:
                last = b
                continue
            a = hi
        if i == first or pending is not None:
            starts.append([a, b, sentence, pending])
            pending = None
        else:
            starts[-1][1] = b
        last = b
    if not starts or pending:
        raise ValueError("No source clause")
    if len(starts) > 64:
        raise ResourceLimit("At most 64 clause frames")
    out = []
    for i, (a, b, sid, cue) in enumerate(starts):
        prev = starts[i - 1][1] if i else 0
        nxt = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        prefix = text[prev:a]
        plain = prefix
        if cue:
            lo, hi = cue["span"]
            plain = text[prev:lo] + text[hi:a]
        issues = []
        if not _PUNCT.fullmatch(plain) or (nxt == len(text) and not _PUNCT.fullmatch(text[b:])):
            issues.append("UNASSIGNED_BOUNDARY_CONTENT")
        if not i and cue:
            issues.append("MISSING_LEFT_CLAUSE")
        out.append(
            dict(
                text=text[a:b],
                span=[a, b],
                sentence=sid,
                cue=cue,
                boundary=prefix,
                boundary_issues=issues,
                question=bool(re.search(r"[؟?]", text[b:nxt])),
            )
        )
    # Question punctuation scopes over the full orthographic sentence.
    questions = {part["sentence"] for part in out if part["question"]}
    for part in out:
        part["question"] = part["sentence"] in questions
    return out
