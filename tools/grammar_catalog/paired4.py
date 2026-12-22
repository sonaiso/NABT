"""Language binding for a single postposed qualification. All outputs are review only."""

import hashlib
import re
import unicodedata
from fractions import Fraction

if __package__:
    from . import meaning
    from . import sanad116 as triad
    from .fiber116_open import encode, decode
else:
    import meaning, triad
    from reader import encode, decode

LABELS = ("SUFFICIENT", "INCOMPLETE", "BLOCKED")


def canon(s):
    return (
        "".join(
            str(unicodedata.decimal(c)) if c.isdecimal() else c
            for c in s
            if not unicodedata.category(c).startswith("M") and c != "ـ"
        )
        .translate(str.maketrans("أإآٱى٫−", "ااااي.-"))
        .strip()
    )


def hit(rx, x):
    return re.search(rx, x) is not None


UNITS = {}
for dimension, k, names in [
    ("mass", 1000, "كيلوغرام كيلوغرامات كيلوجرام كغ كجم كيلو"),
    ("mass", 1, "غرام غرامات جرام جرامات غ جم"),
    ("length", 1000, "متر امتار امتارا م"),
    ("length", 10, "سنتيمتر سم"),
    ("length", 1, "مليمتر ملم مم"),
    ("time", 3600, "ساعة ساعات ساعه"),
    ("time", 60, "دقيقة دقائق"),
    ("time", 1, "ثانية ثوان ثواني"),
    ("year", 1, "عام اعوام سنوات سنة سنين"),
    ("day", 1, "يوم ايام"),
    ("volume", 1000, "لتر لترات"),
    ("volume", 1, "مليلتر ملليلتر مل"),
    ("degree", 1, "درجة درجات"),
    ("point", 1, "نقطة نقاط"),
    ("page", 1, "صفحة صفحات"),
    ("percent", 1, "٪ % بالمئة بالمائة"),
]:
    for name in names.split():
        UNITS[name] = (dimension, k)
NUM = re.compile(r"(?<![\d.])[+-]?\d+(?:\.\d+)?(?![\d.])")


def amount(s, m):
    # Do not allow a missing or unrecognized unit to stand in for a different one.
    t = re.match(r"\s*([ء-ي]+|[%٪])", s[m.end() :])
    word = t.group(1) if t else ""
    if word in {
        "بالضبط",
        "تماما",
        "علي",
        "فاقل",
        "فاكثر",
        "فقط",
        "فحسب",
        "كاحد",
        "كحد",
        "لا",
        "من",
        "او",
        "فوق",
        "دون",
    }:
        word = ""
    if word.endswith("ا") and (word[:-1] in UNITS or len(word) > 3):
        word = word[:-1]
    if word.startswith("ال") and word[2:] in UNITS:
        word = word[2:]
    return (Fraction(m.group()), *UNITS.get(word, (word or "#", 1)))


def relation(s):
    keys = [
        (
            "GE",
            r"حدا ادني|ادناه|بحد ادني|بحدها الادني|(?:ا?لا |لن )(?:[يت]قل|[يت]نقص) .* عن |(?:ا?لا |لن )(?:[يت]قل|[يت]نقص|[يت]نخفض|[يت]دنو|[يت]هبط)|ليس اقل|علي الاقل|(?:ك?حد|الحد|حده|حدها) (?:ال)?ادني|فاكثر|او (?:اكثر|يزيد|تزيد)|فما فوق|علي الاقل|≥|>=",
        ),
        (
            "LE",
            r"حدا اقصي|اقصاه|بحد اقصي|بحدها الاقصي|(?:ا?لا |لن )(?:[يت]زيد|[يت]ت?جاوز|[يت]علو|[يت]عدي|[يت]فوق)|ليس اكثر|علي الاكثر|(?:ك?حد|الحد|حده|حدها) (?:ال)?اقصي|فاقل|او اقل|فما دون|علي الاكثر|≤|<=",
        ),
        (
            "LT",
            r"(?:^| )قل .* عن|قلت .* عن|اقل من|ادني من|دون |[يت]قل عن|تقل .* عن|يقل .* عن|[يت]نخفض عن|تحت |<",
        ),
        (
            "GT",
            r"[يت]?ت?جاوز|يزيد|تزيد|زاد|زادت|اكبر من|اعلي من|اكثر من|[يت]فوق|فوق |يفاق|تخطي|تتخطي|>",
        ),
        (
            "EQ",
            r"ساوي |ساوت |بالتساوي|بالتحديد|تساوي|يساوي|يساوي|تساوي|مساو|بالضبط|تماما|حصرا|تطابق|يطابق|مساواة|تعادل|يعادل|محددا ب|بعينه|=",
        ),
    ]
    for label, rx in keys:
        if hit(rx, s):
            return label
    if hit("يبلغ|تبلغ|بلغت|بلغ ", s):
        return "GE"
    return None


UNCERTAIN = (
    r"مجهول|غير (?:معلوم|معروف|محدد|مؤكد|محسوم|متحقق|موثق|واضح|متاح|مثبت)|"
    r"لم (?:[نيت]?(?:عرف|علم|حسم|فحص|تحقق|حدد|ق[اس]|[يت]ضح|ختبر|ثبت|تبين|سجل|ق[ي]س|بت|تاكد|رد|تضح|ذكر|توفر|علن|حصل|بين)|ن[د]ر)|"
    r"تعذر|ما زال.{0,18}(?:قيد|معلق|ينتظر)|لا (?:نعرف|نعلم|ندري|يعرف|يدري|نعلم|يتضح|يتبين|يعلم)|"
    r"قيد (?:التحقق|البحث|التحليل|الفحص|الاختبار|التدقيق|الدراسة)|بانتظار|ننتظر|ما اذا|(?:^| )هل |لم .{0,22} بعد"
)
ANALOGY = r"لعلة|بجامع|لجامع|الجامع|العلة|بعلة|اشتراك|لاتحاد|بسبب مشترك|بوجه الشبه|لتماثل|قياسا علي|[يت]قاس |[يت]لحق |الحاق |معاملة |لاشتراك|لوجود .{1,30} فيهما|لمشارك"
DENY = r"(?:^| )[وف]?(?:لم|لا|لن|بلا|غير|ليس[ت]?|دون|عديم|خالي?[ةا]?|منعدم[ة]?|يفتقر|تفتقر|يفقد|تفقد|يخلو|تخلو|مقاوم[ة]?|يمتنع|تمتنع) |انتف|انعدام|عدم |غياب |خلو |افتقار|زوال|استحال|فقدان|يستحيل|استبعد|ينفي|نفي |نفت |استبعد|انتزع|منيع"


def stems(s):
    out = set()
    for w in re.findall("[ء-ي]+", s):
        for t in [w, re.sub("^(?:[وبفكل]?ال|لل|و|ف|ب|ل)", "", w)]:
            t = re.sub("(?:هما|هما|هم|ها|ه|ة|ات|ان|ين|ا)$", "", t)
            if len(t) >= 3:
                out.add(t)
                if len(t) >= 4 and t[0] in "يتن":
                    out.add(t[1:])
                if len(t) >= 5 and t[:2] in ("ين", "تن", "ان"):
                    out.add(t[2:])
    return out - {
        "عند",
        "حكم",
        "اصل",
        "فحص",
        "نتيج",
        "اثبت",
        "ثبوت",
        "اثناء",
        "بسبب",
        "تقرير",
        "شرط",
        "مثل",
        "فقط",
        "نفس",
        "ايض",
        "وجود",
        "علي",
        "علل",
        "علة",
        "ثبت",
        "وهي",
        "انه",
        "بين",
    }


def record(t, a, b):
    return {"utf8_span": [int(a), int(b)], "surface": t.encode()[a:b].decode()}


def bind(t, focus):
    if (
        decode(encode(t)) != t
        or not focus
        or tuple(focus) != tuple(triad.segment(t) or ())
    ):
        return {"state": "DEFER", "relation": "OUT_OF_SCOPE"}
    a, b = focus
    base = canon(t.encode()[:a].decode().rstrip(" ،,؛;"))
    tail = canon(t.encode()[a:b].decode())
    card = {
        "source": hashlib.sha256(t.encode()).hexdigest(),
        "rule": record(t, 0, a),
        "fact": record(t, a, b),
    }

    def emit(rel, status, **fields):
        return dict(card, relation=rel, state=status, **fields)

    if any(c in t for c in "«»“”؟?"):
        return emit("SCOPE", "DEFER")
    pending = hit(UNCERTAIN, tail)
    op = relation(base)
    limits = list(NUM.finditer(base))
    if (
        limits
        and op
        and hit(
            r"لا يساوي|لا تساوي|ليس مساو|ليست مساوي|لا تعادل|لا يعادل|بين .* و", base
        )
    ):
        return emit("QUANTITY", "DEFER")
    if op and limits:
        seen = list(NUM.finditer(tail))
        if (
            len(limits) != 1
            or len(seen) > 1
            or hit(r"٬|[/]|[0-9] *[-–] *[0-9]", base + " " + tail)
        ):
            return emit("QUANTITY", "DEFER", op=op)
        x = amount(base, limits[0])
        y = amount(tail, seen[0]) if seen else None
        if pending:
            y = None
        if y and hit(
            r"لم |ليس |تقريب|نحو |اكثر من|اقل من|قرابة |حوالي |[%٪] من ", tail
        ):
            return emit("QUANTITY", "DEFER", op=op)
        return emit(
            "QUANTITY",
            meaning.measure(op, x, y),
            op=op,
            limit=list(map(str, x)),
            observed=list(map(str, y)) if y else None,
        )
    if op and hit("الحد|حده|حدها|العتبة|النصاب", base):
        hi = hit("فوق |اعلي من |تجاوز |تخطي |يزيد علي", tail)
        lo = hit("دون |اقل من |ادني من |تحت |انخفض عن", tail)
        eq = hit("يساوي |تساوي |يعادل |بقدر |مساو", tail)
        if sum([hi, lo, eq]) > 1 or hit("لا |ليس |لم يتجاوز", tail) and not pending:
            return emit("ORDER", "DEFER")
        v = (int(hi) - int(lo)) if (hi or lo or eq) and not pending else None
        return emit("ORDER", meaning.compare(op, 0, v), op=op, position=v)
    relation_card = shared_condition(base, tail, pending)
    if relation_card:
        return dict(card, **relation_card)
    link = re.search(ANALOGY, base)
    if link:
        # The stated base is a premise of the textual analogy, not a verified world fact.
        prop = re.split(
            r"لعلة|بجامع|لجامع|العلة|بعلة|اشتراكهما في|لاتحاد|لجامع|وجه الشبه|لتماثل|لوجود",
            base,
        )[-1]
        support = sorted(stems(prop) & stems(tail))
        entities = (
            sorted((stems(base[: base.rfind(prop)]) - stems(prop)) & stems(tail))
            if prop != base
            else []
        )
        # In explicit assimilation constructions, the entity before the
        # comparator is the target. Repeating only the original is no proof.
        parts = re.split(
            r" (?:بال|كال|علي |معاملة |قياسا علي |مثل )",
            base[: base.rfind(prop)],
            maxsplit=1,
        )
        target_match = True
        if len(parts) == 2:
            target_match = bool(
                stems(parts[0]) & stems(tail)
                or hit("الفرع|هذا ايضا|هي ايضا|هو ايضا", tail)
            )
        if hit("لكن |بل |غير ان |بينما |بخلاف |لم ينتف|لا ينتف|عدم غياب|ليس غير", tail):
            return emit("ANALOGY", "DEFER", shared=support)
        negate = hit(DENY, tail)
        if pending:
            branch = None
        elif negate:
            branch = (
                False
                if (support and target_match)
                or (entities and target_match)
                or hit("العلة|الجامع|الصفة|الخاصية|الوصف", tail)
                else None
            )
        elif support and entities and target_match:
            branch = True
        else:
            branch = None
        return emit(
            "ANALOGY",
            meaning.analogy(True, branch),
            branch=branch,
            shared=support,
            target_match=target_match,
            entity_overlap=entities,
            source_assumed=True,
            world_verified=False,
        )
    if pending:
        return emit("UNRESOLVED", "INCOMPLETE")
    return emit("OPEN", None)


def verify(t, card):
    return (
        card == bind(t, triad.segment(t))
        and card.get("source") == hashlib.sha256(t.encode()).hexdigest()
    )


def eligible(text, terms):
    f = triad.sparse(text, terms, encode)
    focus = triad.segment(text) if f else None
    if not focus:
        return None
    a, b = focus
    tail = text.encode()[a:b].decode()
    if (
        tail.startswith(("«", "“", "‘", "هل ", "أين ", "متى "))
        or any(c in text for c in "؟?")
        or not all(
            re.search(r"[ء-غف-ي]", s) for s in (text.encode()[:a].decode(), tail)
        )
    ):
        return None
    return focus


def vector(x, norm, terms, focus, weights, np):
    h = x * (1 / np.sqrt((x * x).mean(1, keepdims=True) + np.float32(1.0e-5))) * norm
    ids = [i for i, t in enumerate(terms) if t["utf8_span"][0] >= focus[0]]

    def unit(a):
        return a / np.maximum(1e-8, np.linalg.norm(a, axis=1, keepdims=True))

    pooled = unit(np.stack([h[ids].mean(0), h[ids[0]], h[ids[-1]], h[-1]]))
    score = pooled.ravel() @ weights["w"] + weights["b"]
    u = unit(h)
    left = np.roll(u, 1, axis=0)
    left[0] = 0
    right = np.roll(u, -1, axis=0)
    right[-1] = 0
    votes = (
        np.concatenate([u, 0.5 * left, 0.65 * right], axis=1) @ weights["v"]
        + weights["c"]
    )
    if not np.isfinite(votes).all() or not np.isfinite(score).all():
        raise ValueError("nonfinite decision")
    return score, votes[:-1]


def decide(text, terms, focus, options, old_scores, lex, deep, score, votes, np):
    if not focus or not options:
        return {"predicted_state": "DEFER", "topic": None, "authority": "NONE"}
    choices = []
    for a, b, i, j in options:
        vs = votes[i : j + 1]
        edge = votes[i, 0] + votes[j, 1] + 0.33 * float((vs[:, 2] - 0.4).sum())
        edge -= 0.08 * (a != terms[i]["utf8_span"][0])
        choices.append(edge + 1.4 * vs[:, 4:].mean(0))
    anchor = [i for i, o in enumerate(options) if o[1] <= focus[0]]
    if not anchor:
        raise ValueError("No antecedent")

    def best(matrix):
        i, h = divmod(int(matrix[anchor].argmax()), 15)
        a, b = options[anchor[i]][:2]
        return dict(record(text, a, b), criterion=f"{h + 1:02}")

    matrix = np.asarray(choices) + 0.2 * (old_scores - old_scores.mean()) / max(
        1e-6, float(old_scores.std())
    )
    topic = best(matrix)
    predicted = terms[int(votes[:, 3].argmax())]["utf8_span"][0]
    qualifier = record(text, predicted, terms[-1]["utf8_span"][1])
    # The joint head breaks disagreement between the two prior channels.
    mixed = lex + deep + (score if lex.argmax() != deep.argmax() else 0)
    combined = triad.state(mixed.tolist())
    card = bind(text, focus)
    final = card["state"] or combined
    return {
        "predicted_state": final,
        "mixed": combined,
        "topic": topic,
        "joint_state": triad.state(score.tolist()),
        "prior_topic": best(old_scores),
        "predicted_qualifier": qualifier,
        "meaning": card,
        "authority": "NONE",
        "licensed": False,
    }


def propose(text, x, z, norm, *, terms, focus, options, old_scores, logits, extra, np):
    import io, json

    if not eligible(text, terms) or focus != triad.segment(text):
        raise ValueError("scope")
    with np.load(
        io.BytesIO(triad.read_asset("joint3.npz")), allow_pickle=False
    ) as weights:
        score, votes = vector(x, norm, terms, focus, weights, np)
    params = json.loads(triad.read_asset("contrast.json"))
    scale = params["unit"]
    lex = np.array(triad.logits(triad.sparse(text, terms, encode), params)) / scale
    deep = params["neural_multiplier"] * np.rint(extra * scale) / scale
    out = decide(text, terms, focus, options, old_scores, lex, deep, score, votes, np)
    out["direct"] = LABELS[int(logits[-1, 5:].argmax())]
    return out


def link_span(text, focus, card):
    """Prefer a complete explicit operator over a learned substring.
    Fallback retains the previous span decoder and separately records the new head."""
    rule = text.encode()[: focus[0]].decode().rstrip(" ،,؛;")
    words = list(re.finditer(r"\S+", rule))
    norm = [canon(w.group()) for w in words]

    def one(i, j, code):
        left = len(rule[: words[i].start()].encode())
        right = len(rule[: words[j].end()].encode())
        return dict(record(text, left, right), criterion=code)

    if card["relation"] == "QUANTITY":
        pos = [i for i, w in enumerate(norm) if NUM.search(w)]
        if len(pos) != 1:
            return None
        i = pos[0]
        j = i
        if j + 1 < len(words) and norm[j + 1] not in (
            "علي",
            "كحد",
            "بالضبط",
            "فقط",
            "او",
            "فاكثر",
            "فاقل",
            "تماما",
            "فما",
            "لا",
        ):
            j += 1
        k = i
        for h in range(max(0, i - 4), i):
            if hit(
                r"^(?:الا|لا|لم|يزيد|تزيد|زاد|زادت|ادني|اقل|اكثر|اكبر|اعلي|حد|الحد|يفوق|تفوق|تجاوز|يتجاوز|تتجاوز|يقل|تقل|دون|فوق|يساوي|تساوي|مساويا|يعادل|تعادل|ساوي|قل|بلغ|بلغت|يبلغ|تبلغ|بالضبط|بحد)$",
                norm[h],
            ):
                k = h
                break
        if (
            j + 2 < len(norm)
            and norm[j + 1] in ("علي", "كحد", "او", "فما")
            and norm[j + 2]
            in ("الاقل", "الاكثر", "اكثر", "اقل", "اقصي", "ادني", "فوق", "دون")
        ):
            k = i
            j += 2
        elif j + 1 < len(norm) and norm[j + 1] in (
            "بالضبط",
            "تماما",
            "فقط",
            "فاقل",
            "فاكثر",
        ):
            j += 1
        return one(k, j, "12")
    if card["relation"] == "ORDER":
        for i, w in enumerate(norm):
            if w in ("معيار", "ضابط", "شرط"):
                stop = next(
                    (
                        j
                        for j in range(i + 1, len(norm))
                        if norm[j] in ("وهو", "وهي", "اي", "اذا", "ان")
                    ),
                    None,
                )
                if stop and stop - i <= 5:
                    return one(i, stop - 1, "12")
    if card["relation"] == "ANALOGY":
        for i, w in enumerate(norm):
            if w in (
                "لعلة",
                "بجامع",
                "لجامع",
                "لاشتراكهما",
                "بعلة",
                "لاتحادهما",
                "لوجود",
                "بسبب",
                "لعلة",
                "لاشتراك",
                "لانه",
                "لانها",
                "لان",
                "لاشتماله",
            ):
                if 1 < len(norm) - i <= 5:
                    return one(i, len(norm) - 1, "15")
    return None


def shared_condition(base, tail, pending):
    """A shared negative property requires negative polarity on both sides.
    A simple syntactic overlap is reported as a heuristic, never a license."""
    relation = re.search(
        r"(?:^| )(?:[ونييت]?قيس|يقاس|تقاس|قياسا|كقياس|[ونيت]?لحق|الحاق|اسوة|كحال|كحكم|علي غرار|كما|مثل|معاملة|بجامع|لعلة|بعلة|لاشتراكهما|لجامع|للاتحاد|تشبيها|شان|نفس حكم)(?: |$)",
        base,
    )
    if not relation:
        return None
    # Ordinary resemblance without any causal premise remains a neural proposal.
    marker = re.search(
        r"(?:^| )(?:لان(?:ه|ها|هما)?|لما كانت?|اذ|بجامع|لجامع|لاشتراكهما|لوجود|بعلة|لعلة|بسبب|لتماثل|لاتحاد|لاشتراك|لارتفاع|لاشتمال[ها]*|لاتصافهما|حيث|لعدم|لخلو[ها]*|لكون[ها]*)(?: |$)",
        base,
    )
    if not marker:
        return None
    last = base[marker.start() :].strip()
    if marker.start() < relation.start():
        last = base[marker.start() : relation.start()].strip()
    if not last:
        return None
    common = sorted(stems(last) & stems(tail))
    prefix = (
        base[: marker.start()]
        if marker.start() > relation.start()
        else base[relation.start() :]
    )
    part = re.split(
        r" (?:بال|كال|علي |معاملة |قياسا علي |مثل |كما |اسوة |اسوة ب|كحكم |شان |بجامع )",
        prefix,
        maxsplit=1,
    )[0]
    subject = sorted(stems(part) & stems(tail))
    if hit(r"لكن |بل |بينما |لم ينتف|لا ينتف|عدم غياب|ليس غير|بخلاف ", tail):
        return dict(state="DEFER", relation="ANALOGY", reason="scope")

    def polarity(s):
        return hit(DENY, s) or hit(
            r"خلو|غياب |عدم |افتقار|انقطاع|من دون |(?:^| )[وف]?[يت]خلو|منعدمة|انعدام|تفتقر|افتقد",
            s,
        )

    required = not polarity(last)
    observed = not polarity(tail)
    linked = bool(subject and common)
    # A definite contradiction of the asserted property may invalidate a transfer.
    if pending:
        matches = None
    elif linked:
        matches = required == observed
    elif (
        subject
        and not observed
        and required
        and hit("العلة|الجامع|الصفة|الخاصية|الوصف", tail)
    ):
        matches = False
    else:
        matches = None
    return dict(
        relation="ANALOGY",
        state=meaning.analogy(True, matches),
        branch=matches,
        source_assumed=True,
        world_verified=False,
        required_positive=required,
        observed_positive=None if pending else observed,
        lexical_subject=subject,
        shared=common,
    )


def route(text, current, old_topic, old_state):
    if current.get("topic") is None:
        return dict(current)
    obj = dict(current)
    f = triad.segment(text)
    card = current["meaning"]
    focus = link_span(text, f, card)
    target = card["relation"] in ("QUANTITY", "ORDER", "ANALOGY")
    obj["learned_topic"] = current["topic"]
    obj["unconstrained"] = current["mixed"]
    if target:
        # If a hard assertion is not aligned with the evidence onset,
        # decline the proposal. A missing clause never permits a grant.
        obj["route"] = "SEMANTIC"
        obj["topic"] = focus or current["topic"]
        if current["predicted_qualifier"]["utf8_span"][0] != f[0]:
            obj["predicted_state"] = "DEFER"
    else:
        if not old_topic or not old_state:
            raise ValueError("previous output required")
        obj["route"] = "PRESERVED"
        obj["topic"] = old_topic
        obj["predicted_state"] = old_state
        if card["relation"] == "UNRESOLVED" and current["joint_state"] == "INCOMPLETE":
            obj["predicted_state"] = "INCOMPLETE"
            obj["route"] = "EPISTEMIC"
    return obj
