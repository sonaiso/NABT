"""One-text advisory inference. No labels or access to other inputs at inference."""

import re
import hashlib

from . import paired4 as language, scope6

LABELS = language.LABELS
OPS = ("GT", "GE", "LT", "LE", "EQ", "NE")
CHANNELS = [
    "cv116",
    "allam_projection",
    "joint",
    "qualifier",
    "comparison",
    "analogy",
    "unknown",
]
MISSING = re.compile(
    language.UNCERTAIN
    + r"|ليس(?:ت)? (?:معلوم|معروف|واضح)|نجهل|يجهل|موضع شك|لم يرد|لا خبر|يتعذر|لم يتسن|لا تتوفر|لم يصل|لم تصدر|لم تسجل|لا معلومات|لم يتم|لا دليل|دون ان نعرف|لم يتاكد|لم يتقرر"
)
NEG_CMP = re.compile(r"(?<!\w)[وف]?(?:لا|لم|لن|ليس|ليست|الا|غير|عدم|ما)(?!\w)")


def abstain():
    return dict(
        predicted_state="DEFER",
        topic=None,
        authority="NONE",
        licensed=False,
        probabilities=None,
    )


def resolve(t, f):
    """Expose a single scope decision, not a conflicting legacy analysis."""
    raw = t.encode()
    base = language.canon(raw[: f[0]].decode().rstrip(" ،,؛;"))
    fact = language.canon(raw[f[0] : f[1]].decode())
    pending = bool(MISSING.search(fact))
    coarse = language.lexical_binding(t, f)
    rel = coarse["relation"]
    strict = scope6.parse(t)
    if strict.get("kind") == "quantity":
        # Conversions are accepted only with one plain observed quantity in a
        # compatible dimension, and with an independently matching operator.
        if (
            strict["reason"] == "different_units"
            and rel == "QUANTITY"
            and strict["op"] == coarse.get("op")
            and not NEG_CMP.search(fact)
            and coarse.get("state") in LABELS
            and not pending
            and re.fullmatch(r"[\w ]+\d+(?:\.\d+)?\s*\w+", fact)
        ):
            coarse["path"] = "compatible_unit_conversion"
            return coarse, language.link_span(t, f, coarse), pending
        s = strict["state"]
        if (
            strict.get("op")
            and strict["reason"] == "unresolved_observation"
            and pending
            and not language.NUM.search(fact)
        ):
            s = "INCOMPLETE"
        if pending and s != "DEFER" and strict["reason"] != "alternatives":
            s = "INCOMPLETE"
        item = dict(
            relation="QUANTITY",
            state=s,
            op=strict["op"],
            scope=strict,
            rule=language.record(t, 0, f[0]),
            fact=language.record(t, *f),
            path="scoped",
            source=hashlib.sha256(raw).hexdigest(),
        )
        loc = strict["cue"]
        topic = (
            dict(language.record(t, *loc), criterion="12")
            if loc
            else language.link_span(t, f, item)
        )
        return item, topic, pending
    topic = language.link_span(t, f, coarse)
    if rel in ("QUANTITY", "ORDER"):
        # No unchecked fall-through to the positive operator for a negated rule.
        if NEG_CMP.search(base) or (NEG_CMP.search(fact) and not pending):
            coarse = dict(coarse, state="DEFER", op=None, path="unresolved_polarity")
        elif (
            pending
            and not NEG_CMP.search(base)
            and len(language.NUM.findall(fact)) == 0
        ):
            coarse = dict(coarse, state="INCOMPLETE")
        elif pending and coarse["state"] != "DEFER":
            coarse = dict(coarse, state="INCOMPLETE")
    elif rel == "ANALOGY":
        # Retain explicit qualifying properties, including those after a comparator.
        txt = raw[: f[0]].decode().rstrip(" ،,؛;")
        words = list(re.finditer(r"\S+", txt))
        tokens = [language.canon(z.group()) for z in words]
        markers = {
            "بجامع",
            "لجامع",
            "لعلة",
            "لانها",
            "لانه",
            "لوجود",
            "بسبب",
            "لغياب",
            "لانعدام",
            "لعدم",
            "لخلوه",
            "لخلوها",
            "لتماثل",
            "لاشتراكهما",
            "لاتحاد",
            "بعلة",
        }
        for i, k in enumerate(tokens):
            if k not in markers:
                continue
            end = next(
                (
                    j
                    for j in range(i + 1, len(tokens))
                    if tokens[j]
                    in (
                        "قياسا",
                        "ويقاس",
                        "وتقاس",
                        "ويقترح",
                        "ونبحث",
                        "فهل",
                        "ونقيس",
                        "والحق",
                        "فيلحق",
                        "وتلحق",
                        "ونريد",
                        "وكذلك",
                        "ونقترح",
                    )
                ),
                len(tokens),
            )
            if 1 <= end - i <= 7:
                a = len(txt[: words[i].start()].encode())
                b = len(txt[: words[end - 1].end()].encode())
                topic = dict(language.record(t, a, b), criterion="15")
            break
    return coarse, topic, pending


def prepare(text, terms, focus, options, old_scores, lex, deep, x, norm, weights, np):
    if not focus or not options or focus != language.eligible(text, terms):
        return None
    head, v = language.vector(x, norm, terms, focus, weights, np)
    if v.shape != (len(terms), 31):
        raise ValueError("joint features")
    cur = language.decide(
        text, terms, focus, options, old_scores, lex, deep, head, v[:, :19], np
    )
    card, linked, pending = resolve(text, focus)
    rel = card["relation"]
    state = card.get("state")

    def ballot(active):
        return [float(active and state == s) for s in LABELS]

    j = next(i for i, t in enumerate(terms) if t["utf8_span"][0] >= focus[0])
    qualifier = v[j:, 27:30].mean(0)
    signals = [
        lex.tolist(),
        deep.tolist(),
        head.tolist(),
        qualifier.tolist(),
        ballot(rel in ("QUANTITY", "ORDER")),
        ballot(rel == "ANALOGY" and state != "INCOMPLETE"),
        [0.0, float(pending), 0.0],
    ]
    active = linked or cur["topic"]
    a, b = active["utf8_span"]
    ids = [
        i
        for i, r in enumerate(terms)
        if r["utf8_span"][1] > a and r["utf8_span"][0] < b
    ]
    if not ids:
        raise ValueError("unbound topic")
    semantics = v[ids, 19:].mean(0)
    rule = language.canon(text.encode()[: focus[0]].decode())
    block_signals = [
        float(bool(re.search(rx, rule)))
        for rx in (
            "مانع|يحول|تحول|منع|يحجب|حظر|يبطل|يسقط|يلغي",
            "ما لم|الا اذا|باستثناء|لا يسري|يستثني",
            "غياب|انعدام|افتقار|لعدم|فقدان|تخلف",
            "بشرط|يشترط|شريطة|عند|متي|اذا",
        )
    ]
    hint = "blocker" if semantics[7] > semantics[6] else "condition"
    return dict(
        signals=signals,
        meaning=card,
        linked=linked,
        pending=pending,
        learned_topic=cur["topic"],
        predicted_qualifier=cur["predicted_qualifier"],
        qualifier=language.record(text, *focus),
        joint_state=cur["joint_state"],
        mixed=cur["mixed"],
        proposed_kind=hint,
        operator_vote=OPS[int(semantics[:6].argmax())] if rel == "QUANTITY" else None,
        kind_features=block_signals
        + [float(semantics[7] - semantics[6])]
        + v[ids, 4:19].mean(0).tolist(),
    )


def probabilities(signals, params, np, temperature=True):
    x = np.asarray(signals, dtype=float)
    if x.shape != (len(CHANNELS), 3) or not np.isfinite(x).all():
        raise ValueError("channels")
    x = (x - x.mean(1, keepdims=True)) / np.asarray(params["scale"])[:, None]
    u = np.asarray(params["weights"]) @ x + np.asarray(params["bias"])
    if temperature:
        u /= params["temperature"]
    out = np.exp(u - u.max())
    if not np.isfinite(out).all():
        raise ValueError("invalid scores")
    return (out / out.sum()).tolist()


def merge(cur, prior_topic, prior_state, params, np):
    if cur is None:
        return abstain()
    p = probabilities(cur["signals"], params, np)
    neural = language.triad.state(p)
    card = cur["meaning"]
    rel = card["relation"]
    s = card["state"]
    topic = cur["linked"] or prior_topic
    # Arithmetic takes priority only after binding; it remains conditional on the parse.
    if s == "DEFER":
        status, route = "DEFER", "SCOPE"
    elif rel in ("QUANTITY", "ORDER"):
        status, route = s, "COMPARISON"
    elif cur["pending"]:
        status, route = "INCOMPLETE", "KNOWLEDGE_GAP"
    elif rel == "ANALOGY" and s == "BLOCKED" and card.get("branch") is False:
        status, route = "BLOCKED", "ABSENT_PROPERTY"
    elif rel == "ANALOGY":
        status, route = neural, "ANALOGY_PROPOSAL"
    else:
        status, route = prior_state, "BASE"
        if neural == "BLOCKED" and p[2] > 0.80 and prior_state == "SUFFICIENT":
            status, route = "BLOCKED", "VETO_PROPOSAL"
    # A typed role is a prediction only. Its training target is the benchmark's
    # condition/blocker convention, not a real-world determination.
    row = np.asarray(cur["kind_features"])
    z = (row - params["role_mean"]) / params["role_scale"]
    role = (
        "blocker"
        if z @ params["role_weight"] + params["role_bias"] > 0
        else "condition"
    )
    if rel in ("QUANTITY", "ORDER", "ANALOGY"):
        role = "condition"
    if topic is None:
        status = "DEFER"
    return dict(
        {
            k: v
            for k, v in cur.items()
            if k not in ("signals", "kind_features", "linked")
        },
        role=role,
        topic=topic,
        route=route,
        predicted_state=status,
        probabilistic_state=neural,
        probabilities=[round(q, 7) for q in p],
        probability_order=list(LABELS),
        authority="NONE",
        licensed=False,
    )
