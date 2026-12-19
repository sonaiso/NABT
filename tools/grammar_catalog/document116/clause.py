"""Source-local, bounded clause hypotheses for the document owner.

The existing valency reader recognizes one ordered set of non-repeated
modifiers. This adapter retains its lexical arities where they overlap and
aligns additional, potentially repeated complements with their original spans.
An OK row is conditional on the enumerated readings. No discourse reference,
attachment exemption or assertion about the world is assigned here.
"""

from dataclasses import dataclass
from functools import cache

from nabt.corpus_evidence import VOWELS, lookup_clusters, lookup_key
from tools.evidence_lifecycle_v1 import ResourceLimit

from ..classical_roles import compatible
from ..operations import exact_terms
from ..valency import FRAMES
from .lexicon import PROFILES, cells, lookup

LAW = "nabt.document116.clause.v1"
_SIGNS = {"رفع": "ٌُ", "نصب": "ًَ", "جر": "ٍِ", "جزم": "ْ"}
_GRADE = {"OK": 0, "DEFER": 1, "CONFLICT": 2, "REJECT": 3}


def _flag(owner, state, issue):
    if _GRADE[state] > _GRADE[owner["status"]]:
        owner["status"] = state
    owner["issues"].append(issue)


def _assume(owner, note):
    if note not in owner["assumptions"]:
        owner["assumptions"].append(note)


@dataclass(frozen=True)
class _Token:
    raw: str
    start: int
    references: bool = False

    @property
    def key(self):
        return lookup_key(self.raw) or ""

    @property
    def span(self):
        return [self.start, self.start + len(self.raw)]

    def part(self, a, b=None):
        rows = lookup_clusters(self.raw)
        i = rows[a][2]
        j = rows[b][2] if b is not None and b < len(rows) else len(self.raw)
        return _Token(self.raw[i:j], self.start + i, self.references)

    def mark(self, n=-1):
        return next(iter(lookup_clusters(self.raw)[n][1] & VOWELS), "")


def _mention(w, role, grammar, kinds=(), pronoun=False, **extra):
    return dict(
        surface=w.raw, span=w.span, role=role, grammar=grammar, kinds=list(kinds), pronoun=pronoun, **extra
    )


def _match(raw, exemplar):
    return compatible(raw.replace("ٱ", "ا"), exemplar)


def _putative(owner, w, expected):
    if not _match(w.raw, expected):
        _flag(owner, "REJECT", "ضبط «" + w.raw + "» يخالف «" + expected + "» في هذا الوجه")
    elif not _match(expected, w.raw.replace("ٱ", "ا")):
        _assume(owner, "قراءة «" + w.raw + "» على «" + expected + "»")


# Lexical readings in this finite extension: past, indicative stem, imperative,
# masdar, minimum and maximum explicit direct objects for the active template.
_PREDICATES = (
    ("كَتَبَ", "يَكْتُب", "اُكْتُبْ", "كتابة", 0, 1),
    ("فَتَحَ", "يَفْتَح", "اِفْتَحْ", "فتح", 1, 1),
    ("قَطَعَ", "يَقْطَع", "اِقْطَعْ", "قطع", 1, 1),
    ("ضَرَبَ", "يَضْرِب", "اِضْرِبْ", "ضرب", 1, 1),
    ("جَلَسَ", "يَجْلِس", "اِجْلِسْ", "جلوس", 0, 0),
    ("ذَهَبَ", "يَذْهَب", "اِذْهَبْ", "ذهاب", 0, 0),
    ("خَرَجَ", "يَخْرُج", "اُخْرُجْ", "خروج", 0, 0),
    ("دَخَلَ", "يَدْخُل", "اُدْخُلْ", "دخول", 0, 1),
    ("قَرَأَ", "يَقْرَأ", "اِقْرَأْ", "قراءة", 0, 1),
    ("وَصَلَ", "يَصِل", "صِلْ", "وصول", 0, 0),
    ("جَاءَ", "يَجِيء", "جِئْ", "وصول", 0, 0),
    ("رَأَى", "", "", "رؤية", 1, 1),
    ("نَامَ", "يَنَام", "نَمْ", "نوم", 0, 0),
    ("سَارَ", "يَسِير", "سِرْ", "سير", 0, 0),
    ("حَمَلَ", "يَحْمِل", "اِحْمِلْ", "حمل", 0, 1),
    ("وَضَعَ", "يَضَع", "ضَعْ", "وضع", 1, 1),
    ("شَرِبَ", "يَشْرَب", "اِشْرَبْ", "شرب", 0, 1),
    ("لَعِبَ", "يَلْعَب", "اِلْعَبْ", "لعب", 0, 1),
    ("رَسَمَ", "يَرْسُم", "اُرْسُمْ", "رسم", 0, 1),
    ("دَرَسَ", "يَدْرُس", "اُدْرُسْ", "دراسة", 0, 1),
    ("عَادَ", "يَعُود", "عُدْ", "عودة", 0, 0),
    ("سَافَرَ", "يُسَافِر", "سَافِرْ", "سفر", 0, 0),
    ("عَمِلَ", "يَعْمَل", "اِعْمَلْ", "عمل", 0, 1),
    ("اِنْتَقَلَ", "يَنْتَقِل", "اِنْتَقِلْ", "انتقال", 0, 0),
    ("كَبِرَ", "يَكْبَر", "", "كبر السن", 0, 0),
    ("كَبُرَ", "يَكْبُر", "", "عظم الحجم", 0, 0),
    ("شَرَحَ", "يَشْرَح", "اِشْرَحْ", "شرح", 0, 1),
    ("فَهِمَ", "يَفْهَم", "اِفْهَمْ", "فهم", 0, 1),
    ("حَسَبَ", "يَحْسُب", "اُحْسُبْ", "حساب", 0, 1),
    ("قَاسَ", "يَقِيس", "قِسْ", "قياس", 1, 1),
    ("تَعَلَّمَ", "يَتَعَلَّم", "تَعَلَّمْ", "تعلّم", 0, 1),
    ("حَفِظَ", "يَحْفَظ", "اِحْفَظْ", "حفظ", 0, 1),
    ("قَارَنَ", "يُقَارِن", "قَارِنْ", "مقارنة", 0, 1),
    ("اِسْتَخْدَمَ", "يَسْتَخْدِم", "اِسْتَخْدِمْ", "استخدام", 1, 1),
    ("أَخَذَ", "يَأْخُذ", "خُذْ", "أخذ", 1, 1),
    ("حَضَرَ", "يَحْضُر", "اُحْضُرْ", "حضور", 0, 1),
    ("بَحَثَ", "يَبْحَث", "اِبْحَثْ", "بحث", 0, 1),
    ("بَقِيَ", "", "اِبْقَ", "بقاء", 0, 0),
    ("بَلَغَ", "يَبْلُغ", "اُبْلُغْ", "بلوغ", 0, 1),
    ("وَقَفَ", "يَقِف", "قِفْ", "وقوف", 0, 0),
    ("رَجَعَ", "يَرْجِع", "اِرْجِعْ", "عودة", 0, 0),
    ("نَجَحَ", "يَنْجَح", "اِنْجَحْ", "نجاح", 0, 0),
)
_PASSIVE = {
    "كتابة": ("كُتِبَ", "يُكْتَب"),
    "فتح": ("فُتِحَ", "يُفْتَح"),
    "قطع": ("قُطِعَ", "يُقْطَع"),
    "رسم": ("رُسِمَ", "يُرْسَم"),
    "قراءة": ("قُرِئَ", "يُقْرَأ"),
    "شرح": ("شُرِحَ", "يُشْرَح"),
}
_SHORT = {"يَجِيء": "يَجِئ", "يَنَام": "يَنَم", "يَسِير": "يَسِر", "يَعُود": "يَعُد", "يَقِيس": "يَقِس"}


@dataclass(frozen=True)
class _Read:
    form: str
    action: str
    tense: str
    minimum: int
    maximum: int
    voice: str = "active"
    slot: str = ""
    subject: str = ""


def _paradigms():
    table = {}

    def add(row):
        table.setdefault(lookup_key(row.form), []).append(row)

    for past, present, imperative, action, low, high in _PREDICATES:
        for source, name, _, slots, _ in FRAMES:
            if source == past and name == action:
                low = high = len(slots)
        add(_Read(past, action, "past", low, high))
        if past.endswith("َ"):
            add(_Read(past + "تْ", action, "past", low, high))
        if imperative:
            add(_Read(imperative, action, "imperative", low, high, subject="أنت"))
        variants = [(present, "active", low, high)]
        if action in _PASSIVE:
            passive, current = _PASSIVE[action]
            add(_Read(passive, action, "past", 0, 0, "passive"))
            variants.append((current, "passive", 0, 0))
        for stem, voice, minimum, maximum in variants:
            if not stem:
                continue
            for slot, mark in (("رفع", "ُ"), ("نصب", "َ"), ("جزم", "ْ")):
                form = (_SHORT.get(stem, stem) if slot == "جزم" else stem) + mark
                add(_Read(form, action, "present", minimum, maximum, voice, slot))
                add(_Read("ت" + form[1:], action, "present", minimum, maximum, voice, slot))
                if voice == "active":
                    add(_Read("أ" + form[1:], action, "present", minimum, maximum, voice, slot, "أنا"))
                    add(_Read("ن" + form[1:], action, "present", minimum, maximum, voice, slot, "نحن"))
    for form, tense, subject in (
        ("كَتَبْتُ", "past", "أنا"),
        ("كَتَبْتَ", "past", "أنت"),
        ("كَتَبْتِ", "past", "أنتِ"),
        ("كَتَبْنَ", "past", "هن"),
        ("يَكْتُبْنَ", "present", "هن"),
    ):
        add(_Read(form, "كتابة", tense, 0, 1, subject=subject))
    return table


_VERBS = _paradigms()
_PRON = {lookup_key(f): f for f in "هُوَ هِيَ هُمَا هُمْ هُنَّ أَنَا نَحْنُ أَنْتُمْ هَذَا هَذِهِ ذَلِكَ تِلْكَ".split()}
_SUFFIX = ("هُ", "هَا", "هُمْ", "هُمَا", "هُنَّ", "كَ", "كِ", "كُمْ", "كُمَا", "كُنَّ", "نَا")
_PREP = {
    lookup_key(f): (f, relation)
    for f, relation in (
        ("بِ", "استعانة"),
        ("كَ", "تشبيه"),
        ("لِ", "اختصاص"),
        ("فِي", "ظرفية"),
        ("مِنْ", "ابتداء الغاية"),
        ("عَنْ", "مجاوزة"),
        ("إِلَى", "انتهاء الغاية"),
        ("عَلَى", "استعلاء"),
        ("مُذْ", "ابتداء زمان"),
        ("مُنْذُ", "ابتداء زمان"),
    )
}
_ADVERB = {lookup_key(f): f for f in "أَمَامَ خَلْفَ فَوْقَ تَحْتَ عِنْدَ قَبْلَ بَعْدَ قُرْبَ بَيْنَ عَبْرَ خِلَالَ مَعَ صَبَاحَ مَسَاءَ".split()}
_FIXED = {lookup_key(f): f for f in "هُنَا هُنَاكَ الْآنَ صَبَاحًا مَسَاءً لَيْلًا الْيَوْمَ أَمْسِ غَدًا".split()}
_TIME = set("قبل بعد صباح مساء الآن صباحا ليلا اليوم أمس غدا خلال".split())
_MODES = {
    "هل": ("هَلْ", "question"),
    "لم": ("لَمْ", "negation"),
    "لن": ("لَنْ", "negation"),
    "لا": ("لَا", "negation"),
    "ما": ("مَا", "negation"),
    "سوف": ("سَوْفَ", "future"),
    "إن": ("إِنْ", "conditional"),
    "إذا": ("إِذَا", "conditional"),
}


@cache
def _extended_verbs():
    from .reference_syntax import verb_paradigms

    return verb_paradigms(_VERBS)


def _split_verb(w):
    verbs = _extended_verbs() if w.references else _VERBS
    if w.key in verbs and not (
        w.references
        and w.key.endswith("نا")
        and w.key[:-2] in verbs
        and not any(_match(w.raw, row.form) for row in verbs[w.key])
    ):
        return w, None
    for form in (_SUFFIX + ("نِي",) if w.references else _SUFFIX):
        tail = lookup_key(form)
        if w.key.endswith(tail) and w.key[: -len(tail)] in verbs:
            j = len(w.key) - len(tail)
            return w.part(0, j), w.part(j)
    return None, None


def is_verb(word: str, *, references=False) -> bool:
    """A candidate boundary only. Eligibility is rechecked within its frame."""
    if not lookup_key(word):
        return False
    w = _Token(word, 0, references)
    root, _ = _split_verb(w)
    if root is not None:
        verbs = _extended_verbs() if references else _VERBS
        return any(_match(root.raw, e.form) for e in verbs[root.key])
    return w.key[0] in "سأ" and len(w.key) > 1 and _split_verb(w.part(1))[0] is not None


def _referential_noun(owner, w, role, slot):
    from .reference_forms import readings
    from .reference_syntax import free_family, possessive

    family = free_family(w)
    if family:
        forms = [r for r in readings(w.raw, family) if r["slot"] in (None, slot)]
        grammar = readings(w.key, family)[0]["grammar"]
        if not forms:
            _flag(owner, "REJECT", "ضبط الاسم الإحالي أو محلّه غير موافق")
        elif len(forms) > 1:
            _flag(owner, "DEFER", "تعدّد قراءة الضمير المنفصل")
        else:
            _putative(owner, w, forms[0]["form"])
        sign = "في محل " + slot if grammar == "مبني" else "الألف" if slot == "رفع" else "الياء"
        return _mention(
            w, role, grammar, pronoun=True, slot=slot, sign=sign, pronoun_form=w.key,
            reference_family=family, alternatives=[r["form"] for r in forms],
        )
    parts = possessive(w)
    if parts is None:
        return None
    host, tail, restored, kinds = parts
    if host.key.startswith("ال") or host.key.endswith("ة") or host.mark() in {"ً", "ٌ", "ٍ"}:
        _flag(owner, "REJECT", "لا يجتمع ضمير الإضافة مع أل أو التنوين وتفتح تاء التأنيث")
    if len(kinds) > 1:
        _flag(owner, "DEFER", "تعدد قراءات المضاف")
    ya = tail.key == "ي"
    mark = "ِ" if ya else _SIGNS[slot][0]
    if host.mark() and host.mark() != mark:
        _flag(owner, "REJECT", "علامة المضاف لا توافق الموضع")
    elif not host.mark():
        _assume(owner, "تقدير حركة المضاف في «" + host.raw + "»")
    sign = "مقدّرة قبل ياء المتكلم" if ya else host.mark() or "غير مكتوبة"
    pronoun = _pronoun(owner, tail, "مضاف إليه", "جر", slot == "جر")
    return _mention(
        host, role, "معرب", kinds, slot=slot, sign=sign, restored=restored, possessor=pronoun,
    )


def _noun(owner, w, role, slot, contract=False):
    key = w.key
    if w.references and not contract:
        term = _referential_noun(owner, w, role, slot)
        if term:
            return term
    if key in _PRON or key == "أنت":
        form = _PRON.get(key, "أَنْتِ" if w.mark() == "ِ" else "أَنْتَ")
        _putative(owner, w, form)
        if slot != "رفع" and key not in {"هذا", "هذه", "ذلك", "تلك"}:
            _flag(owner, "REJECT", "الضمير المنفصل لا يشغل هذا المحل")
        return _mention(w, role, "مبني", pronoun=True, slot=slot, pronoun_form=key, sign="في محل " + slot)
    raw = ("ا" if contract else "") + w.raw
    kinds = lookup(raw)
    # In this profile, explicit -āni/-ayni disambiguates a bounded dual.
    if not kinds and len(key) > 3 and key.endswith(("ان", "ين")):
        tail = w.part(len(key) - 2)
        stem = w.part(0, len(key) - 2)
        stem_form = ("ا" if contract else "") + stem.raw
        forms = lookup(stem_form)
        if w.references and not forms and stem.key.endswith("ت"):
            from .reference_syntax import restore_ta

            forms = lookup(restore_ta(stem_form))
        if len(forms) == 1 and PROFILES[forms[0]]["group"] != "name":
            asc = key.endswith("ان")
            _putative(owner, tail, "انِ" if asc else "يْنِ")
            if stem.mark() not in {"", "َ"} or asc != (slot == "رفع"):
                _flag(owner, "REJECT", "علامة المثنى لا توافق الموضع")
            if not asc and not stem.mark() and not tail.mark(0):
                _flag(owner, "DEFER", "يلزم تمييز المثنى من الجمع")
            return _mention(
                w,
                role,
                "معرب",
                forms,
                slot=slot,
                number="dual",
                sign="الألف" if asc else "الياء",
                restored=raw,
            )
    if (
        not kinds
        and key.endswith("ا")
        and len(key) > 1
        and slot == "نصب"
        and not w.mark()
        and not w.mark(-2)
        and not key.startswith("ال")
    ):
        kinds = lookup(w.part(0, len(key) - 1).raw)
        if kinds:
            _assume(owner, "تقدير تنوين النصب قبل الألف في «" + w.raw + "»")
    mark = w.mark()
    if key.endswith("ا") and len(key) > 1 and w.mark(-2) == "ً":
        mark = "ً"
    if not kinds:
        if lookup(lookup_key(raw)):
            _flag(owner, "REJECT", "ضبط الاسم يخالف القراءة المعجمية في «" + w.raw + "»")
        else:
            _flag(owner, "DEFER", "يحتاج «" + w.raw + "» إلى مدخل اسمي")
    elif len(kinds) > 1:
        _flag(owner, "DEFER", "تعدد قراءات «" + w.raw + "»")
    endings = _SIGNS[slot]
    if len(kinds) == 1 and kinds[0] in {"أحمد", "يوسف", "مريم", "فاطمة", "عمر", "سارة", "نورة"}:
        endings = "ُ" if slot == "رفع" else "َ"
    if mark and mark not in endings:
        _flag(owner, "REJECT", "علامة «" + w.raw + "» لا توافق " + slot)
    if mark and mark in "ًٌٍ" and (contract or key.startswith("ال")):
        _flag(owner, "REJECT", "لا يجتمع تنوين الاسم مع أل")
    if mark == "ً" and not key.endswith(("ا", "ة", "اء", "ى")):
        _flag(owner, "REJECT", "تحتاج صيغة تنوين النصب إلى الألف")
    if not mark:
        _assume(owner, "تقدير " + slot + " «" + w.raw + "» في موضع " + role)
    return _mention(w, role, "معرب", kinds, slot=slot, sign=mark or "غير مكتوبة", restored=raw)


def _pronoun(owner, w, role, slot, kasra=False):
    extra = {}
    if w.references:
        from .reference_syntax import suffix_forms

        family, possible = suffix_forms(w, slot, kasra)
        extra["reference_family"] = family
    else:
        forms = [f.replace("هُ", "هِ", 1) if kasra and f.startswith("هُ") else f for f in _SUFFIX]
        possible = [s for s in forms if _match(w.raw, s)]
    if not possible:
        _flag(owner, "REJECT", "ضبط الضمير غير موافق")
    elif len(possible) > 1:
        _flag(owner, "DEFER", "تحتمل الكاف أكثر من قراءة")
    else:
        _putative(owner, w, possible[0])
    return _mention(
        w,
        role,
        "مبني",
        pronoun=True,
        slot=slot,
        sign="في محل " + slot,
        pronoun_form=w.key,
        alternatives=possible,
        **extra,
    )


def _pp_start(words, i):
    """Identify a whole lexical word before considering any proclitic."""
    w = words[i]
    key = w.key
    if key in {"ليس", "ليست", "ألم", "ألن", "ألا", "بل", "لكن", "لأن", "بينما"}:
        return None
    if w.references:
        from .reference_forms import readings
        from .reference_syntax import free_family, possessive

        if key in {"هنالك", "ثمة"} or (key == "ثم" and w.mark(0) == "َ"):
            return "fixed", readings(key, "place")[0]["form"], None
        if key in {"قبل", "بعد"} and w.mark() == "ُ":
            return "fixed", readings(key, "time")[0]["form"], None
        if free_family(w):
            return None
        if not lookup(w.raw) and not _split_verb(w)[0]:
            for name, form in _ADVERB.items():
                if key.startswith(name) and readings(key[len(name):], "genitive_suffix"):
                    return "adverb_suffix", form, w.part(len(name))
            if possessive(w):
                return None
    if key in _FIXED and (key not in _ADVERB or w.mark() == "ً" or i + 1 == len(words)):
        return "fixed", _FIXED[key], None
    if key in _ADVERB:
        return "adverb", _ADVERB[key], None
    if key in _PREP and len(key) > 1:
        return "free", key, None
    if _split_verb(w)[0] or lookup(w.raw) or key in _PRON:
        return None
    if key in {"لي", "بي"}:
        return "suffix", key[0], w.part(1)
    if lookup(key) and not key.startswith(("بال", "كال", "لل")):
        return None
    for stem in ("إلي", "علي", "من", "عن", "في", "ب", "ل"):
        if not key.startswith(stem) or len(key) <= len(stem):
            continue
        part = w.part(len(stem))
        if any(lookup_key(f) == part.key for f in _SUFFIX):
            return "suffix", {"إلي": "إلى", "علي": "على"}.get(stem, stem), part
    if len(key) >= 3 and key[0] in "بكل":
        tail = w.part(1)
        if (
            lookup(tail.raw)
            or lookup(tail.key)
            or w.references and (free_family(tail) or possessive(tail))
            or tail.key.startswith("ال")
            or tail.key in _PRON
            or key.startswith("لل")
            or w.mark(0) == "ِ"
            and key[0] in "بل"
        ):
            return "bound", key[0], tail
    return None


def _phrase(text, offset, words, i, candidate):
    typ, key, tail = candidate
    w = words[i]
    adverb = typ in {"adverb", "fixed", "adverb_suffix"}
    consumes_next = typ in {"free", "adverb"}
    nxt = words[i + 1] if i + 1 < len(words) else None
    if nxt and not nxt.key:
        nxt = None
    if (
        consumes_next
        and nxt
        and (
            is_verb(nxt.raw, references=w.references) and not lookup(nxt.raw)
            or nxt.key in _PREP or nxt.key in _MODES
        )
    ):
        nxt = None
    end = i + 1 + int(bool(consumes_next and nxt))
    a, b = w.start, words[end - 1].span[1]
    operator = key if adverb else _PREP[key][0]
    cat = ("ظرف زمان" if lookup_key(key) in _TIME else "ظرف مكان") if adverb else "جار ومجرور"
    if operator == "مَعَ":
        cat = "مصاحبة"
    pp = dict(
        surface=text[a - offset : b - offset],
        span=[a, b],
        operator=operator,
        cells=cells(operator),
        status="OK",
        ambiguous=False,
        issues=[],
        assumptions=[],
        relation=cat if adverb else _PREP[key][1],
        category=cat,
        target=None,
    )
    opword = w.part(0, len(w.key) - len(tail.key)) if tail else w
    if typ in {"adverb", "adverb_suffix"}:
        pp["head"] = _mention(opword, "ظرف منصوب وهو مضاف", "معرب", slot="نصب", sign="الفتحة")
    expected = operator
    if typ == "adverb_suffix" and tail.key == "ي":
        expected = operator[:-1] + "ِ"
        pp["head"]["sign"] = "فتحة مقدرة قبل ياء المتكلم"
    if typ == "free" and nxt and nxt.key.startswith("ال") and opword.mark() not in ("", "ْ"):
        expected = {"من": "مِنَ", "عن": "عَنِ"}.get(key, operator)
    if typ == "suffix" and tail.key != "ي":
        expected = {"إلى": "إِلَيْ", "على": "عَلَيْ", "ل": "لَ"}.get(key, operator)
    pp.update(operator_span=opword.span, matched=expected)
    _putative(pp, opword, expected)
    if typ == "fixed":
        kind = lookup(w.raw) or lookup(operator)
        if not kind:
            kind = ["مكان" if cat == "ظرف مكان" else "وقت"]
        fixed = {"الآن", "أمس", "هنا", "هناك", "هنالك", "ثمة", "ثم", "قبل", "بعد"}
        grammar = "مبني" if w.key in fixed else "معرب"
        pp["target"] = _mention(
            w, cat, grammar, kind, slot="نصب", sign="في محل نصب" if grammar == "مبني" else "الفتحة"
        )
    elif typ == "adverb_suffix":
        pp["target"] = _pronoun(pp, tail, "مضاف إليه", "جر")
    elif typ == "suffix":
        if key in {"من", "عن"} and tail.key == "نا":
            _flag(pp, "REJECT", "تحتاج النونان هنا إلى إدغام")
        if tail.key == "ي" and not w.references:
            _putative(pp, tail, "يْ")
            pp["target"] = _mention(
                tail, "ياء المتكلم", "مبني", pronoun=True, pronoun_form="ي", slot="جر", sign="في محل جر"
            )
        else:
            pp["target"] = _pronoun(pp, tail, "ضمير في محل جر", "جر", key in {"ب", "في", "إلى", "على"})
    elif consumes_next and nxt is None:
        _flag(pp, "DEFER", "لم يتعيّن اسم بعد «" + w.raw + "»")
    else:
        target = nxt if consumes_next else tail
        contract = (
            typ == "bound" and key == "ل" and target.key.startswith("ل") and bool(lookup("ا" + target.key))
        )
        if typ == "bound" and key == "ل" and target.key.startswith("ال"):
            _flag(pp, "REJECT", "تحذف ألف التعريف بعد لام الجر")
        if contract:
            pp["rewrite"] = "حذف ألف التعريف بعد لام الجر"
        pp["target"] = _noun(pp, target, "مضاف إليه" if adverb else "اسم مجرور", "جر", contract)
    if w.references and pp["target"] and end < len(words):
        _specifier(pp, pp["target"], words[end:end+1])
        if pp["target"].get("specifier"):
            pp["span"][1] = words[end].span[1]
            pp["surface"] = text[a - offset : pp["span"][1] - offset]
            end += 1
    if adverb and pp["target"] and key in {"عِنْدَ", "بَيْنَ", "عَبْرَ", "مَعَ"}:
        kinds = pp["target"]["kinds"]
        if kinds and all(PROFILES[k]["group"] == "time" for k in kinds):
            pp["category"] = pp["relation"] = "ظرف زمان"
    if key == "بَيْنَ" and pp["target"] and pp["target"].get("number") != "dual":
        if end < len(words) and words[end].key.startswith("و") and len(words[end].key) > 1:
            partner = words[end]
            _putative(pp, partner.part(0, 1), "وَ")
            pp["co_targets"] = [_noun(pp, partner.part(1), "معطوف على المضاف إليه", "جر")]
            end += 1
            pp["span"][1] = partner.span[1]
            pp["surface"] = text[a - offset : partner.span[1] - offset]
        else:
            _flag(pp, "DEFER", "يحتاج ظرف بين إلى طرفين")
    return pp, end


def _collect_phrases(out, text, offset, words):
    kept = []
    i = 0
    previous = -1
    while i < len(words):
        w = words[i]
        if not w.key:
            i += 1
            continue
        candidate = _pp_start(words, i)
        joining = None
        active = words
        if (
            not candidate
            and previous == i
            and len(w.key) > 1
            and w.key.startswith("و")
            and not is_verb(w.raw, references=w.references)
            and not lookup(w.raw)
        ):
            # Keep the complete surface with the conjunction, but the connector's
            # and the nominal's own coordinates start after it.
            active = words[:i] + [w.part(1)] + words[i + 1 :]
            candidate = _pp_start(active, i)
            joining = w.part(0, 1)
        if candidate:
            pp, i = _phrase(text, offset, active, i, candidate)
            if joining:
                _putative(pp, joining, "وَ")
                pp["conjunction"] = dict(
                    surface=joining.raw, span=joining.span, operator="وَ", cells=cells("وَ")
                )
                pp["span"][0] = joining.start
                pp["surface"] = text[joining.start - offset : pp["span"][1] - offset]
            previous = i
            out["phrases"].append(pp)
        else:
            kept.append(w)
            i += 1
    return kept


def _mode(out, words):
    mode = None
    if not words:
        return mode
    w = words[0]
    verbs = _extended_verbs() if w.references else _VERBS
    if w.key in {"ألم", "ألن", "ألا"}:
        q = w.part(0, 1)
        _putative(out, q, "أَ")
        out["markers"].append(dict(surface=q.raw, span=q.span, operator="أَ", cells=cells("أَ")))
        out["question"] = True
        w = words[0] = w.part(1)
    if w.key in _MODES:
        words.pop(0)
        form, mode = _MODES[w.key]
    elif (
        len(w.key) > 1
        and w.key[0] in "سأ"
        and (
            _split_verb(w)[0] is None
            or (w.key[0] == "أ" and not any(_match(w.raw, e.form) for e in verbs.get(w.key, ())))
        )
        and _split_verb(w.part(1))[0] is not None
    ):
        words[0] = w.part(1)
        w = w.part(0, 1)
        form, mode = ("سَ", "future") if w.key == "س" else ("أَ", "question")
    else:
        return mode
    _putative(out, w, form)
    out["markers"].append(dict(surface=w.raw, span=w.span, operator=form, cells=cells(form)))
    if mode == "conditional":
        _flag(out, "DEFER", "يلزم التحقق من اقتران الشرط بجوابه")
    if mode == "negation":
        out["polarity"] = "negative"
    if mode == "question":
        out["question"] = True
    out["mode"] = mode
    return w.key


def _choose(out, w, mode, residual, patient, front, *, relative_object=False):
    """Use case and valency to exclude inconsistent routes, preserving ties."""
    pool = (_extended_verbs() if w.references else _VERBS)[w.key]
    req = {"لم": "جزم", "لن": "نصب", "إن": "جزم"}.get(mode, "رفع")
    if mode == "لا" and w.mark() == "ْ":
        out["mode"] = "prohibition"
        req = "جزم"
    if mode == "لا" and not w.mark():
        _flag(out, "DEFER", "لم يتعيّن النفي أو النهي مع غياب الحركة")
    if mode == "إن" and any(r.tense == "past" for r in pool):
        req = "رفع"
    rows = []
    for e in pool:
        if (
            w.references and e.subject in {"هم", "أنتم"}
            and w.key.endswith(("و", "وا")) and bool(patient) == w.key.endswith("وا")
        ):
            # The separating alif drops before a pronominal suffix.
            continue
        if mode in {"لم", "لن", "لا", "س", "سوف"} and e.tense != "present":
            continue
        if (mode or out["question"]) and e.tense == "imperative":
            continue
        if e.slot and e.slot != req:
            continue
        connected = (
            (req == "جزم" or (w.references and e.tense == "past" and e.form.endswith("تْ")))
            and w.mark() == "ِ"
            and e.form.endswith("ْ")
            and residual
            and not patient
            and residual[0].key.startswith("ال")
            and not any(w.span[1] <= p["span"][0] < residual[0].start for p in out["phrases"])
        )
        if not _match(w.raw, e.form[:-1] + "ِ" if connected else e.form):
            continue
        if e.voice == "passive" and (patient or len(residual) > 1 or front and residual):
            continue
        rows.append(e)
    if not rows:
        _flag(out, "REJECT", "لا توافق صيغة الفعل «" + w.raw + "» علامات هذا الإطار")
        return None, req
    # A marked accusative object excludes the passive single-place analysis.
    if len(rows) > 1 and any(r.voice == "passive" for r in rows) and len(residual) == 1:
        noun = residual[0]
        people = any(PROFILES[k]["group"] in {"person", "name"} for k in lookup(noun.raw))
        if (people or noun.mark() in {"َ", "ً"} or relative_object) and any(r.voice == "active" for r in rows):
            rows = [r for r in rows if r.voice == "active"]
            _assume(out, "اختيار المعلوم في قالب الفاعل البشري أو المفعول المنصوب")
    if residual and not front and any(r.tense == "imperative" for r in rows):
        person = any(PROFILES[k]["group"] in {"person", "name"} for k in lookup(residual[0].raw))
        if residual[0].mark() in {"ُ", "ٌ"} or (person and not residual[0].mark()):
            filtered = [
                r
                for r in rows
                if r.tense != "imperative" or (r.maximum and not residual[0].mark() and len(residual) == 1)
            ]
            if filtered and len(filtered) < len(rows):
                rows = filtered
                _assume(out, "تعيين الفاعل الظاهر في قراءة الخبر")
    if relative_object and len(rows) > 1 and not patient:
        # This particular template has an overt patient. Its subject must
        # return to the relative head or open variable, not to the speaker.
        possible = [r for r in rows if not r.subject and r.voice == "active"]
        if len(possible) == 1 and possible[0].form.endswith("تْ"):
            out["alternatives"].extend(
                dict(form=r.form, subject=r.subject, requires="قراءة أخرى للعائد")
                for r in rows if r.subject
            )
            rows = possible
            _assume(out, "تاء التأنيث مع عائد مرفوع مستتر")
    if len(rows) > 1 and residual and any(
        r.form.endswith("تْ") if w.references else r.form == "كَتَبَتْ" for r in rows
    ):
        if residual[0].key in {
            "سلمى",
            "مريم",
            "هند",
            "فاطمة",
            "سارة",
            "ليلى",
            "نورة",
            "الطالبة",
            "المعلمة",
        }:
            if not w.references or residual[0].mark() in {"ُ", "ٌ"} or patient or not rows[0].maximum:
                rows = [r for r in rows if r.form.endswith("تْ")]
                _assume(out, "تاء التأنيث مع فاعل مؤنث ظاهر")
    if w.references and len(rows) == 1 and rows[0].subject == "نحن" and w.key.endswith("نا"):
        host = w.part(0, len(w.key) - 2)
        if not patient and any(e.maximum and _match(host.raw, e.form) for e in _VERBS.get(host.key, ())):
            out["alternatives"] = [
                dict(form=rows[0].form, role="فاعل"), dict(form=host.raw + "نَا", role="مفعول به")
            ]
            _flag(out, "DEFER", "لم يتعيّن محل «نا» بين الرفع والنصب")
            return None, req
    if len(rows) != 1:
        out["alternatives"] = [
            dict(form=r.form, voice=r.voice, action=r.action, tense=r.tense,
                 **({"subject": r.subject} if w.references else {})) for r in rows
        ]
        _flag(out, "DEFER", "تتعدد قراءة الفعل «" + w.raw + "»")
        return None, req
    return rows[0], req


def _invisible(verb, form, role):
    return _mention(
        _Token("", verb.span[1]),
        role,
        "مبني",
        pronoun=True,
        implicit=True,
        pronoun_form=form,
        slot="رفع",
        sign="ضمير مستتر في محل رفع",
    )


def _take_object(words):
    return bool(
        words
        and (
            words[0].mark() in {"َ", "ً"}
            or words[0].key.endswith("ا")
            and len(words[0].key) > 1
            and words[0].mark(-2) == "ً"
        )
    )


def _negative_locative(out, tokens, mode):
    if len(tokens) != 2 or not out["phrases"] or mode not in {None, "هل"}:
        _flag(out, "DEFER", "يلزم اسم وخبر شبه جملة في قالب ليس")
        return
    preposed = tokens[0].key not in {"ليس", "ليست"}
    verb = tokens.pop(int(preposed))
    _putative(out, verb, "لَيْسَ" if verb.key == "ليس" else "لَيْسَتْ")
    subject = _noun(out, tokens.pop(0), "مبتدأ" if preposed else "اسم ليس", "رفع")
    if preposed:
        subject["predicate_role"] = "مرجع اسم ليس المستتر"
    out.update(
        mode="negation",
        polarity="negative",
        action="استقرار",
        voice="nominal",
        subject=subject,
        verb=_mention(verb, "فعل ماض ناقص", "مبني", sign="الفتح"),
    )


def _specifier(out, term, tokens):
    """The explanatory noun after a demonstrative is not a second object."""
    if (
        term.get("reference_family") == "demonstrative" and tokens
        and tokens[0].key.startswith("ال") and lookup(tokens[0].raw)
    ):
        from .agreement import agreement, features
        from .reference_forms import readings

        spec = term["specifier"] = _noun(out, tokens.pop(0), "عطف بيان", term["slot"])
        if len(spec["kinds"]) == 1:
            traits = features(spec["kinds"][0], spec)
            if any(agreement(r, traits) == "conflict" for r in readings(term["surface"], "demonstrative")):
                _flag(out, "REJECT", "اسم الإشارة لا يطابق الاسم المبيّن")


def _frame(out, tokens, mode, *, relative_object=False):
    if not tokens:
        _flag(out, "DEFER", "لا إسناد مستقل")
        return
    if any(w.key in {"ليس", "ليست"} for w in tokens):
        _negative_locative(out, tokens, mode)
        return
    enhanced = tokens[0].references
    if enhanced:
        from .reference_syntax import actor_part, free_family, possessive

        if (
            len(tokens) == 2 and mode in {None, "هل"}
            and free_family(tokens[0]) and lookup(tokens[1].raw)
        ):
            out["subject"] = _noun(out, tokens.pop(0), "مبتدأ", "رفع")
            if tokens[0].key.startswith("ال") and out["subject"]["reference_family"] == "demonstrative":
                _specifier(out, out["subject"], tokens)
                out.update(action="استقرار", voice="nominal")
                if not out["phrases"]:
                    _flag(out, "DEFER", "يحتاج اسم الإشارة المبيَّن إلى خبر")
            else:
                out["objects"].append(_noun(out, tokens.pop(0), "خبر", "رفع"))
                out.update(action="تصنيف", voice="nominal")
            return
        if (
            len(tokens) > 1 and tokens[0].key.startswith("إيا") and free_family(tokens[0])
            and _split_verb(tokens[1])[0]
        ):
            out["objects"].append(_noun(out, tokens.pop(0), "مفعول به مقدّم", "نصب"))
    front = None
    if (
        len(tokens) > 1
        and _split_verb(tokens[0])[0] is None
        and _split_verb(tokens[1])[0] is not None
        and (
            lookup(tokens[0].raw) or tokens[0].key in _PRON
            or enhanced and (free_family(tokens[0]) or possessive(tokens[0]))
        )
    ):
        front = tokens.pop(0)
    w, attached = _split_verb(tokens[0])
    if not w:
        if len(tokens) == 1 and out["phrases"] and mode in {None, "هل"}:
            out["subject"] = _noun(out, tokens.pop(0), "مبتدأ", "رفع")
            out.update(action="استقرار", voice="nominal")
        else:
            _flag(out, "DEFER", "لا يقع المسند في القوالب المتاحة")
        return
    tokens.pop(0)
    e, req = _choose(out, w, mode, tokens, attached, front, relative_object=relative_object)
    if e is None:
        out["verb"] = _mention(w, "مسند", "غير معيّن")
        if front:
            tokens.insert(0, front)
        if attached:
            tokens.insert(0, attached)
        return
    connected = (
        (req == "جزم" or (enhanced and e.tense == "past" and e.form.endswith("تْ")))
        and w.mark() == "ِ" and e.form.endswith("ْ")
    )
    _putative(out, w, e.form[:-1] + "ِ" if connected else e.form)
    out.update(action=e.action, voice=e.voice, tense=e.tense)
    if relative_object:
        _assume(out, "تقدير نصب مفعول الصلة مع عائد مستتر")
        out["alternatives"].append(dict(form=w.raw, role="فاعل ظاهر", requires="قراءة صلة أخرى"))
    if e.tense == "imperative":
        out["mode"] = "command"
    built = e.tense != "present" or e.subject in {"هن", "أنتن"}
    slot = req if e.tense == "present" else None
    sign = "السكون" if e.tense == "imperative" or e.subject else "الفتح"
    if enhanced and e.tense == "past" and e.subject in {"هم", "هما"}:
        sign = "الضم" if e.subject == "هم" else "الفتح"
    if e.action == "رؤية":
        sign = "الفتح المقدّر"
    if built:
        sign = "مبني على " + sign + (" في محل " + slot if slot else "")
    elif enhanced and e.subject in {"هم", "أنتم", "هما", "أنتما", "أنتِ"}:
        sign = req + "، وعلامته " + ("ثبوت النون" if req == "رفع" else "حذف النون")
    else:
        sign = req + "، وعلامته " + {"رفع": "الضمة", "نصب": "الفتحة", "جزم": "السكون"}[req]
    if connected:
        sign += "، وحُرّك الآخر بالكسر لالتقاء الساكنين"
    out["verb"] = _mention(
        w,
        "مسند",
        "مبني" if built else "معرب",
        slot=slot,
        sign=sign,
        reading=e.form,
        tense=e.tense,
        voice=e.voice,
    )
    role = "نائب فاعل" if e.voice == "passive" else "فاعل"
    if enhanced and front and e.tense == "present" and e.subject in {"أنا", "نحن"} and front.key == e.subject:
        actor = _noun(out, front, "مبتدأ", "رفع")
        actor["predicate_role"] = role
        front = None
    elif e.tense == "imperative" or (e.tense == "present" and e.subject in {"أنا", "نحن"}):
        actor = _invisible(w, e.subject, role)
    elif e.subject:
        extra = {}
        if enhanced:
            from .reference_forms import readings

            suffix, person = actor_part(w, e)
            forms = [r["form"] for r in readings(suffix.raw, "subject_suffix") if r["person"] == person]
            extra = dict(reference_family="subject_suffix", alternatives=forms, person=person)
            if e.subject == "هما":
                female = e.form.endswith("َتَا") if e.tense == "past" else w.key.startswith("ت")
                extra["host_gender"] = "f" if female else "m"
            if not forms:
                _flag(out, "REJECT", "ضمير الرفع لا يوافق بنية الفعل")
        else:
            suffix = w.part(len(w.key) - 1)
        actor = _mention(
            suffix,
            role,
            "مبني",
            pronoun=True,
            pronoun_form=e.subject,
            slot="رفع",
            sign="ضمير متصل في محل رفع",
            **extra,
        )
        if enhanced and front and free_family(front) == "independent" and front.key == lookup_key(e.subject):
            resumed = actor
            actor = _noun(out, front, "مبتدأ", "رفع")
            actor.update(predicate_role=role, resumptive=resumed)
            if front.key == "أنت" and front.mark() and front.mark() != ("ِ" if e.subject == "أنتِ" else "َ"):
                _flag(out, "REJECT", "ضمير المخاطب لا يطابق ضمير الفعل")
            front = None
    elif front:
        actor = _noun(out, front, "مبتدأ", "رفع")
        actor["predicate_role"] = role
        front = None
    elif tokens and not (
        e.maximum and not attached and (
            relative_object or _take_object(tokens)
            or enhanced and tokens[0].key.startswith("إيا") and free_family(tokens[0])
            or enhanced and len(tokens) == 2 and free_family(tokens[0]) == "demonstrative"
            and tokens[1].key.startswith("ال") and tokens[1].mark() == "َ"
        )
    ):
        actor = _noun(out, tokens.pop(0), role, "رفع")
        if enhanced:
            _specifier(out, actor, tokens)
    else:
        implicit = "هي" if w.key.startswith("ت") and e.tense == "present" or e.form.endswith("تْ") else "هو"
        if w.key.startswith("ت") and e.tense == "present":
            if out["mode"] == "prohibition":
                implicit = "أنت"
            else:
                _flag(out, "DEFER", "ضمير المضارع محتمل بين الغائبة والمخاطب")
        actor = _invisible(w, implicit, role)
    out["subject"] = actor
    if (
        not actor["pronoun"]
        and len(actor["kinds"]) == 1
        and e.tense != "imperative"
        and not e.subject
        and e.voice == "active"
    ):
        kind = actor["kinds"][0]
        if PROFILES[kind]["group"] in {"person", "name"}:
            female = kind.endswith("ة") or kind in {"هند", "مريم", "ليلى", "سلمى", "هدى", "أم", "أخت"}
            feminine_form = (
                e.tense == "present" and w.key.startswith("ت") or e.tense == "past" and e.form.endswith("تْ")
            )
            if female != feminine_form:
                _flag(out, "DEFER", "يتطلب توافق التأنيث والتذكير قراءة أخرى")
    if actor["pronoun"] and not actor.get("implicit") and not e.subject:
        if enhanced:
            from .reference_forms import readings

            feminine = e.form.endswith("تْ") if e.tense == "past" else w.key.startswith("ت")
            for row in readings(actor["surface"], actor["reference_family"]):
                addressee = (
                    actor.get("predicate_role") and e.tense == "present" and feminine
                    and row["person"] == 2 and row["gender"] == "m" and row["number"] == "sg"
                )
                if not addressee and (
                    row["person"] != 3 or row["number"] != "sg" or (row["gender"] == "f") != feminine
                ):
                    _flag(out, "DEFER", "يتطلب إسناد الفعل إلى الضمير قراءة أخرى")
                    break
        elif actor.get("pronoun_form") in {"أنا", "نحن", "أنت", "أنتم"}:
            _flag(out, "DEFER", "يتطلب توافق ضمير الفعل والاسم الظاهر قراءة أخرى")
    if front:
        tokens.insert(0, front)
        _flag(out, "DEFER", "يلزم تحليل مستقل للاسم المتقدّم")
    if attached:
        kasra = enhanced and (e.form.endswith("ِ") or w.key.endswith("ي"))
        out["objects"].append(_pronoun(out, attached, "مفعول به", "نصب", kasra))
    if tokens and not front and not out["objects"]:
        out["objects"].append(_noun(out, tokens.pop(0), "مفعول به", "نصب"))
        if enhanced:
            _specifier(out, out["objects"][-1], tokens)
    if len(out["objects"]) > e.maximum:
        overt = any(t["kinds"] or t["pronoun"] for t in out["objects"])
        _flag(out, "REJECT" if overt else "DEFER", "تجاوز عدد المفاعيل تعدية الفعل في هذه القراءة")
    elif len(out["objects"]) < e.minimum:
        _flag(out, "DEFER", "يلزم مفعول في هذا القالب")


def parse_clause(
    text: str, offset: int = 0, *, references=False, relative_object=False, condition_jussive=False,
) -> dict:
    """One clause. Each PP and the remaining frame have independent conditions."""
    if type(offset) is not int or offset < 0 or type(text) is not str:
        raise ValueError("invalid clause or source offset")
    if (
        not all(type(x) is bool for x in (references, relative_object, condition_jussive))
        or (relative_object or condition_jussive) and not references
    ):
        raise ValueError("invalid reference mode")
    if len(text) > 65536:
        raise ResourceLimit("Clause source budget")
    terms = exact_terms(text)
    if len(terms) > 512 or any(len(t["surface"]) > 128 for t in terms):
        raise ResourceLimit("Clause term budget")
    out = dict(
        law=LAW,
        status="OK",
        issues=[],
        assumptions=[],
        mode="assert",
        polarity="positive",
        action="",
        voice="nominal",
        verb=None,
        subject=None,
        objects=[],
        phrases=[],
        markers=[],
        alternatives=[],
        unassigned=[],
        question=text.strip().endswith(("؟", "?")),
    )
    if references:
        from .reference_syntax import LAW as REFERENCE_LAW

        out["law"] = REFERENCE_LAW
    last = 0
    words = []
    for t in terms:
        a, b = t["codepoint_span"]
        if text[last:a].strip() or any(ch in text[last:a] for ch in "\r\n\u2028\u2029"):
            _flag(out, "DEFER", "فاصل يحتاج إلى تجزئة مستقلة")
            out["unassigned"].append(dict(surface=text[last:a], span=[last + offset, a + offset]))
        last = b
        token = _Token(t["surface"], a + offset, references)
        if not token.key:
            foreign = any(
                ch.isnumeric() or ch.isascii() or (ch.isalpha() and not ("ء" <= ch <= "ي" or ch == "ٱ"))
                for ch in token.raw
            )
            _flag(
                out,
                "DEFER" if foreign else "REJECT",
                "مادة خارج المدخل العربي" if foreign else "رسم أو ضبط غير صالح",
            )
            out["unassigned"].append(dict(surface=token.raw, span=token.span))
        words.append(token)
    if text[last:].strip() not in {"", ".", "؟", "!", "?"}:
        _flag(out, "DEFER", "مادة خارج نطاق التحليل")
        out["unassigned"].append(dict(surface=text[last:], span=[last + offset, len(text) + offset]))
    if words and words[0].key == "ثم" and not (references and words[0].mark(0) == "َ"):
        w = words.pop(0)
        _putative(out, w, "ثُمَّ")
        out["markers"].append(dict(surface=w.raw, span=w.span, operator="ثُمَّ", cells=cells("ثُمَّ")))
    mode = _mode(out, words)
    kept = _collect_phrases(out, text, offset, words)
    if not mode:
        mode = _mode(out, kept)
    if kept and kept[0].key.startswith("أ") and len(kept[0].key) > 1 and not mode:
        first = kept[0]
        if (
            _split_verb(first)[0] is not None
            and _split_verb(first.part(1))[0] is not None
            and is_verb(first.part(1).raw)
            and not first.mark(1)
        ):
            _flag(out, "DEFER", "همزة الاستفهام وألف المضارعة تحتاجان إلى تعيين")
    if condition_jussive and mode is None:
        mode = "إن"
        _assume(out, "طلب الجزم من أداة الشرط في الإطار المحيط")
    _frame(out, kept, mode, relative_object=relative_object)
    if out["question"]:
        out["mode"] = "question"
    if kept:
        out["unassigned"].extend(dict(surface=w.raw, span=w.span) for w in kept)
        _flag(out, "DEFER", "بقيت كلمات دون إسناد في هذا القالب")
    out["unassigned"].sort(key=lambda term: term["span"])
    for pp in out["phrases"]:
        if (
            out["objects"]
            and pp["operator"] in {"فِي", "عَلَى"}
            and out["action"] in {"رؤية", "قراءة"}
            and pp["span"][0] >= out["objects"][0]["span"][1]
        ):
            pp["ambiguous"] = True
            pp["attachments"] = ["الفعل", "المفعول به"]
    return out
