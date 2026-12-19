"""Typed reference premises for the opt-in document owner.

A candidate is a source occurrence with a projection, never just a lemma.
Only a unique supported reading can supply a semantic argument. Observations
bind that reading explicitly; they do not close the world of possible people.
"""

from collections import defaultdict

from nabt import discourse_laws as discourse
from tools.evidence_lifecycle_v1 import ResourceLimit

from ..operations import exact_terms
from .agreement import agreement, features
from .lexicon import PROFILES
from .proof import CONFLICT, DEFER, LICENSED, REJECT
from .reference_forms import derive, readings
from .segment import bare

LAW = "nabt.document116.typed-reference.v1"
# Each view denotes its OWN concept. A reference to the tip of a pen or
# to a proposition cannot inherit the instrument capability of a pen.
_VIEWS = {"genus": "جنس", "property": "خاصية", "attribute": "صفة", "capability": "قابلية"}
_IDEAS = {"فهم", "شرح", "مقارنة", "تعلّم", "دراسة", "بحث", "حفظ"}
_TIME = {"أمس": -1, "اليوم": 0, "غدا": 1, "الآن": None}
_PLACE = {"هنا", "هناك", "هنالك", "ثم", "ثمة"}
_BARRIERS = {"conditional", "alternative"}
_BUDGET = 4096


def _source_target(target, span, kind, value, traits, deps, **extra):
    return dict(target=target, antecedent=span, kind=kind, value=value, features=traits,
                requires=list(dict.fromkeys(deps)), **extra)


def _eligible_rows(term, family):
    raw = term["pronoun_form"] if term.get("implicit") else term["surface"]
    if term.get("implicit") and raw == "أنت":
        raw = "أَنْتَ"  # The installed singular masculine imperative.
    rows = readings(raw, family)
    return [
        r for r in rows if r["slot"] in (None, term["slot"])
        and r["person"] == term.get("person", r["person"])
        and ("alternatives" not in term or r["form"] in term["alternatives"])
    ]


def _anchor(w, family, reading, term):
    """An explicit coordinate or participant in the supplied utterance context."""
    target, entity = w["target"], w["entity"]
    if target in {"speaker", "addressee"}:
        person = 1 if target == "speaker" else 2
        if reading and reading["person"] != person:
            raise ValueError("Context participant does not match the pronoun")
        kind, origin = "إنسان", target
    elif target == "deictic":
        kind, origin = w["kind"], target
        if family != "demonstrative" or kind not in PROFILES:
            raise ValueError("Deixis needs a demonstrative and a known kind")
    else:
        if target != family:
            raise ValueError("Time and place anchors are distinct")
        kind, origin = ("وقت" if target == "time" else "مكان"), "deictic"
    traits = features(kind, {}) if target == "deictic" else {
        key: reading.get(key) if reading else None for key in ("person", "number", "gender")
    }
    row = dict(target=target, entity=entity, kind=kind, origin=origin, features=traits, requires=[])
    if target == "time":
        if bare(term["surface"]) not in _TIME:
            raise ValueError("A relative adverb needs a prior temporal or event occurrence")
        day = _TIME[bare(term["surface"])]
        row.update(relation="instant" if day is None else "calendar_day", day_offset=day)
    return row


def _allowed_context(c):
    cue = c.get("cue")
    return (not c["boundary_issues"] and (not cue or (cue["compatible"] and cue["relation"] not in _BARRIERS))
            and c["mode"] not in {"question", "conditional", "command", "prohibition"})


class References:
    """Per-document memory. The proof graph is rebuilt from scratch on replay."""

    law = LAW

    def __init__(self, g, text, byte):
        self.g, self.text, self.byte = g, text, byte
        self.history, self.results = [], []
        self.count = 0

    def locate(self, term):
        a, b = term["span"]
        if not 0 <= a <= b <= len(self.text) or self.text[a:b] != term["surface"]:
            raise ValueError("Reference outside its original occurrence")
        term["utf8_span"] = [self.byte[a], self.byte[b]]

    def open(self, clause):
        return Frame(self, clause)

    def remember(self, frame):
        c = frame.c
        # A subclause does not silently export its private arguments. Any
        # unsupported intervening frame blocks subsequent cross-frame use.
        self.history.append((c, frame.nominals))

    def variable(self, c):
        term = c["variable"]
        self.locate(term)
        key = c["key"] + ".variable"
        forms = [dict(r, derivation=derive(self.g, f"{key}.r{i}", r))
                 for i, r in enumerate(term["operator_readings"])]
        node = self.g.add(key, "OPEN_" + term["family"].upper() + "_VARIABLE", state=DEFER)
        self.results.append(dict(term, id=key, node=node, clause=c["key"], readings=forms,
                                 status=DEFER, selected=None, candidates=[]))
        return node

    def unbound(self, c):
        """Inspect otherwise unassigned question/condition/relative operators.
        They open variables. They can never authorize an identity.
        """
        seen = {tuple(r["span"]) for r in self.results}
        a = c["span"][0]
        occupied = {tuple(pp["operator_span"]) for pp in c["phrases"] if pp["parse_status"] == "OK"}
        if c.get("relative"):
            nested = c["relative"]["clause"]
            occupied.update(tuple(pp["operator_span"]) for pp in nested["phrases"])
        for j, token in enumerate(exact_terms(c["text"])):
            lo, hi = token["codepoint_span"]
            span = (a + lo, a + hi)
            if span in seen or span in occupied:
                continue
            raw = token["surface"]
            if bare(raw) == "ما" and c["mode"] == "negation":
                continue
            families = ("interrogative", "conditional", "relative", "time", "place",
                        "independent", "demonstrative")
            rows = [r for family in families for r in readings(raw, family)]
            if not rows:
                continue
            key = f'{c["key"]}.unbound{j}'
            alternatives = [dict(r, derivation=derive(self.g, f"{key}.r{i}", r)) for i, r in enumerate(rows)]
            node = self.g.add(key, "OPEN_VARIABLE_OR_UNPARSED_FORM", state=DEFER)
            row = dict(id=key, surface=raw, span=list(span), clause=c["key"], family="unassigned",
                       readings=alternatives, status=DEFER, node=node, selected=None, candidates=[],
                       reason="NEEDS_SYNTACTIC_BINDER_OR_ANSWER")
            self.locate(row)
            self.results.append(row)
            yield node


class Frame:
    def __init__(self, ctx, clause):
        self.ctx, self.g, self.c = ctx, ctx.g, clause
        self.nominals = []

    def register(self, key, term, kind, host):
        if kind and term and not term["pronoun"]:
            self.nominals.append((key, term, kind, host))

    def _targets(self, term, family, pp):
        """Keep source order and all alternatives, including unlicensed ones."""
        cutoff = term["span"][0]
        adverb = bare(pp["operator"]) if pp else None
        temporal = adverb in {"بعد", "قبل"}
        idea = (
            (term["slot"] == "نصب" and self.c["action"] in _IDEAS and not pp)
            or (term["slot"] == "رفع" and self.c["action"] == "تصنيف")
            or (term["slot"] == "جر" and self.c["action"] == "بحث" and adverb in {"في", "عن"})
        )
        if family == "time" and not temporal:
            # أمس is relative to a speech time, not simply the last day mentioned.
            return
        local = [(self.c, self.nominals)] if term.get("possessive") else []
        for i, (clause, terms) in enumerate(self.ctx.history + local):
            current = clause is self.c
            scope = _allowed_context(self.c) and all(
                _allowed_context(other) and other["polarity"] == "positive"
                for other, _ in self.ctx.history[i:]
            )
            segment = [other["key"] + ".concept" for other, _ in self.ctx.history[i:]]
            segment.extend(f"link{j}" for j in range(i+1, len(self.ctx.history)))
            for key, host_term, kind, host_node in terms:
                if host_term["span"][1] > cutoff:
                    continue
                where = host_term["span"]
                profile = PROFILES[kind]
                traits = features(kind, host_term)
                deps = [*segment, host_node]
                if family == "place":
                    if profile["group"] == "place":
                        yield _source_target("place", where, kind, kind, traits, [*deps, key+".genus"], scope=scope)
                    continue
                if temporal and profile["group"] == "time":
                    yield _source_target("time", where, kind, kind, traits, [*deps, key+".genus"], scope=scope)
                if not temporal or profile["group"] == "time":
                    yield _source_target("noun", where, kind, kind, traits, [*deps, key+".genus"], scope=scope)
                if idea:
                    for target, label in _VIEWS.items():
                        field = "potential" if target == "capability" else target
                        yield _source_target(target, where, label, profile[field], features(label, {}),
                                             [*deps, key+"."+field], owner_kind=kind, scope=scope)
            if current or family == "place":
                continue
            # Keep force, polarity, people and qualifiers bound to the whole
            # original clause. Do not promote an event description to occurrence.
            if (idea or temporal) and clause["verb"] and clause["voice"] != "nominal":
                yield _source_target("event", clause["verb"]["span"], "وقت" if temporal else "مفهوم",
                                     clause["action"], features("مفهوم", {}), segment,
                                     clause=clause["key"], scope=scope)
            if idea:
                yield _source_target("proposition", clause["span"], "مفهوم", clause["text"],
                                     features("مفهوم", {}), segment, clause=clause["key"], scope=scope)

    def _select(self, key, term, family, reading, slot, pp, structural):
        """Signed evidence is grouped per exact target, not per pronoun."""
        g, span = self.g, term["span"]
        if structural is not None:
            candidates = [structural]
        elif reading and reading["person"] in (1, 2):
            candidates = []
        else:
            candidates = list(self._targets(term, family, pp))
        groups = defaultdict(list)
        for w in g.take(span, "reference"):
            matches = [i for i, r in enumerate(candidates)
                       if r.get("antecedent") == w["antecedent"] and r["target"] == w.get("target", "noun")]
            if len(matches) != 1:
                raise ValueError("Reference needs one preceding occurrence of the specified type in this frame")
            groups[matches[0]].append(w)
        for w in g.take(span, "anchor"):
            if structural is not None:
                raise ValueError("A local return cannot be a context anchor")
            target = _anchor(w, family, reading, term)
            if target not in candidates:
                candidates.append(target)
            groups[candidates.index(target)].append(w)
        self.ctx.count += len(candidates)
        if self.ctx.count > _BUDGET:
            raise ResourceLimit("Document reference candidate budget")

        live, opposed = [], []
        for i, candidate in enumerate(candidates):
            compatibility = agreement(reading, candidate["features"]) if reading else "possible"
            if term.get("host_gender") and reading:
                compatibility = agreement(dict(reading, gender=term["host_gender"]), candidate["features"])
            spec = term.get("specifier")
            if spec and spec["kinds"] != [candidate["kind"]]:
                compatibility = "conflict"
            candidate["agreement"] = compatibility
            if i not in groups and structural is None:
                candidate["status"] = REJECT if compatibility == "conflict" else DEFER
                continue
            path = f"{key}.t{i}"
            origin = candidate.get("origin", "antecedent")
            rule = "SOURCE_REFERENCE_WITNESS"
            if structural:
                rule = "RELATIVE_HEAD_AND_RETURN" if origin == "relative_return" else "PREDICATE_RETURN"
            proof = g.add(path + ".evidence", rule,
                          witnesses=groups[i], law="support."+path+".structural" if structural else None)
            trusted = discourse.reference_allowed(
                origin, compatibility, origin_licensed=True, identity_bound=True, source_supported=True,
                scope_allowed=candidate.get("scope", True), quote_allowed=not self.c["boundary_issues"],
                order_licensed=True, return_licensed=structural is not None,
            )
            compatible = "OK" if trusted else DEFER
            if compatibility == "conflict":
                compatible = REJECT
            test = g.add(path+".agreement", "AGREEMENT_ORDER_AND_SCOPE", state=compatible)
            node = g.add(path, "CANDIDATE_BINDING", list(dict.fromkeys(
                [slot, test, proof, *candidate["requires"]])))
            candidate.update(node=node, status=g.status(node))
            if g.status(proof) in (LICENSED, CONFLICT):
                live.append(i)
            elif g.status(proof) == REJECT:
                opposed.append(i)
        gate = discourse.selection_status(len(live), closed_scope=True,
                                           all_confirmed=all(candidates[i]["agreement"] == "confirmed" for i in live))
        deps = [slot]
        if len(live) == 1:
            deps.append(candidates[live[0]]["node"])
        if not live and len(groups) == 1 and not opposed:
            # Preserve the reason for loss of the last positive observation.
            index = next(iter(groups))
            deps.append(candidates[index]["node"] + ".evidence")
        if len(live) > 1:
            deps.append(g.add(key+".competition", "INCOMPATIBLE_BINDINGS", state=CONFLICT))
        if not live and opposed and len(opposed) == len(candidates):
            deps.extend(candidates[i]["node"] for i in opposed)
        node = g.add(key, "UNIQUE_WITNESSED_REFERENCE", deps,
                     state="OK" if gate == "RESOLVED" else DEFER)
        chosen = candidates[live[0]] if g.status(node) == LICENSED else None
        return candidates, chosen, gate, node

    def resolve(self, key, term, host, pp=None, structural=None):
        family = "independent" if term.get("implicit") else term["reference_family"]
        self.ctx.locate(term)
        rows = _eligible_rows(term, family)
        key += ".reference"
        forms = [dict(r, derivation=derive(self.g, f"{key}.r{i}", r)) for i, r in enumerate(rows)]
        row = rows[0] if len(rows) == 1 else None
        parents = [self.c["key"]+".frame", host]
        if row:
            parents.append(forms[0]["derivation"]["node"])
        slot = self.g.add(key+".slot", "HOST_AND_SYNTACTIC_SLOT", list(dict.fromkeys(parents)),
                          state="OK" if row else DEFER if rows else REJECT)
        candidates, choice, gate, node = self._select(key, term, family, row, slot, pp, structural)
        term.update(reference_id=node, reference_status=self.g.status(node))
        if choice:
            term["referent"] = {k: v for k, v in choice.items()
                                if k not in {"status", "requires", "scope", "agreement", "features", "node"}}
            if "antecedent" in choice:
                term["antecedent"] = choice["antecedent"]
        self.ctx.results.append(dict(
            id=node, node=node, clause=self.c["key"], span=term["span"], utf8_span=term["utf8_span"],
            surface=term["surface"], family=family, implicit=term.get("implicit", False),
            role=term["role"], slot=term["slot"], grammar=term["grammar"], host=host,
            readings=forms, candidates=candidates, evidence_selection=gate,
            status=self.g.status(node), selected=term.get("referent"),
        ))
        # Keep the conditional lexical branch when its only witness is
        # withdrawn. The sense and every downstream use still require node.
        observed = [r for r in candidates if "node" in r]
        hypothesis = choice or (observed[0] if len(observed) == 1 else None)
        if hypothesis:
            term["reference_traits"] = hypothesis["features"]
        return (hypothesis["kind"] if hypothesis else None), [node]

    def describe(self, key, term, host, pp=None, structural=None):
        from .meaning import describe
        deps = []
        if term:
            if term.get("specifier"):
                self.ctx.locate(term["specifier"])
            if term.get("possessor"):
                suffix = term["possessor"]
                suffix["possessive"] = True
                _, deps = self.resolve(key+".possessor", suffix, host)
            if pp and pp["span"] == term["span"] and pp["category"] in {"ظرف زمان", "ظرف مكان"}:
                token = bare(term["surface"])
                if token in _TIME or token in _PLACE or token in {"قبل", "بعد"}:
                    term["reference_family"] = "place" if token in _PLACE else "time"
            if term["pronoun"] or term.get("reference_family"):
                kind, deps = self.resolve(key, term, host, pp, structural)
                if term.get("resumptive"):
                    # Only the matching overt topic can bind its verb suffix.
                    rebound = _source_target("noun", term["span"], kind, kind,
                                             term.get("reference_traits", {}), deps, origin="antecedent")
                    _, suffix = self.resolve(key+".resumptive", term["resumptive"], host, structural=rebound)
                    deps = [*deps, *suffix]
                return describe(self.g, key, term, (), resolved=(kind, deps))
        return describe(self.g, key, term, (), extra=deps)


def relative_target(head, kind, dependency, link):
    """Binding is local to the definite head, including its return in the relative."""
    return _source_target("noun", link["head_span"], kind, kind, features(kind, head) if kind else {},
                          [dependency], origin="relative_return", scope=link["status"] == "OK")
