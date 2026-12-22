"""Advisory parsing for one Arabic quantitative condition and one observation.

The observation can itself be a disjunction of two explicit measurements.

All source offsets are half-open UTF-8 byte offsets. No unit conversion.
"""

import operator
import re
import unicodedata
from fractions import Fraction

_COMPLEMENT = dict(GT="LE", LE="GT", LT="GE", GE="LT", EQ="NE", NE="EQ")
_TEST = dict(
    GT=operator.gt,
    GE=operator.ge,
    LT=operator.lt,
    LE=operator.le,
    EQ=operator.eq,
    NE=operator.ne,
)


def invert(op):
    return _COMPLEMENT.get(op) if type(op) is str else None


def decide(op, limit, observed):
    if invert(op) is None or type(limit) is not int:
        return "DEFER"
    if observed is None:
        return "INCOMPLETE"
    if type(observed) is not int:
        return "DEFER"
    return "SUFFICIENT" if _TEST[op](observed, limit) else "BLOCKED"


def _compare(op, limit, fact_op, value):
    # Cross multiplication by a common positive denominator preserves order.
    x = limit.numerator * value.denominator
    y = value.numerator * limit.denominator
    if fact_op == "EQ":
        return decide(op, x, y)
    # Each predicate has constant truth on each open cell and on each
    # singleton boundary. Double the scale for an exact midpoint witness.
    a, b = sorted((2 * x, 2 * y))
    verdicts = {
        decide(op, 2 * x, p)
        for p in (a - 1, a, x + y, b, b + 1)
        if _TEST[fact_op](p, 2 * y)
    }
    return verdicts.pop() if len(verdicts) == 1 else "INCOMPLETE"


def _normalize(text):
    buf, starts, ends = [], [], []
    pos = 0
    for c in text:
        start = pos
        pos += len(c.encode())
        if unicodedata.category(c).startswith("M") or c == "ـ":
            if ends:
                ends[-1] = pos
            continue
        starts.append(start)
        ends.append(pos)
        if c.isdecimal():
            c = str(unicodedata.decimal(c))
        buf.append(c.translate(_FOLD))
    return "".join(buf), starts, ends


_FOLD = str.maketrans("إآٱى٫−", "اااي.-")  # distinguish ألّا from إلّا
_UNIT = {}
for group in (
    "كلمة كلمات",
    "نسخة نسخ",
    "ليلة ليال ليالي",
    "مرة مرات",
    "دينار دنانير",
    "واط واطات",
    "فولت",
    "مقعد مقاعد",
    "حرف حروف",
    "جنيه جنيهات",
    "مشارك مشاركين مشاركون",
    "طالب طلاب",
    "شهر اشهر شهور",
    "هكتار هكتارات",
    "متر امتار م",
    "سنتيمتر سنتيمترات سم",
    "مليمتر مليمترات ملم مم",
    "كيلومتر كيلومترات كم",
    "كيلوغرام كيلوغرامات كيلوجرام كيلوجرامات كغ كجم",
    "غرام غرامات جرام جرامات غ جم",
    "طن اطنان",
    "ساعة ساعات",
    "دقيقة دقائق",
    "ثانية ثوان ثواني",
    "يوم ايام",
    "سنة سنوات عام اعوام",
    "لتر لترات",
    "ملليلتر مليلتر مل",
    "درجة درجات",
    "نقطة نقاط",
    "صفحة صفحات",
    "٪ % بالمئة بالمائة",
    "ريال ريالات",
    "دولار دولارات",
):
    for name in group.split():
        _UNIT[name] = group.split()[0]

_RULE = re.compile(
    r"(?<!\w)[وف]?(?:اذا|عندما|بشرط|شرط|الشرط|يشترط|تشترط|"
    r"شريطة|يلزم|يجب|ينبغي|كل(?=\s+\w+\s+ب(?:طول|وزن|عرض|عمق|حجم|ارتفاع))|يشترطون|متي|ان\s+كان|علي\s+ان)(?!\w)"
)
_NUM = re.compile(r"(?<![\d.])[+-]?\d+(?:\.\d+)?")
_UNIT_RX = re.compile(r"\s*([ء-ي]+|[%٪])")
_NEG = re.compile(r"(?<!\w)[وف]?(?P<n>لم|لن|لا|ليس|ليست|ألا|غير|عدم|ما)(?!\w)")
_BLOCK_NEG = re.compile(
    r"(?<!\w)[وف]?(?:الا|بلا|نفي|انتفاء|انعدام|منفي|منفية|"
    r"ينفي|تنفي|انتفي|ماسوي|محال|استحالة)(?!\w)"
)
_ALTERNATIVE = re.compile(r"(?<!\w)[وف]?اما(?!\w)")
_PRED = re.compile(
    r"(?<!\w)[وف]?(?P<verb>"
    r"(?P<GT>[يت]ت?جاوز|تجاوزت?|[يت]ز(?:يد|د)|زادت?|[يت]فوق|[يت]تعدي|"
    r"اكثر\s+من|اكبر\s+من|اعلي\s+من|فوق)"
    r"|(?P<LT>[يت]قل|قلت?|[يت]نخفض|اقل\s+من|ادني\s+من|دون)"
    r"|(?P<NE>(?:اختلفت?|[يت]ختلف)(?=(?:\s+\w+){0,3}\s+عن\b)|[يت]باين\s+مع)"
    r"|(?P<EQ>[يت]ساوي?|[يت]عادل|ساوي|مساو(?:ي[اة]?)?|بالضبط)"
    r"|(?P<GE>علي\s+الاقل|(?:الحد|بحد|حده)\s+(?:ال)?ادني)"
    r"|(?P<LE>علي\s+الاكثر|(?:الحد|بحد|حده)\s+(?:ال)?اقصي)"
    r"|(?P<reach>[يت]بلغ|بلغت?)"
    r")(?!\w)|(?P<sign>>=|<=|!=|≤|≥|≠|=|<|>)"
)
_SIGNS = {
    ">=": "GE",
    "≥": "GE",
    "<=": "LE",
    "≤": "LE",
    "!=": "NE",
    "≠": "NE",
    "=": "EQ",
    "<": "LT",
    ">": "GT",
}
_UNKNOWN = re.compile(
    r"(?<!\w)[وف]?(?:ليس(?:ت)?\s+(?:معلوم|معروف|واضح)[ةا]?|مجهول[ةا]?|غير\s+(?:معلوم|معروف|محدد|مؤكد|متاح|موثق|واضح)[ةا]?"
    r"|(?:لم|لا)\s+(?:[نتيا]?(?:عرف|علم|در[ي]?|تحدد|تضح|تقاس|قاس|حدد|ق[اس]|قس|ثبت|سجل|ذكر|حسم|"
    r"تحقق|حصر|تعين|تسجل|علن|تسلم|توصل|تضح|تبين|تاكد|توفر|علن|قيس|توثق|فحص))"
    r"|تعذر|قيد\s+(?:التحقق|القياس|الفحص)|بانتظار\s+القياس)(?!\w)"
)
_EXCEPT = re.compile(
    r"(?<!\w)[وف]?(?:الا|باستثناء|عدا|سوي|ما\s+لم|لكن|بل|"
    r"او|رغم|تقريبا|نحو|قرابة|حوالي|ربما|لعل|قد|بين|هل)(?!\w)"
)
_ATTR = re.compile(
    r"(?<!\w)[وف]?(?:ال)?(ارتفاع|وزن|طول|عرض|عمق|عمر|حرار|سرع|"
    r"مد|مساف|كتل|قيم|سع|درج|حجم|عدد|راتب|دخل|ضغط|رصيد|معدل|مبلغ|سعر|ثمن|تكلف)"
    r"(?:ة|ت)?(?:ه|ها|هم)?(?!\w)"
)
_TOPIC = re.compile(r"(?<!\w)[وف]?(?:ب|ك)?(ال[ء-ي]{2,})(?!\w)")
_METER = re.compile(
    r"(?<!\w)[وف]?(?:سجل|اظهر|قرا|بين|عرض|يشير|يشهد|يشير الي|دل)\s+(الميزان|المحرار|المقياس|العداد|المؤشر|الجهاز|الحساس|الترمومتر|الفحص|التقرير|الكشف|الاختبار|المختبر|المرصد)(?!\w)"
)


def _owners(s):
    # Restore the article in للطلب. The contraction removes the alif only.
    return set(_TOPIC.findall(s)) | {
        "ال" + k for k in re.findall(r"(?<!\w)[وف]?لل([ء-ي]{2,})(?!\w)", s)
    }


def _attribute(name, unit):
    if name in ("سعر", "ثمن") and unit in ("ريال", "دينار", "دولار", "جنيه"):
        return "ثمن"
    if name in ("مد", "طول") and unit in (
        "ثانية",
        "دقيقة",
        "ساعة",
        "يوم",
        "شهر",
        "سنة",
    ):
        return "مد"
    return name


_MODIFIERS = {
    "الفعلي",
    "الفعلية",
    "الحالي",
    "الحالية",
    "المقاس",
    "القياس",
    "الواقع",
    "المشاهد",
    "الاقل",
    "الاكثر",
    "النتيجة",
}
_PUNCT = " \t\r\n،,؛;:.!"
_OTHER = dict(kind="other", state=None, op=None, cue=None, advisory=True)


def _predicate(s, start, stop, rule):
    part = s[start:stop]
    preds = list(_PRED.finditer(part))
    negs = list(_NEG.finditer(part))
    if len(preds) > 1 or len(negs) > 1:
        return None
    if not preds:
        if negs or rule:
            return None
        return ("EQ", "EQ", start, None)
    m = preds[0]
    base = (
        _SIGNS[m["sign"]]
        if m["sign"]
        else next(k for k in ("LE", "LT", "GE", "GT", "EQ", "NE", "reach") if m[k])
    )
    if base == "reach":
        base = "GE" if rule or negs else "EQ"
    cue = start + (m.start("verb") if m["verb"] else m.start())
    neg = None
    if negs:
        n = negs[0]
        gap = part[n.end() : m.start()].strip()
        # A copula may be followed by a single measurement noun and
        # optional definite possessor. Do not skip arbitrary intervening text.
        if n["n"] == "لم" and re.match(r"^[يت]كن(?!\w)", gap):
            gap = gap[3:].strip()
        elif n["n"] not in ("ليس", "ليست") and gap:
            return None
        if n.end() > m.start():
            return None
        if gap:
            attr = _ATTR.match(gap)
            if not attr or (
                attr.end() < len(gap)
                and not _TOPIC.fullmatch(gap[attr.end() :].strip())
            ):
                return None
        if n["n"] in ("عدم", "ما") or (
            n["n"] == "غير" and not (m["verb"] or "").startswith("مساو")
        ):
            return None
        cue = start + n.start("n")
        neg = (cue, start + n.end())
    return (invert(base) if neg else base, base, cue, neg)


def parse(text):
    if type(text) is not str or len(text) > 10000:
        return dict(_OTHER)
    norm, starts, ends = _normalize(text)
    raw = text.encode()
    s = norm.replace("أ", "ا")
    nums = list(_NUM.finditer(s))
    if not nums:
        return dict(_OTHER)
    first = nums[0]
    markers = list(_RULE.finditer(s, 0, first.start()))
    start = markers[0].end() if markers else 0

    def span(a, b):
        return [starts[a], ends[b - 1]] if b > a else None

    def record(a, b):
        pair = span(a, b)
        if pair is None:
            return None
        return dict(utf8_span=pair, surface=raw[pair[0] : pair[1]].decode())

    def amount(m):
        u = _UNIT_RX.match(s, m.end())
        if not u or len(m[0]) > 128:
            return None
        name = u[1]
        unit = _UNIT.get(name) or (_UNIT.get(name[:-1]) if name.endswith("ا") else None)
        if not unit:
            return None
        val = Fraction(m[0])
        info = dict(
            value=str(val),
            unit=unit,
            number=record(*m.span()),
            measure=record(*u.span(1)),
            utf8_span=span(m.start(), u.end()),
        )
        return val, u.end(), info

    result = dict(
        kind="quantity",
        state="DEFER",
        advisory=True,
        op=None,
        cue=None,
        evidence=None,
        limit=None,
        observed=None,
        observation_op=None,
        trace=[],
        alternatives=[],
    )

    def finish(reason, state="DEFER"):
        result.update(reason=reason, state=state)
        return result

    def log(role, pred, end):
        op, base, i, neg = pred
        result["trace"].append(
            dict(
                role=role,
                base=base,
                op=op,
                negator=record(*neg) if neg else None,
                phrase=record(i, end),
            )
        )

    # Retain the spelling of ألا only in its standalone grammatical position.
    scope = re.sub(r"أ(?!لا(?!\w))", "ا", norm)
    # Also recognize an overt adjectival constraint without إذا. Never borrow
    # the negation of an unrelated governing predicate.
    if not markers:
        marker = re.search(
            r"(?<!\w)(?:ان|التي|الذي|بشرط|حده|حدها|مدته|مدتها|وزنه|وزنها|طوله|طولها|ارتفاعها|ارتفاعه|ينص علي|يتطلب|تتطلب|بلوغ|شرطها)\s+(?=(?:لم|لا|لن|ليس|ليست|ألا)\s+)",
            scope[: first.start()],
        )
        if marker:
            markers = [marker]
            start = marker.end()
    if not markers or not _PRED.search(s, start, first.start()):
        # A single measurement outside a rule remains ordinary prose. When
        # two measurements include a negated comparison, do not silently
        # delegate it to a comparator that could drop the negation.
        possible_pair = len(nums) >= 2 and _PRED.search(s, 0, first.start())
        negated = _NEG.search(scope) or _BLOCK_NEG.search(scope)
        if (
            negated
            and (
                possible_pair or (markers and _NEG.search(scope, start, first.start()))
            )
            and amount(first)
        ):
            return finish("unsupported_negated_rule")
        return dict(_OTHER)
    if re.search(r"[+-]\s+[+-]?\d|[+-][+-]|\d\s*[-+]\s*\d|[.][.]", s):
        return finish("ambiguous_number")
    if len(markers) != 1:
        return finish("multiple_conditions")
    if (
        _EXCEPT.search(scope)
        or _BLOCK_NEG.search(scope)
        or re.search(r'[«»“”"؟?٬/–]', s)
    ):
        return finish("exception_or_uncertain_scope")
    if _NEG.search(scope, 0, markers[0].start()) or _UNKNOWN.search(s[: first.start()]):
        return finish("external_negation_or_unknown_rule")
    lhs = amount(first)
    if not lhs:
        return finish("unsupported_limit")
    x, end, result["limit"] = lhs
    condition = _predicate(scope, start, first.start(), True)
    if not condition:
        return finish("ambiguous_rule")
    log("rule", condition, end)
    result["op"] = condition[0]
    result["cue"] = span(condition[2], end)
    result["rule"] = record(0, end)
    tail = end + len(s[end:]) - len(s[end:].lstrip(_PUNCT))
    # A preposed qualifier may end with a time restriction. Preserve it in the rule.
    timed = re.match(r"\s+(?:خلال|اثناء|في)\s+ال\w+(?:\s+ال\w+)?[،,]\s*", s[end:])
    if timed:
        tail = end + timed.end()
        result["rule"] = record(0, tail)
    if condition[0] in ("EQ", "NE"):
        precision = re.match(r"\s+(?:بالضبط|تماما|تحديدا)\s*[،,]\s*", s[end:])
        if precision:
            tail = end + precision.end()
            result["rule"] = record(0, tail)
    last = len(s.rstrip(_PUNCT))
    result["evidence"] = record(tail, last)
    alts = list(_ALTERNATIVE.finditer(s, tail, last))
    if alts and not (len(nums) == 3 and len(alts) == 2):
        return finish("ambiguous_alternatives")
    if not alts and len(nums) > 2:
        return finish("multiple_observations")
    if tail >= last:
        return finish("missing_observation", "INCOMPLETE")
    rest = s[tail:last]
    unknown = list(_UNKNOWN.finditer(rest))
    if unknown:
        result["unknown"] = record(tail + unknown[0].start(), tail + unknown[0].end())
        if (
            alts
            or len(unknown) > 1
            or re.search(
                r"(?<!\w)[وف]?(?:ليس|ليست|غير)\s*$", rest[: unknown[0].start()]
            )
        ):
            return finish("ambiguous_knowledge")
        return finish("unknown_observation", "INCOMPLETE")
    if _RULE.search(s, first.end()):
        return finish("multiple_conditions")
    if len(nums) == 1:
        return finish("unresolved_observation")
    second = nums[1]
    rhs = amount(second)
    if not rhs:
        return finish("unsupported_observation")
    y, end2, measure = rhs
    if result["limit"]["unit"] != measure["unit"]:
        return finish("different_units")
    prefix_end = alts[0].start() if alts else second.start()
    fact = _predicate(scope, tail, prefix_end, False)
    if not fact:
        return finish("ambiguous_observation")
    left = {
        _attribute(m[1], measure["unit"])
        for m in _ATTR.finditer(s, start, first.start())
    }
    right = {
        _attribute(m[1], measure["unit"]) for m in _ATTR.finditer(s, tail, prefix_end)
    }
    if left and right and left != right:
        return finish("different_attributes")
    prefix = s[tail:prefix_end]
    # An explicit definite possessor of the measured attribute must be
    # mentioned in the rule when the latter already names its subject.
    topics = _owners(s[: first.start()])
    sensor = _METER.search(prefix)
    instrument = sensor[1] if sensor else None
    if instrument:
        result["instrument"] = record(tail + sensor.start(1), tail + sensor.end(1))
    # A single expressed indirect possessor may follow the number.
    ending = s[end2:].strip(_PUNCT)
    if not alts and ending and re.fullmatch(r"لل[ء-ي]+", ending):
        if not (_owners(ending) & topics):
            return finish("different_subject")
        end2 = last
    # The agent of a measured event may differ from its subject. Require explicit
    # subject agreement for attributes and retain unknown possessors as blockers.
    event_matched = bool(
        re.search(r"(?<!\w)(?:يستريح|ينتظر|يعمل|يستمر)(?!\w)", prefix)
        and set(prefix.split()) & set(s[start : first.start()].split()) & topics
    )
    if topics and not event_matched:
        for owner in _owners(prefix):
            if (
                owner not in topics
                and owner != instrument
                and owner not in _MODIFIERS
                and not _ATTR.fullmatch(owner)
            ):
                return finish("different_subject")
    if (
        not right
        and not instrument
        and not event_matched
        and not _PRED.search(prefix)
        and not re.search(
            r"(?<!\w)[وف]?(?:القياس|الفعلي|الواقع|القيمة|النتيجة|هو|هي|المقاس|المشاهد|انجز|سجل|استغرق|يستغرق|تستغرق|امتد|دام|دامت|تدوم|يدوم|جاء|ظهر|بلغت|وصل|استمر|لديه|لديها|قطع|قطعت|حصل|احرز|جمع|حملت|انقضي|مضي|القراءة|قراءة)(?!\w)",
            prefix,
        )
    ):
        return finish("unbound_observation")
    if alts:
        third = nums[2]
        other = amount(third)
        if not other:
            return finish("unsupported_alternative")
        z, end3, measure3 = other
        if measure3["unit"] != measure["unit"]:
            return finish("different_units")
        # Both arms must be bare measurements of the same explicit
        # attribute. A second subject, predicate, orphan marker or tail
        # qualification changes the structure and requires review.
        if (
            not right
            or fact[0] != "EQ"
            or fact[3] is not None
            or not (
                alts[0].end()
                <= second.start()
                < end2
                <= alts[1].start()
                < alts[1].end()
                <= third.start()
            )
            or s[alts[0].end() : second.start()].strip()
            or s[end2 : alts[1].start()].strip(" \t\r\n،,")
            or s[alts[1].end() : third.start()].strip()
            or s[end3:].strip(_PUNCT)
        ):
            return finish("ambiguous_alternatives")
        states = set()
        for marker, val, entry, stop in (
            (alts[0], y, measure, end2),
            (alts[1], z, measure3, end3),
        ):
            state = _compare(condition[0], x, "EQ", val)
            states.add(state)
            result["alternatives"].append(
                dict(entry, state=state, marker=record(*marker.span()))
            )
            log("alternative", ("EQ", "EQ", marker.start(), None), stop)
        result["observation_op"] = "EQ"
        return finish(
            "alternatives", states.pop() if len(states) == 1 else "INCOMPLETE"
        )
    if s[end2:].strip(_PUNCT):
        return finish("trailing_qualification")
    result["observed"] = measure
    log("observation", fact, end2)
    result["observation_op"] = fact[0]
    return finish("comparison", _compare(condition[0], x, fact[0], y))
