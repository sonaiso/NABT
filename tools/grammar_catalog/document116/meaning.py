"""Hypotheses at type level, individual readiness and anaphora are different claims."""

from nabt.discourse_laws import reference_allowed

from .lexicon import PROFILES, from_cells
from .proof import DEFER, LICENSED, REJECT
from .segment import bare

PERSON = {"name", "person"}
MOTION = {"ذهاب", "سير", "خروج", "دخول", "سفر", "وصول", "عودة", "انتقال", "مجيء"}
INSTRUMENTS = {
    "كتابة": {"write", "type"},
    "فتح": {"open"},
    "قطع": {"cut"},
    "ضرب": {"hit"},
    "رسم": {"draw", "write"},
    "قياس": {"measure"},
    "حساب": {"compute", "calculate"},
    "شرح": {"display", "write"},
}
OBJECTS = {
    "كتابة": {
        "درس",
        "رسالة",
        "كتاب",
        "نص",
        "كلمة",
        "تقرير",
        "قصة",
        "جملة",
        "جواب",
        "سؤال",
        "بحث",
        "مقال",
        "واجب",
        "قصيدة",
    },
    "فتح": {"باب", "صندوق", "قفل", "نافذة", "حقيبة", "كتاب", "دفتر"},
    "قراءة": {
        "درس",
        "رسالة",
        "كتاب",
        "نص",
        "تقرير",
        "قصة",
        "ورقة",
        "جملة",
        "بحث",
        "مقال",
        "صحيفة",
        "سؤال",
        "قصيدة",
        "دفتر",
    },
    "قطع": {"خبز", "ورقة", "تفاحة", "حبل", "خشب", "قماش", "لحم", "طريق"},
    "شرب": {"ماء", "حليب", "عصير", "شاي", "قهوة"},
}
FEM = {"مريم", "هند", "فاطمة", "سلمى", "ليلى", "سارة", "هدى", "نورة", "أم", "أخت", "شمس", "دار"}
SPEECH_PERSON = {"أنا", "أنت", "نحن", "أنتم", "نا", "ك", "كم", "ي"}


def _eligible(pronoun, kind):
    name = bare(pronoun)
    if name not in {"هو", "هي", "هذا", "هذه", "ذلك", "تلك", "ه", "ها"}:
        return False
    return (name in {"هي", "هذه", "تلك", "ها"}) == (kind.endswith("ة") or kind in FEM)


def _resolve(g, key, mention, antecedents):
    """A proposed reading alone never makes an antecedent unique."""
    mark = mention.get("pronoun_form") or mention["surface"]
    if bare(mark) in SPEECH_PERSON or (bare(mark) == "هن" and mention.get("slot") == "رفع"):
        mention["deictic_role"] = mark
        return "إنسان", []
    span = mention["span"]
    eligible = [a for a in antecedents if a["span"][1] <= span[0] and _eligible(mark, a["kind"])]
    refs = g.take(span, "reference")
    mention["candidates"] = [a["span"] for a in eligible]
    if len({tuple(w["antecedent"]) for w in refs}) > 1:
        raise ValueError("Competing antecedents need separate hypotheses")
    selected = next((a for a in eligible if refs and refs[0]["antecedent"] == a["span"]), None)
    if refs and not selected:
        raise ValueError("Antecedent must match a preceding compatible nominal occurrence")
    ref = g.add(key + ".reference", "EXPLICIT_COREFERENCE", witnesses=refs)
    if not selected:
        return None, [ref]
    admitted = reference_allowed(
        "antecedent",
        "confirmed",
        origin_licensed=True,
        identity_bound=True,
        source_supported=True,
        scope_allowed=True,
        quote_allowed=True,
        order_licensed=True,
    )
    witness = g.add(
        key + ".alignment",
        "SOURCE_ORDER_AND_BINDING",
        [ref, selected["dependency"]],
        state="OK" if admitted else DEFER,
    )
    mention["reference_status"] = g.status(witness)
    if g.status(witness) == LICENSED:
        mention["antecedent"] = selected["span"]
    return selected["kind"], [witness]


def describe(g, key, mention, antecedents, *, resolved=None, extra=()):
    """Assign the lexical chain to one mention; never spread an individual fact to its type."""
    if not mention:
        return None, g.add(key + ".sense", "MISSING_ROLE", state=DEFER)
    kinds = mention["kinds"]
    kind = kinds[0] if len(kinds) == 1 else None
    deps = list(extra)
    if resolved is not None:
        kind, deps = resolved
    elif mention["pronoun"]:
        kind, deps = _resolve(g, key, mention, antecedents)
    profile = PROFILES.get(kind)
    matched = profile and kind in from_cells(profile["cells"])
    sense = g.add(key + ".sense", "A116_SENSE", deps, state="OK" if matched else DEFER)
    mention["sense_node"] = sense
    mention["sense_status"] = g.status(sense)
    if not matched:
        return None, sense
    if g.status(sense) == LICENSED:
        mention["sense"] = kind
    # The index remains available to review the candidate under retraction.
    mention["profile_candidate"] = kind
    genus = g.add(key + ".genus", "MEMBERSHIP", [sense], law="law.genus." + kind)
    prop = g.add(key + ".property", "TYPE_PROPERTY", [genus], law="law.property." + kind)
    attr = g.add(key + ".attribute", "STRUCTURAL_ATTRIBUTE", [genus, prop], law="law.attribute." + kind)
    cap = g.add(key + ".potential", "TYPE_CAPABILITY", [genus, attr], law="law.potential." + kind)
    mention["capability_node"] = cap
    mention["capability_status"] = g.status(cap)
    return kind, cap


def roles(action, voice, subject, patients):
    if subject is None or None in patients or not action:
        return DEFER
    p = PROFILES[subject]
    if voice == "nominal":
        if action == "تصنيف" and patients != [subject]:
            return DEFER
        return "OK"
    if voice == "passive":
        patients = [subject]
    elif (
        p["group"] not in PERSON
        and action != "عظم الحجم"
        and not (action in MOTION and p["cap"] == "travel")
        and not (action == "عمل" and (subject in {"مصعد", "حاسوب", "محرك"} or p["group"] == "tool"))
    ):
        return DEFER
    if action in OBJECTS:
        for obj in patients:
            if obj not in OBJECTS[action] and not (action == "قراءة" and PROFILES[obj]["cap"] == "read"):
                return DEFER
    return "OK"


def fit(action, pp, kind):
    if not action or not kind:
        return DEFER, None
    p = PROFILES[kind]
    op, cap = bare(pp["operator"]), p["cap"]
    space = p["group"] == "place" or cap in {"contain", "support", "travel", "rest", "pass"}
    time = p["group"] == "time"
    target = pp["target"].get("referent", {}).get("target")
    if op in {"في", "عن"} and action == "بحث" and target in {
        "genus", "property", "attribute", "capability", "event", "proposition"
    }:
        return "OK", "موضوع البحث"
    if op == "مع":
        return ("OK" if p["group"] in PERSON else DEFER), "مصاحبة"
    if op == "ب":
        allowed = INSTRUMENTS.get(action, {"travel"} if action in MOTION else set())
        if not allowed:
            return DEFER, None
        if cap in allowed and p["group"] not in PERSON:
            return "OK", "استعانة بالآلة أو الوسيلة"
        # Exclude only the proposed instrument sense in the typed inventory.
        return (REJECT if p["group"] == "tool" else DEFER), "استعانة بالآلة أو الوسيلة"
    if op == "عند" and time:
        return "OK", "ظرفية زمانية"
    if op in {"مذ", "منذ"}:
        return ("OK" if time else DEFER), "ابتداء الغاية الزمانية"
    if op in {"من", "إلى"}:
        return ("OK" if time or (space and action in MOTION) else DEFER), pp["relation"]
    if op == "في":
        if time:
            return "OK", "ظرفية زمانية"
        if space:
            return "OK", "ظرفية مكانية"
        if cap in {"record", "read"} and action in {"كتابة", "قراءة", "رسم", "دراسة"}:
            return "OK", "وعاء النص"
    if op == "على":
        return ("OK" if space or cap == "record" else DEFER), "استعلاء أو ارتكاز"
    if op == "ل" and p["group"] in PERSON:
        return "OK", "اختصاص"
    if pp["category"] == "ظرف مكان":
        return "OK", "ظرفية مكانية"
    if pp["category"] == "ظرف زمان":
        return ("OK" if time or kind in {"سفر", "درس", "عمل"} else DEFER), "ظرفية زمانية"
    return DEFER, pp["relation"]


def readiness(g, key, pp, semantic, potential):
    """The absence of a veto is not evidence that the individual is usable."""
    term = pp["target"]
    deps = [semantic, potential]
    if term:
        projection = term.get("referent", {}).get("target")
        if projection in {"genus", "property", "attribute", "capability", "event", "proposition", "time", "place"}:
            deps.append(g.add(key + ".type_only", "NO_INDIVIDUAL_TRANSFER", state=DEFER))
        for claim in ("binding", "condition", "clearance"):
            evidence = g.take(term["span"], claim)
            deps.append(g.add(key + "." + claim, claim.upper(), witnesses=evidence))
            if claim == "binding" and evidence:
                entity = evidence[0]["entity"]
                g.bound_entities[tuple(term["span"])] = (entity, deps[-1])
                if g.status(deps[-1]) == LICENSED:
                    pp["bound_entity"] = entity
                if term.get("reference_id"):
                    target = term.get("referent", {})
                    prior = g.bound_entities.get(tuple(target.get("antecedent", ())))
                    anchor = target.get("entity")
                    # Context time is the origin of an offset, not the resulting day.
                    if target.get("target") == "time" and "day_offset" in target:
                        anchor = None
                    match = (not prior or prior[0] == entity) and (
                        not anchor or anchor == entity
                    )
                    deps.append(g.add(key+".identity", "SAME_REFERENCED_INDIVIDUAL",
                                      [term["reference_id"], *([prior[1]] if prior else [])],
                                      state="OK" if match else REJECT))
    ready = g.add(key + ".ready", "INSTANCE_READINESS", deps, state="OK" if term else DEFER)
    pp["readiness_status"] = g.status(ready)
    pp["functional_attribute"] = None
    if g.status(ready) == LICENSED:
        pp["functional_attribute"] = {
            "entity": pp["bound_entity"],
            "role": pp["reading"],
            "potential": PROFILES[term["sense"]]["potential"],
            "condition_observed": True,
            "clearance_observed": True,
        }
    return ready
