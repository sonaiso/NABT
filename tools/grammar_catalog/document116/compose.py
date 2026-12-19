"""A source-relative composition of clause readings, with no external assertion."""

from copy import deepcopy
from hashlib import sha256

from nabt import discourse_laws as discourse
from nabt.alphabet import ALPHABET_ID
from tools.evidence_lifecycle_v1 import ResourceLimit

from ..operations import digest
from .clause import parse_clause
from .coverage import review
from .lexicon import PROFILES
from .meaning import describe, fit, readiness, roles
from .proof import DEFER, LICENSED, REJECT, Graph
from .segment import bare, split

LAW = "nabt.document116.composition.v1"
LABELS = {
    "conditional": "قيد شرطي",
    "sequence": "تتابع مصرح به",
    "coordination": "عطف",
    "continuation": "تفريع محتمل",
    "juxtaposition": "تجاور نصّي",
    "alternative": "تخيير أو احتمال",
    "contrast": "استدراك",
    "correction": "إضراب",
    "reported_reason": "تعليل مذكور في النص",
    "reported_consequence": "نتيجة مذكورة في النص",
}
MODE = {
    "command": "طلب",
    "negation": "نفي",
    "question": "استفهام",
    "prohibition": "نهي",
    "conditional": "شرط",
    "future": "استقبال",
}


def _locate(row, text, byte):
    if not row:
        return
    a, b = row["span"]
    if not 0 <= a <= b <= len(text) or row["surface"] != text[a:b]:
        raise ValueError("Inconsistent occurrence alignment")
    row["utf8_span"] = [byte[a], byte[b]]


def _summary(c):
    """The structured frames are authoritative. These labels are only for display."""
    action = c.get("action") or "فعل غير متعيّن"
    if c["voice"] == "passive":
        action += " دون تعيين الفاعل"
    if c["mode"] in MODE:
        action = MODE[c["mode"]] + " · " + action
    if c.get("polarity") == "negative" and c["mode"] not in ("negation", "prohibition"):
        action = "نفي ضمن " + action
    parts = [action]
    for term in [c["subject"], *c["objects"]]:
        if term:
            name = term.get("pronoun_form") or bare(term["surface"])
            if term.get("antecedent"):
                name += " (" + term["sense"] + ")"
            parts.append(term["role"] + " " + name)
    for pp in c["phrases"]:
        parts.append((pp["reading"] or pp["relation"]) + " " + bare(pp["surface"]))
    return "، ".join(parts)


def _clause(g, index, part, text, byte, antecedents, used, source, context=None, nested=None):
    k = "c" + str(index)
    a, b = part["span"]
    relative = variable = None
    if context and not nested:
        from .relative import parse_relative
        from .variables import parse_variable
        relative = parse_relative(part["text"], a)
        if not relative:
            variable = parse_variable(part["text"], a, part["question"])
    if nested:
        c, return_span, return_to = nested
    elif relative:
        c, subordinate, link = relative
    elif variable:
        c = variable
    else:
        c = parse_clause(part["text"], a, references=context is not None)
    c.update(part, key=k, utf8_span=[byte[a], byte[b]])
    if part["question"]:
        c["inner_mode"], c["mode"] = c["mode"], "question"
    for term in [c["verb"], c["subject"], *c["objects"], c["cue"], *c["markers"]]:
        _locate(term, text, byte)
    if c["boundary_issues"] or c["mode"] == "conditional":
        if c["status"] == "OK":
            c["status"] = DEFER
        c["issues"].extend(c["boundary_issues"])
        if c["mode"] == "conditional":
            c["issues"].append("CONDITIONAL_SCOPE_REQUIRED")
    frame = g.add(k + ".frame", "SOURCE_PREDICATION", state=c["status"])
    c["parse_status"] = c["status"]
    c["frame_status"] = g.status(frame)
    pending = []
    refs = context.open(c) if context else None

    def role(key, term, pp=None, host=frame):
        if refs:
            binding = return_to if nested and term and term["span"] == return_span else None
            kind, dep = refs.describe(key, term, host, pp, binding)
            refs.register(key, term, kind, host)
        else:
            kind, dep = describe(g, key, term, antecedents)
        if kind:
            used.add(kind)
            if not refs and not term["pronoun"]:
                pending.append(dict(span=term["span"], kind=kind, dependency=k + ".concept"))
        return kind, dep

    subject, subcap = role(k + ".subject", c["subject"])
    patients = [role(f"{k}.o{i}", obj) for i, obj in enumerate(c["objects"])]
    valid = roles(c["action"], c["voice"], subject, [x for x, _ in patients])
    args = g.add(k + ".arguments", "FRAME_ARGUMENTS", [subcap, *[x for _, x in patients]], state=valid)
    attachments, semantics, ready = [], [], []
    if relative:
        from .reference import relative_target

        # Head -> relative -> return -> subclause. No edge back from
        # the subclause to its own parent concept.
        head = c["subject"]
        binding = relative_target(head, subject, subcap, link)
        _, [marker] = refs.resolve(k+".relative", link, frame, structural=binding)
        lo, hi = link["subordinate_span"]
        inner = dict(text=text[lo:hi], span=[lo, hi], sentence=c["sentence"], boundary="",
                     boundary_issues=[], question=False, cue=None)
        bound = dict(binding, requires=[marker])
        sub = _clause(g, str(index)+".sub", inner, text, byte, [], used, source, context,
                      nested=(subordinate, link["return_span"], bound))
        c["relative"] = dict(marker=link, clause=sub)
        semantics.append(g.add(k+".restriction", "RESTRICT_BY_RELATIVE_CLAUSE",
                               [marker, sub["key"]+".concept"], state=link["status"]))
    for j, pp in enumerate(c["phrases"]):
        ident = f"{k}.p{j}"
        _locate(pp, text, byte)
        _locate(pp["target"], text, byte)
        _locate(pp.get("conjunction"), text, byte)
        _locate(pp.get("head"), text, byte)
        pp["key"] = ident
        unit = g.add(ident + ".phrase", "PP_OR_ADVERB", state=pp["status"])
        pp["parse_status"], pp["status"] = pp["status"], g.status(unit)
        parents = [frame, unit]
        if pp.get("ambiguous"):
            parents.append(
                g.add(ident + ".reading", "ATTACH_TO_EVENT", witnesses=g.take(pp["span"], "attachment"))
            )
            pp["attachment_alternatives"] = ["event", "object"]
        attach = g.add(ident + ".attachment", "GOVERNOR", parents)
        attachments.append(attach)
        pp["attachment_status"] = g.status(attach)
        kind, potential = role(ident, pp["target"], pp, unit)
        others = []
        for n, other in enumerate(pp.get("co_targets", [])):
            _locate(other, text, byte)
            _, other_dep = role(ident + ".other" + str(n), other, pp, unit)
            others.append(other_dep)
        compatible, pp["reading"] = fit(c["action"], pp, kind)
        if bare(pp["operator"]) == "بين" and not others:
            compatible = DEFER
        semantics.append(
            g.add(ident + ".semantic", "ROLE_CAPABILITY", [attach, potential, *others], state=compatible)
        )
        pp["semantic_status"] = g.status(semantics[-1])
        ready.append(readiness(g, ident, pp, semantics[-1], potential))

    if refs and not nested:
        if variable:
            semantics.append(context.variable(c))
        semantics.extend(context.unbound(c))
        context.remember(refs)
    prop = g.add(k + ".proposition", "SCOPED_PREDICATION", [frame, *attachments])
    concept = g.add(k + ".concept", "QUALIFIED_CONCEPT", [prop, args, *semantics])
    c["proposition_status"] = g.status(prop)
    c["status"] = g.status(concept)
    if ready:
        app = g.add(k + ".application", "INDIVIDUAL_USE_WITH_ALL_QUALIFIERS", [concept, *ready])
        c["application_status"] = g.status(app)
    else:
        c["application_status"] = "NOT_APPLICABLE"
    c["concept_id"] = None
    c["label"] = None
    if c["status"] == LICENSED:
        c["label"] = _summary(c)
        # Bind roles, polarity and each restriction. Readiness is a separate decision.
        c["concept_id"] = digest(
            [
                LAW,
                source,
                c["span"],
                c["mode"],
                c["polarity"],
                c["voice"],
                c["action"],
                c["subject"],
                c["objects"],
                [
                    [p["span"], p["operator"], p["target"], p.get("co_targets", []), p["reading"]]
                    for p in c["phrases"]
                ],
            ]
        )
        if refs:
            # Retain the relative restriction and avoid collisions with v1.
            restriction = [link, sub["concept_id"]] if relative else None
            c["concept_id"] = digest([context.law, c["concept_id"], restriction])
    antecedents.extend(pending)
    return c


def _comparable(c):
    """A collision key is a request for identity evidence, never a proof of identity."""

    def identity(m):
        if not m:
            return None
        return (m.get("profile_candidate"), bare(m.get("pronoun_form") or m["surface"]))

    return (
        c["action"],
        c["voice"],
        identity(c["subject"]),
        tuple(map(identity, c["objects"])),
        tuple((bare(pp["operator"]), identity(pp["target"]), bare(pp["surface"])) for pp in c["phrases"]),
    )


def _opposed(prior, right):
    if right["mode"] not in {"assert", "negation"} or not right["action"]:
        return []
    candidates = []
    for c in prior:
        if (
            c["mode"] in {"assert", "negation"}
            and c["polarity"] != right["polarity"]
            and _comparable(c) == _comparable(right)
        ):
            candidates.append(c["key"])
    return candidates


def _link(g, i, prior, right, text, byte):
    left = prior[-1]
    cue = right["cue"]
    typ = cue["relation"] if cue else "juxtaposition"
    a, b = left["span"][1], right["span"][0]
    dep = [left["key"] + ".concept", right["key"] + ".concept"]
    review = _opposed(prior, right) if typ != "alternative" else []
    state = DEFER if review or typ == "conditional" else "OK"
    if cue and not cue["compatible"]:
        state = REJECT
    ident = g.add(f"link{i}", "RELATION_" + typ.upper(), dep, state=state)
    status = g.status(ident)
    same = None
    if status == LICENSED:
        x, y = left["subject"], right["subject"]
        if y.get("antecedent") == x["span"]:
            same = "EXPLICIT_ANTECEDENT"
        elif x.get("sense") == y.get("sense"):
            same = "SHARED_LEXICAL_SENSE_ONLY"
    return dict(
        key=ident,
        left=dep[0],
        right=dep[1],
        status=status,
        relation=typ,
        label=LABELS[typ],
        span=[a, b],
        utf8_span=[byte[a], byte[b]],
        surface=text[a:b],
        cue=cue,
        shared_subject=same,
        causal_entailment=discourse.causal_allowed(),
        projects_external_facts=False,
        polarity_review=review,
        pending=["VERIFY_SAME_PARTICIPANTS_TIME_AND_SCOPE"] if review else [],
    )


def _common_features(clauses):
    """A typed intersection over licensed readings. Does not merge entities."""
    typed = []
    for c in clauses:
        features = {
            (role, term["sense"])
            for role, term in (
                [("participant", c["subject"])]
                + [("object", obj) for obj in c["objects"]]
                + [(pp["reading"], pp["target"]) for pp in c["phrases"]]
            )
            if term and "sense" in term
        }
        typed.append(features)
    if len(typed) < 2:
        return []
    return [
        dict(role=r, kind=k, genus=PROFILES[k]["genus"], capability=PROFILES[k]["potential"])
        for r, k in sorted(set.intersection(*typed))
    ]


def _segments(clauses, links):
    """Maximal uninterrupted local results, never a splice around a failed clause."""
    spans = []
    for i, c in enumerate(clauses):
        if c["status"] != LICENSED:
            continue
        if i and links[i - 1]["status"] == LICENSED:
            spans[-1]["members"].append(c["key"] + ".concept")
            spans[-1]["links"].append(links[i - 1]["key"])
            spans[-1]["span"][1] = c["span"][1]
        else:
            spans.append(dict(span=list(c["span"]), members=[c["key"] + ".concept"], links=[]))
    return spans


def _needs(g):
    """Locate the earliest missing evidence for the compound, ignoring optional application."""
    agenda, seen, gaps = ["compound"], set(), []
    while agenda:
        key = agenda.pop()
        if key in seen or g.status(key) == LICENSED:
            continue
        seen.add(key)
        row = g.nodes[key]
        blocked = [r for r in row["requires"] if g.status(r) != LICENSED]
        if blocked:
            agenda.extend(reversed(blocked))
        else:
            gaps.append(
                dict(
                    node=key,
                    status=row["status"],
                    rule=row["rule"],
                    withdrawn=sorted(set(row["positive"] + row["negative"]) & g.withdrawn),
                )
            )
    return gaps


def compose(p):
    text = p["text"]
    source = sha256(text.encode()).hexdigest()
    g = Graph(p)
    byte = [0]
    for ch in text:
        byte.append(byte[-1] + len(ch.encode()))
    antecedents, clauses, links, used = [], [], [], set()
    context = None
    if "reference_mode" in p:
        from .reference import References
        context = References(g, text, byte)
    law = context.law if context else LAW
    for i, part in enumerate(split(text, references=context is not None)):
        c = _clause(g, i, part, text, byte, antecedents, used, source, context)
        if i:
            links.append(_link(g, i, clauses, c, text, byte))
        clauses.append(c)
        if len(g.nodes) >= 4096:
            raise ResourceLimit("Document proof budget")
    members = [c["key"] + ".concept" for c in clauses]
    expression = []
    for i, c in enumerate(clauses):
        if i:
            expression.append(dict(link=links[i - 1]["key"], operator=links[i - 1]["relation"]))
        expression.append(dict(member=members[i], id=c["concept_id"]))
    key = g.add("compound", "ORDERED_SCOPED_COMPOSITION", [*members, *[edge["key"] for edge in links]])
    status = g.status(key)
    accepted = status == LICENSED
    profiles = {k: dict(deepcopy(PROFILES[k]), number=str(PROFILES[k]["number"])) for k in sorted(used)}
    label = None
    if accepted:
        label = clauses[0]["label"] + "".join(
            " ⟨" + edge["label"] + "⟩ " + c["label"] for edge, c in zip(links, clauses[1:])
        )
    compound = dict(
        status=status,
        members=members,
        expression=expression,
        label=label,
        common_types=_common_features(clauses) if accepted else [],
        identity_of_individuals_inferred=False,
        id=digest([law, source, expression, profiles]) if accepted else None,
        external_cause=None,
        external_occurrence=None,
        adopted=False,
    )
    graph = g.close()
    return dict(
        schema="nabt.document-composition.v1",
        law=law,
        alphabet=ALPHABET_ID,
        status="SCOPED_SOURCE_LICENSE" if accepted else status,
        text=text,
        source_sha256=source,
        clauses=clauses,
        links=links,
        suffix=text[clauses[-1]["span"][1] :],
        profiles=profiles,
        supported_spans=_segments(clauses, links),
        pending=_needs(g),
        coverage=review(text),
        graph=graph,
        withdraw=sorted(g.withdrawn),
        witnesses=p.get("witnesses", []),
        compound=compound,
        scope="ORDERED_READING_WITH_EXPLICIT_ASSUMPTIONS",
        policy=discourse.LAW_ID,
        world_truth_established=False,
        ontology_certified=False,
        all_arabic_complete=False,
        **(dict(reference_mode=p["reference_mode"], references=context.results) if context else {}),
    )
