"""Question and condition variables in the bounded reference-clause reader.

The opening operator introduces a typed gap, never an answer or an entity.
Only the declared local templates assign a slot. The residual frame keeps
its own issues, argument readings, source coordinates and unassigned material.
"""

from tools.evidence_lifecycle_v1 import ResourceLimit

from ..operations import exact_terms
from .clause import _Token, _extended_verbs, _flag, _noun, is_verb, parse_clause
from .lexicon import PROFILES, lookup
from .proof import DEFER
from .reference_forms import readings
from .reference_syntax import free_family
from .relative import _object_reading

LAW = "nabt.document116.open-variable.v1"
_DOMAINS = {
    "person": {"من"},
    "object": {"ما", "ماذا", "مهما"},
    "place": {"أين", "أينما", "حيثما"},
    "time": {"متى", "أيان", "إذا"},
    "numeric": {"كم"},
    "state": {"كيف", "كيفما"},
    "place_or_state": {"أنى"},
}


def _variable_role(c, domain):
    if domain in {"time", "place"}:
        return ("ظرف زمان" if domain == "time" else "ظرف مكان"), "نصب"
    if domain == "state":
        return ("حال", "نصب") if c["verb"] else ("خبر مقدم", "رفع")
    if domain in {"object", "person"}:
        actor = c["subject"]
        if c["voice"] == "nominal" and actor:
            return "خبر مقدم", "رفع"
        if not actor and not c["verb"] and c["phrases"] and not c["unassigned"]:
            return "مبتدأ", "رفع"
        if actor and actor.get("implicit") and actor["pronoun_form"] in {"هو", "هي"} and domain == "person":
            return "مبتدأ", "رفع"
        if actor and c["verb"] and not c["objects"]:
            form = c["verb"].get("reading")
            key = _Token(form, 0).key if form else ""
            if any(e.form == form and e.maximum for e in _extended_verbs().get(key, ())):
                return "مفعول به مقدم", "نصب"
    return "محل غير متعيّن", None


def parse_variable(text, offset, question):
    """Recognize an initial operator. The caller retains the complete part."""
    if type(text) is not str or type(offset) is not int or offset < 0 or type(question) is not bool:
        raise ValueError("Invalid variable source, offset or question flag")
    if len(text) > 65536:
        raise ResourceLimit("Variable source budget")
    terms = exact_terms(text)
    if len(terms) > 512 or any(len(t["surface"]) > 128 for t in terms):
        raise ResourceLimit("Variable term budget")
    if len(terms) < 2:
        return None
    a, b = terms[0]["codepoint_span"]
    start = terms[1]["codepoint_span"][0]
    gap = text[b:start]
    if text[:a].strip() or not gap.isspace() or any(ch in gap for ch in "\r\n\u2028\u2029"):
        return None
    marker = _Token(terms[0]["surface"], offset + a, references=True)
    domain = next((name for name, keys in _DOMAINS.items() if marker.key in keys), None)
    if not domain:
        return None
    asked = question or text.rstrip().endswith(("؟", "?"))
    family = "interrogative" if asked else "conditional"
    choices = readings(marker.raw, family)
    if not choices or (marker.key == "ما" and not asked):
        return None
    first = _Token(terms[1]["surface"], offset + start, references=True)
    verbal = is_verb(first.raw, references=True)
    # Without a distinguishing vowel or frame, preserve the existing مِنْ
    # reading before a nominal. Never strip the preposition from its object.
    if marker.key == "من" and not marker.mark(0) and not verbal and first.key not in {"في", "عند", "على"}:
        identity_question = asked and len(terms) == 2 and (
            free_family(first) or any(PROFILES[k]["group"] == "name" for k in lookup(first.raw))
        )
        if not identity_question or first.mark() in {"ِ", "ٍ"}:
            return None
    if not asked and not verbal:
        return None

    # Reuse the same bounded object probe as the relative-clause reader,
    # e.g. من قرأ الدرس where the unmarked lesson is a possible patient.
    patient = domain == "person" and verbal and len(terms) == 3 and _object_reading(
        [first, _Token(terms[2]["surface"], offset + terms[2]["codepoint_span"][0], references=True)]
    )
    c = parse_clause(
        text[start:], offset + start, references=True, relative_object=patient,
        condition_jussive=not asked and marker.key != "إذا",
    )
    if (
        asked and len(terms) == 2 and not verbal and (lookup(first.raw) or free_family(first))
        and not c["phrases"] and not c["markers"] and c["unassigned"] == [dict(surface=first.raw, span=first.span)]
    ):
        # The missing predicate of the isolated noun is supplied by the
        # question. Recheck it as a nominative and retain any case violation.
        c.update(unassigned=[], issues=[], status="OK", action="استقرار" if domain in {"time", "place"} else "إسناد")
        c["subject"] = _noun(c, first, "مبتدأ مؤخر", "رفع")
    role, slot = _variable_role(c, domain)
    if role == "مبتدأ" and c["phrases"] and not c["verb"] and not c["subject"]:
        c["action"] = "استقرار"
        c["issues"] = [item for item in c["issues"] if item != "لا إسناد مستقل"]
    variable = dict(
        law=LAW, surface=marker.raw, span=marker.span, family=family, domain=domain,
        role=role, slot=slot, grammar=choices[0]["grammar"], operator_readings=choices,
        alternatives=[row for f in ("relative", "interrogative", "conditional", "time")
                      if f != family for row in readings(marker.raw, f)],
    )
    if role == "مبتدأ" and c["subject"] and c["subject"].get("implicit"):
        # The resumptive position of من خرج is bound by the question itself.
        # Do not submit another, unrelated missing pronoun for resolution.
        variable["predicate_role"] = c["subject"]["role"]
        variable["return_span"] = c["subject"]["span"]
        c["subject"] = None
    if marker.key == "ما":
        variable["alternative_mode"] = "negation"
    if marker.key == "من" and not marker.mark(0):
        variable["alternative_mode"] = "preposition"
    c.update(variable=variable, question=asked, mode="question" if asked else "conditional")
    _flag(c, DEFER, "OPEN_QUESTION_VARIABLE" if asked else "OPEN_CONDITIONAL_VARIABLE")
    return c
