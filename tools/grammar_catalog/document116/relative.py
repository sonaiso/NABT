"""A bounded nominal frame with a restrictive verbal relative and a PP predicate.

The subject, object and PP cases adapt the local return discipline of
nabt.discourse_reader to document116's valency and PP slots. These are
structural hypotheses. The graph separately checks the two references.
"""

from nabt.corpus_evidence import lookup_key
from tools.evidence_lifecycle_v1 import ResourceLimit

from ..operations import exact_terms
from .agreement import agreement, features
from .clause import _VERBS, _Token, _flag, _mention, _pp_start, _split_verb, parse_clause
from .lexicon import PROFILES, lookup
from .meaning import OBJECTS
from .proof import DEFER, REJECT
from .reference_forms import readings
from .segment import bare

LAW = "nabt.document116.relative.v1"


def _object_reading(words):
    """Only try an unmarked patient in a known two-place reading."""
    if len(words) != 2:
        return False
    verb, noun = words
    if not noun.key.startswith("ال") or noun.mark():
        return False
    kinds = lookup(noun.raw)
    return len(kinds) == 1 and any(
        row.voice == "active" and not row.subject and row.maximum
        and kinds[0] in OBJECTS.get(row.action, ())
        for row in _VERBS.get(verb.key, ())
    )


def _predicate_at(words):
    """An adjacent pronominal PP may close the relative before the outer PP."""
    for i in range(3, len(words)):
        first = _pp_start(words, i)
        if not first:
            continue
        if first[0] in {"suffix", "adverb_suffix"} and i + 1 < len(words):
            other = _pp_start(words, i + 1)
            if other and other[0] in {"free", "adverb", "bound", "fixed"}:
                return i + 1
        return i
    return None


def _returns(sub):
    terms = [sub["subject"], *sub["objects"]] + [pp["target"] for pp in sub["phrases"]]
    for term in terms:
        if not term or not term["pronoun"] or term.get("person", 3) != 3:
            continue
        if term.get("implicit"):
            forms = readings(term["pronoun_form"], "independent")
        elif term.get("reference_family") in {
            "independent", "subject_suffix", "object_suffix", "genitive_suffix"
        }:
            forms = readings(term["surface"], term["reference_family"])
        else:
            continue
        third = [dict(r, gender=term.get("host_gender") or r["gender"]) for r in forms if r["person"] == 3]
        if third:
            yield term["span"], third


def _check(link, main, sub, forms):
    head = main["subject"]
    if main["status"] != "OK" or sub["status"] != "OK":
        state = REJECT if REJECT in (main["status"], sub["status"]) else DEFER
        _flag(link, state, "RELATIVE_FRAME_REQUIRED")
    if (
        len(main["phrases"]) != 1 or main["phrases"][0]["status"] != "OK"
        or main["voice"] != "nominal" or sub["voice"] not in {"active", "passive"}
        or sub["mode"] != "assert" or len(sub["phrases"]) > 1
        or any(pp["status"] != "OK" or pp["ambiguous"] for pp in sub["phrases"])
        or any(t and t.get("possessor") for t in [sub["subject"], *sub["objects"]])
    ):
        _flag(link, DEFER, "RELATIVE_SCOPE_REQUIRED")
    if not forms:
        _flag(link, REJECT, "RELATIVE_MARKS_OR_CASE")
        return
    if (
        not head or head["span"] != link["head_span"]
        or len(head["kinds"]) != 1 or head.get("possessor")
    ):
        _flag(link, DEFER, "RELATIVE_HEAD_REQUIRED")
        return
    kind = head["kinds"][0]
    if not bare(head["surface"]).startswith(("ال", "ٱل")) and PROFILES[kind]["group"] != "name":
        _flag(link, DEFER, "DEFINITE_HEAD_REQUIRED")
    if len(forms) != 1:
        _flag(link, DEFER, "AMBIGUOUS_RELATIVE_MARKER")
        return
    shape = forms[0]
    match = agreement(shape, features(kind, head))
    if match != "confirmed":
        _flag(link, REJECT if match == "conflict" else DEFER, "RELATIVE_HEAD_AGREEMENT")

    returns = list(_returns(sub))
    link["return_candidates"] = [span for span, _ in returns]
    if len(returns) != 1:
        _flag(link, DEFER, "UNIQUE_RELATIVE_RETURN_REQUIRED")
        return
    span, candidates = returns[0]
    matches = {agreement(candidate, shape) for candidate in candidates}
    if matches != {"confirmed"}:
        _flag(link, REJECT if matches == {"conflict"} else DEFER, "RELATIVE_RETURN_AGREEMENT")
    if link["status"] == "OK":
        link["return_span"] = span


def parse_relative(text, offset=0):
    """Parse one [definite head] [relative + finite clause] [PP predicate].

    The inner clause may end with one pronominal PP, as in كتب زيد به.
    Positions are half-open codepoint spans in the original document.
    """
    if type(text) is not str or type(offset) is not int or offset < 0:
        raise ValueError("Invalid relative source or offset")
    if len(text) > 65536:
        raise ResourceLimit("Relative clause source budget")
    terms = exact_terms(text)
    if len(terms) < 4:
        return None
    if len(terms) > 512 or any(len(t["surface"]) > 128 for t in terms):
        raise ResourceLimit("Relative clause term budget")
    marker_key = lookup_key(terms[1]["surface"]) or ""
    marker_shapes = readings(marker_key, "relative")
    if not marker_key.startswith("ال") or not marker_shapes:
        return None
    words = [_Token(t["surface"], t["codepoint_span"][0] + offset, references=True) for t in terms]
    head, marker = words[:2]
    if not all(w.key for w in words) or _pp_start(words, 0) or not _split_verb(words[2])[0]:
        return None
    at = _predicate_at(words)
    if at is None:
        return None
    a, b = words[2].start - offset, words[at - 1].span[1] - offset
    left, right = head.span[1] - offset, words[at].start - offset
    # Do not hide punctuation or sentence boundaries behind the relative.
    for x, y in ((left, marker.start - offset), (marker.span[1] - offset, a), (b, right)):
        if not text[x:y].isspace() or any(ch in text[x:y] for ch in "\r\n\u2028\u2029"):
            return None
    # Mask the subordinate only for the outer parser. The document retains
    # both spans and every original character, with no reindexing.
    main = parse_clause(text[:left] + " " * (right - left) + text[right:], offset, references=True)
    sub = parse_clause(text[a:b], offset + a, references=True, relative_object=_object_reading(words[2:at]))
    shapes = readings(marker.raw, "relative")
    forms = [r for r in shapes if r["slot"] in (None, "رفع")]
    grammar = marker_shapes[0]["grammar"]
    link = _mention(
        marker, "نعت للمبتدأ", grammar, pronoun=True, slot="رفع",
        sign="في محل رفع" if grammar == "مبني" else "الألف",
        pronoun_form=marker.key, reference_family="relative", law=LAW,
        head_span=head.span, subordinate_span=[a + offset, b + offset],
        return_span=None, return_candidates=[], status="OK", issues=[],
    )
    _check(link, main, sub, forms)
    if link["status"] != "OK":
        _flag(main, link["status"], "RELATIVE_LINK_REQUIRED")
    main["assumptions"].append("شبه الجملة خبر للمبتدأ خارج صلة الموصول")
    return main, sub, link
