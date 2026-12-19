"""Finite host rules for nabt.document116.reference-clause.v1.

The clause reader supplies the slot, licensed stem inventory and source spans.
The inventories below extend the educational templates only. In particular,
no letter at a word edge by itself establishes a clitic or a referent.
"""

from dataclasses import replace

from nabt.corpus_evidence import lookup_clusters, lookup_key

from .lexicon import lookup
from .reference_forms import readings

LAW = "nabt.document116.reference-clause.v1"


def free_family(w):
    """Check the undiacritized shape here. The slot checks all marks later."""
    for family in ("independent", "demonstrative"):
        if readings(w.key, family):
            return family
    return None


def restore_ta(raw):
    """Only called on a final t before a recognized suffix or dual ending."""
    i = lookup_clusters(raw)[-1][2]
    return raw[:i] + "ة" + raw[i + 1 :]


def possessive(w):
    """Split only at a lexical host. Never substitute restored ة in the source."""
    if lookup(w.raw):
        return None
    for width in range(min(3, len(w.key) - 1), 0, -1):
        at = len(w.key) - width
        if not readings(w.key[at:], "genitive_suffix"):
            continue
        host = w.part(0, at)
        raw = host.raw
        if host.key.endswith("ت") and not lookup(raw):
            raw = restore_ta(raw)
        kinds = lookup(raw)
        if kinds:
            return host, w.part(at), raw, kinds
    return None


def suffix_forms(w, slot, kasra):
    family = "genitive_suffix" if slot == "جر" else "object_suffix"
    forms = []
    for row in readings(w.raw, family):
        form = row["form"]
        if form.startswith(("هِ", "هُ")) and form.startswith("هِ") != kasra:
            continue
        forms.append(form)
    return family, forms


# In the past templates, the vowel belongs to the final stem consonant.
# The spelling of the actor excludes the separating alif in كتبوا.
_PAST = (
    ("ْ", "تُ", "أنا"),
    ("ْ", "تَ", "أنت"),
    ("ْ", "تِ", "أنتِ"),
    ("ْ", "تُمَا", "أنتما"),
    ("ْ", "تُمْ", "أنتم"),
    ("ْ", "تُنَّ", "أنتن"),
    ("ْ", "نَا", "نحن"),
    ("ْ", "نَ", "هن"),
    ("َ", "ا", "هما"),
    ("َتَ", "ا", "هما"),
    ("ُ", "وا", "هم"),
    ("ُ", "و", "هم"),  # only before an attached object
)


def _personal_forms(e):
    """Keep long vowels and hamza-seat changes outside the sound stem rule."""
    if e.voice != "active":
        return
    if e.tense == "past" and not e.subject and e.form.endswith("َ"):
        if "ا" in lookup_key(e.form)[1:] or e.form.endswith("ءَ"):
            return
        for ending, tail, actor in _PAST:
            if e.form.endswith("أَ") and actor in {"هم", "هما"}:
                continue
            yield replace(e, form=e.form[:-1] + ending + tail, subject=actor)
    if e.tense != "present" or e.slot != "رفع" or e.form[0] not in "يت":
        return
    stem = e.form[:-1]
    if stem.endswith(("أ", "ء")) or any(c in "اوي" for c in lookup_key(stem)[1:-1]):
        return
    second = stem[0] == "ت"
    if stem != "يَكْتُب":  # The original reader already admits يكتبن in every mood.
        yield replace(e, form=stem + "ْنَ", subject="أنتن" if second else "هن", slot="")
    # In تكتبان both the addressees and a female pair remain possible.
    endings = [("َا", "نِ", "هما"), ("ُو", "نَ", "أنتم" if second else "هم")]
    if second:
        endings.extend([("َا", "نِ", "أنتما"), ("ِي", "نَ", "أنتِ")])
    for tail, nun, actor in endings:
        yield replace(e, form=stem + tail + nun, subject=actor)
        for slot in ("نصب", "جزم"):
            yield replace(e, form=stem + tail, subject=actor, slot=slot)
            if tail == "ُو":
                yield replace(e, form=stem + tail + "ا", subject=actor, slot=slot)


def verb_paradigms(verbs):
    """Inherit arity and action from the existing active reading."""
    table = {k: list(rows) for k, rows in verbs.items()}
    for pool in verbs.values():
        for e in pool:
            for row in _personal_forms(e):
                rows = table.setdefault(lookup_key(row.form), [])
                if row not in rows:
                    rows.append(row)
    return table


def actor_part(w, e):
    """Recover only the pronominal segment, plus the host's person constraint."""
    person = 1 if e.subject in {"أنا", "نحن"} else 2 if e.subject.startswith("أنت") else 3
    width = {"أنتما": 3, "أنتم": 2, "أنتن": 2, "نحن": 2}.get(e.subject, 1) if e.tense == "past" else 1
    indicative_nun = e.tense == "present" and e.slot == "رفع"
    separator = e.subject in {"هم", "أنتم"} and w.key.endswith("وا")
    stop = len(w.key) - int(separator or indicative_nun)
    return w.part(stop - width, stop), person
