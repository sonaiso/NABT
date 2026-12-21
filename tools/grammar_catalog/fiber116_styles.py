"""Conditional style and deixis plans for the NTP Fiber116 owner.

These fully vocalized frames are authored hypotheses. They identify the force
and the slots *within this grammar*. They never upgrade read_discourse, certify
free Arabic, infer truth, promote speech to action or choose a lexical sense.
The installed governor equations check roles AFTER recognizing a frame. The
installed discourse owner binds first/second person only in an explicit quoted
turn. Returning None means unsupported input, not a negative linguistic result.
"""

from nabt.discourse_context import read_context, resolve_reference
from nabt.discourse_laws import negate_polarity
from nabt.governors import check_assignment, installed_table
from nabt.text_ir import span_dict
from nabt.word_reader import _source, _span

LAW = "nabt.fiber116.styles.v1"
# Singular, masculine, triptote classroom names and predicates only.
_NAMES = frozenset("زَيْد خَالِد سَالِم سَعْد حَامِد رَاشِد نَادِر مَازِن سَامِر فَارِس عَادِل بَاسِل يَاسِر ثَابِت".split())
_PREDICATES = frozenset("حَكِيم كَاتِب عَالِم حَاضِر غَائِب نَاجِح مُجْتَهِد مُسَافِر طَبِيب".split())
_DAYS = "السَّبْتِ الْأَحَدِ الِاثْنَيْنِ الثُّلَاثَاءِ الْأَرْبِعَاءِ الْخَمِيسِ الْجُمُعَةِ".split()
_SHIFT = {"أَمْسِ": -1, "الْيَوْمَ": 0, "غَدًا": 1}
# (row, style, force, tense). Keep rhetorical scopes in the representation.
_NOMINAL = {
    "إِنَّ": (1, "توكيد", "ASSERT", None),
    "كَأَنَّ": (3, "تشبيه", "ASSERT", None),
    "لَيْتَ": (5, "تمنٍّ", "WISH", None),
    "لَعَلَّ": (6, "ترجٍّ", "HOPE", None),
    "كَانَ": (7, "خبر ماضٍ", "ASSERT", "past"),
    "أَصْبَحَ": (8, "صيرورة", "ASSERT", None),
    "صَارَ": (12, "صيرورة", "ASSERT", None),
    "لَيْسَ": (14, "نفي اسمي", "ASSERT", None),
}
_VP = {
    "كَتَبَ": ("يَكْتُب", "كِتَابًا"), "قَرَأَ": ("يَقْرَأ", "كِتَابًا"),
    "فَتَحَ": ("يَفْتَح", "الْبَابَ"), "أَغْلَقَ": ("يُغْلِق", "الْبَابَ"),
}
_ORDERS = {
    "اُكْتُبْ": ("تَكْتُبْ", "كِتَابًا"), "اِقْرَأْ": ("تَقْرَأْ", "كِتَابًا"),
    "اِفْتَحْ": ("تَفْتَحْ", "الْبَابَ"), "أَغْلِقْ": ("تُغْلِقْ", "الْبَابَ"),
}
_CONDITIONS = {
    "إِنْ": (71, ("تَجْتَهِدْ", "تَدْرُسْ"), "تَنْجَحْ"),
    "مَنْ": (72, ("يَجْتَهِدْ", "يَدْرُسْ"), "يَنْجَحْ"),
}
_PERSON = {
    "أَنَا": ("speaker", "كَتَبْتُ", "أَكْتُبُ", "سَأَكْتُبُ"),
    "أَنْتَ": ("addressee", "كَتَبْتَ", "تَكْتُبُ", "سَتَكْتُبُ"),
}
_WRITER = ("فاعل التأليف", "صاحب صنعة النثر", "متولّي الكتابة في عمل إداري")


def _case(word, stems):
    for ending, mark in (("ٌ", 1), ("ًا", 0), ("ٍ", 2)):
        if word.endswith(ending) and word[:-len(ending)] in stems:
            return mark
    return None


def _governor(number, marks):
    entry = installed_table().entries[number - 1]
    if not check_assignment(entry.class_code, marks)["complete"]:
        return None
    return {"row": number, "class": entry.class_code,
            "role_marks": [[k, v] for k, v in sorted(marks.items())]}


def _frame(kind, *, force="ASSERT", negative=False, **slots):
    return dict(style=kind, force=force, polarity=negate_polarity("positive") if negative else "positive",
                world_truth=None, speaker_intent=None, **slots)


def _nominal(words):
    op = words[0]
    if len(words) == 3 and op == "إِنَّمَا":
        _, subj, pred = words
        if _case(subj, _NAMES) == _case(pred, _PREDICATES) == 1:
            return _frame("قصر بإنما", subject=subj, predicate=pred, operator=op, comparison_set=None)
    if (len(words) == 3 and op in ("الطَّالِبُ", "الرَّجُلُ")
            and words[1] in ("الْمُجْتَهِدُ", "الصَّالِحُ") and _case(words[2], _PREDICATES) == 1):
        return _frame("تقييد بالوصف", subject=op, modifier=words[1], predicate=words[2])
    if len(words) == 2:
        subj, pred = words
        if _case(subj, _NAMES) == _case(pred, _PREDICATES) == 1:
            return _frame("خبر اسمي", subject=subj, predicate=pred)
    if len(words) == 3 and op in _NOMINAL:
        row, kind, force, tense = _NOMINAL[op]
        _, subj, pred = words
        law = _governor(row, {0: _case(subj, _NAMES), 1: _case(pred, _PREDICATES)})
        if law:
            return _frame(kind, force=force, negative=row == 14, operator=op,
                          subject=subj, predicate=pred, tense=tense, governor=law)
    if len(words) == 3 and _case(op, _NAMES) == 1:
        _, link, tail = words
        if link == "فِي" and tail in ("الْبَيْتِ", "الْمَدْرَسَةِ", "الْمَسْجِدِ"):
            return _frame("خبر شبه جملة", subject=op, place=tail, governor=_governor(40, {6: 2}))
        if link == "طَالِبُ" and tail in ("الْعِلْمِ", "الْفِقْهِ"):
            return _frame("إضافة", subject=op, construct=link, complement=tail)
        if link in ("طَالِبٌ", "رَجُلٌ") and tail in ("مُجْتَهِدٌ", "صَالِحٌ"):
            return _frame("وصف أو تعدد خبر", subject=op, first=link, second=tail)
    if len(words) == 4 and op == "مَا" and words[2] == "إِلَّا":
        _, subj, _, pred = words
        if _case(subj, _NAMES) == _case(pred, _PREDICATES) == 1:
            return _frame("قصر بالنفي والاستثناء", subject=subj, predicate=pred,
                          operator="مَا … إِلَّا", comparison_set=None)
    return None


def _verbal(words):
    op = words[0]
    if len(words) == 3 and _case(words[1], _NAMES) == 1:
        for past, (stem, obj) in _VP.items():
            verb, subject, patient = words
            if patient == obj and verb in (past, stem + "ُ"):
                return _frame("خبر فعلي", subject=subject, verb=verb, object=patient,
                              tense="past" if verb == past else "imperfect")
    if len(words) == 4 and op in ("لَمْ", "لَنْ", "لَا", "سَوْفَ") and _case(words[2], _NAMES) == 1:
        _, verb, subject, patient = words
        ending, row, tense = {"لَمْ": ("ْ", 59, "past"), "لَنْ": ("َ", 64, "future"),
                              "لَا": ("ُ", None, "imperfect"), "سَوْفَ": ("ُ", None, "future")}[op]
        if any(verb == stem + ending and patient == obj for stem, obj in _VP.values()):
            neg = op != "سَوْفَ"
            return _frame("نفي فعلي" if neg else "استقبال", negative=neg, operator=op, verb=verb,
                          subject=subject, object=patient, tense=tense,
                          governor=_governor(row, {2: 3 if row == 59 else 0}) if row else None)
    for verb, (jussive, obj) in _ORDERS.items():
        if words in ([verb], [verb, obj]):
            return _frame("أمر", force="COMMAND", verb=verb, object=obj if len(words) == 2 else None)
        if words in (["لَا", jussive], ["لَا", jussive, obj]):
            return _frame("نهي", force="PROHIBITION", verb=jussive, operator="لَا",
                          object=obj if len(words) == 3 else None, governor=_governor(61, {2: 3}))
    if len(words) == 2 and op == "يَا" and words[1].endswith("ُ") and words[1][:-1] in _NAMES:
        return _frame("نداء", force="VOCATIVE", vocative=words[1], governor=_governor(95, {13: 1}))
    if len(words) == 3 and op in _CONDITIONS:
        row, verbs, result = _CONDITIONS[op]
        if words[1] in verbs and words[2] == result:
            return _frame("شرط", operator=op, antecedent=words[1], consequent=result,
                          governor=_governor(row, {11: 3, 12: 3}), converse=None, occurrence=None)
    return None


def _turn(text):
    if not text.startswith("قَالَ "):
        return text, None
    prefix, sep, body = text.partition(" «")
    parts = prefix.split(" ")
    if not sep or len(parts) != 5 or not body.endswith("»"):
        return None, None
    _, speaker, target, when, weekday = parts
    if (_case(speaker, _NAMES) != 1 or not target.startswith("لِ") or _case(target[2:], _NAMES) != 2
            or when != "يَوْمَ" or weekday not in _DAYS or speaker[:-1] == target[2:-1]):
        return None, None
    return body[:-1], (speaker, target[2:-1] + "ٌ", weekday)


def _deictic(body, text, turn):
    words = body.split(" ")
    if len(words) != 4 or words[0] not in _PERSON or words[2] != "كِتَابًا" or words[3] not in _SHIFT:
        return None
    pronoun, verb, obj, relative = words
    role, past, present, future = _PERSON[pronoun]
    shift = _SHIFT[relative]
    if (verb, shift) not in ((past, -1), (past, 0), (present, 0), (future, 1)):
        return None
    entities = []
    bindings = {}
    if turn:
        for name, entity in zip(("speaker", "addressee"), turn[:2], strict=True):
            bindings[name] = name
            entities.append({"id": name, "name": entity, "gender": "masculine",
                             "number": "singular", "kind": "person"})
    ctx = read_context({"entities": entities, **bindings})
    # The discourse owner expects UTF-8 byte spans, including the quotation prefix.
    source = _source(text, "input", LAW)
    start = source.raw_bytes.index(pronoun.encode())
    span = span_dict(_span(source, start, start + len(pronoun.encode())))
    ref = resolve_reference(pronoun, origin=role, context=ctx, mentions=[], scope=LAW,
                            profile={"number": "singular"}, span=span)
    if turn and ref["status"] != "RESOLVED":
        return None
    return _frame("إحالة وزمان", person=role, pronoun=pronoun, verb=verb, object=obj,
                  initial_reference=ref, quoted=bool(turn), relative_day=relative, relative_shift=shift,
                  candidate_name=turn[int(role == "addressee")] if turn else None,
                  candidate_weekday=_DAYS[(_DAYS.index(turn[2]) + shift) % 7] if turn else None,
                  context_weekday=turn[2] if turn else None)


def _reading(text):
    if not text or text != text.strip() or len(text) > 512 or text.endswith("؟."):
        return None
    body, turn = _turn(text.removesuffix("."))
    if not body:
        return None
    if turn:
        return _deictic(body, text, turn)
    question = body.endswith("؟")
    words = body.removesuffix("؟").split(" ")
    marked = words[0] == "هَلْ"
    if marked:
        words = words[1:]
    if not words or not all(words):
        return None
    item = _nominal(words) or _verbal(words)
    if question or marked:
        if not item or item["force"] != "ASSERT" or item["style"] == "شرط":
            return None
        item.update(operator_scope=item["style"], style="استفهام", force="QUESTION",
                    question_governor=_governor(86, {}) if marked else None)
        return item
    return item or _deictic(body, text, None)


def analyze(text: str) -> dict | None:
    """Generate a conditional plan. Candidate payloads remain inert after withdrawal."""
    row = _reading(text) if type(text) is str else None
    if row is None:
        return None
    readings = [row]
    facts = [["utterance", "text"]]
    rules = [{"head": "style", "requires": ["utterance"], "needs": ["rule"], "blockers": []}]
    present, required, needs = ["rule"], ["style"], []
    if "person" in row:
        # An utterance alone never supplies the identity of its speaker or the clock.
        role = row["person"]
        if row["quoted"]:
            facts += [["turn", "context"], ["named", role], ["calendar", "time"]]
        rules.extend([
            {"head": "anchored", "requires": ["style"], "needs": ["context", role], "blockers": []},
            {"head": "dated", "requires": ["style"], "needs": ["context", "time"], "blockers": []},
        ])
        required += ["anchored", "dated"]
    if row.get("predicate", "").startswith("كَاتِب"):
        readings = [dict(row, candidate_sense=sense) for sense in _WRITER]
        needs.append("sense")
    if row.get("second") is not None:
        readings = [dict(row, candidate_attachment=a) for a in ("صفة للأول", "خبر ثانٍ")]
        needs.append("attachment")
    rules.append({"head": "reading", "requires": required, "needs": needs, "blockers": []})
    vocabulary = sorted(set(present + [k for _, k in facts] + [k for r in rules for k in r["needs"]]))
    return {"kind": row["style"], "readings": readings, "facts": facts, "rules": rules,
            "goal": "reading", "present": present, "vocabulary": vocabulary, "world_truth": None,
            "scope": LAW + " — authored frame and conditional roles only, no lexical or world certification"}
