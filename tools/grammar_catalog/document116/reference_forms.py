"""Bounded reference paradigms for document.compose.

Reuse the installed person and discourse paradigms. The educational additions
below describe forms and possible slots only. A host, a syntactic reading and
the identity of any referent are independent premises. In the progressive
trace, 1c..4c count *projected A116 cells*, not radical letters, Unicode
characters or antecedents. Cell spans are local to a candidate citation.
"""

from collections import defaultdict
from functools import lru_cache
from unicodedata import normalize

from nabt.alphabet import ALPHABET_ID
from nabt.codec import append_numbers, encode_cells
from nabt.corpus_evidence import lookup_key
from nabt.discourse_reader import _DEMONSTRATIVES, _RELATIVES
from nabt.person_evidence import installed_registry

from ..classical_roles import compatible
from .lexicon import cells

LAW = "nabt.document116.reference-forms.v1"


@lru_cache(maxsize=1)
def _inventory():
    """Index whole paradigms, without assigning a role from a word ending."""
    index = defaultdict(list)

    def add(family, form, person=None, gender=None, number=None, slot=None, grammar="مبني"):
        row = dict(
            form=form,
            family=family,
            person=person,
            gender=gender,
            number=number,
            slot=slot,
            grammar=grammar,
        )
        rows = index[family, lookup_key(form)]
        if row not in rows:
            rows.append(row)

    def features(p):
        number = ("sg", "dual", "pl")[p["number"]]
        # The common dual pronoun imposes no gender constraint. A dual
        # demonstrative or relative below can still require one.
        gender = None if number == "dual" else ("m", "f", None)[p["gender"]]
        return p["person"], gender, number

    persons = installed_registry()
    profiles = {p["qac"]: features(p) for p in persons["profiles"]}
    for row in persons["separate_pronouns"]:
        add("independent", row["surface"], *features(row), "رفع")
    for row in persons["attached_forms"]:
        form, host = row["surface"], row["host"]
        profile = profiles[row["qac"]]
        if host in {"verb", "either"}:
            add("object_suffix", form, *profile, "نصب")
        if host in {"noun", "either"}:
            add("genitive_suffix", "يْ" if form == "ي" else form, *profile, "جر")
        # Detached accusative forms use إياي, and هُ even after the long ا.
        if host != "verb" and not form.startswith("هِ"):
            add("independent", "إِيَّا" + ("يَ" if form == "ي" else form), *profile, "نصب")

    # A separator alif after واو الجماعة belongs to the host spelling.
    # The verb must supply person for نون النسوة, واو الجماعة and ألف الاثنين.
    for form, codes in (
        ("تُ", "1S"), ("تَ", "2MS"), ("تِ", "2FS"), ("تُمَا", "2MD 2FD"),
        ("تُمْ", "2MP"), ("تُنَّ", "2FP"), ("نَا", "1P"), ("يْ", "2FS"),
        ("نَ", "2FP 3FP"), ("وْ", "2MP 3MP"), ("ا", "2MD 2FD 3MD 3FD"),
    ):
        for code in codes.split():
            add("subject_suffix", form, *profiles[code], "رفع")

    for family, rows in (("demonstrative", _DEMONSTRATIVES), ("relative", _RELATIVES)):
        for form, gender, number, construction, _ in rows:
            sex = {"masculine": "m", "feminine": "f", None: None}[gender]
            count = {"singular": "sg", "dual": "dual", "plural": "pl"}[number]
            if construction == "inflected":
                slots = ("رفع",) if form.endswith("انِ") else ("نصب", "جر")
                for slot in slots:
                    add(family, form, 3, sex, count, slot, "معرب")
            else:
                add(family, form, 3, sex, count)
    for form in ("مَنْ", "مَا"):
        add("relative", form, 3)
    for form in "مَنْ مَا مَاذَا أَيْنَ مَتَى أَيَّانَ كَيْفَ أَنَّى كَمْ".split():
        add("interrogative", form)
    for form in "مَنْ مَا مَهْمَا مَتَى أَيَّانَ أَيْنَ أَيْنَمَا أَنَّى حَيْثُمَا كَيْفَمَا إِذَا".split():
        add("conditional", form)
    for form in "هُنَا هُنَاكَ هُنَالِكَ ثَمَّ ثَمَّةَ حَيْثُ".split():
        add("place", form, slot="نصب")
    for form in "الْآنَ أَمْسِ إِذْ إِذَا قَطُّ قَبْلُ بَعْدُ".split():
        add("time", form, slot="نصب")
    for form in "الْيَوْمَ غَدًا صَبَاحًا مَسَاءً لَيْلًا".split():
        add("time", form, slot="نصب", grammar="معرب")
    return dict(index)


def readings(raw, family):
    """All compatible readings in the requested family, including ties.

    NFC and article wasl are lookup projections only. The caller retains the
    original surface and boundaries, also for an inferred (empty) subject.
    """
    if type(raw) is not str or type(family) is not str:
        raise TypeError("Expected a spelling and a reference family")
    written = normalize("NFC", raw)
    if written.startswith("ٱل"):
        written = "ا" + written[1:]
    rows = _inventory().get((family, lookup_key(written)), ())
    return [row.copy() for row in rows if compatible(written, row["form"])]


def derive(g, key, reading):
    """Build a retractable ordered derivation of one inventory form.

    Each block grows by one adjacent cell. Longer forms reuse complete blocks,
    never truncating the suffix or treating an encoded block as a new cell.
    A licensed lift establishes only a citation candidate at this position.
    """
    if (
        type(reading) is not dict
        or type(reading.get("form")) is not str
        or type(reading.get("family")) is not str
        or (reading.get("person") is not None and type(reading["person"]) is not int)
        or reading not in readings(reading["form"], reading["family"])
    ):
        raise ValueError("Unknown reference paradigm")
    form = reading["form"]
    # In اللَّذان and similar forms the two written lams already express
    # both carriers of the geminate. Do not create a third lam from shadda.
    citation = form.replace("اللّ", "الْل", 1) if form.startswith("اللّ") else form
    sequence = cells(citation)
    stages = []

    def stage(unit, lo, hi, number, children=()):
        name = f"{key}.{lo}-{hi}"
        node = g.add(name, "A116_ATOM" if not children else "A116_JOIN", children)
        stages.append(dict(node=node, unit=unit, cell_span=[lo, hi], number=str(number)))
        return node, number

    blocks = []
    for start in range(0, len(sequence), 4):
        for i in range(start, min(start + 4, len(sequence))):
            atom, value = stage("1c", i, i + 1, encode_cells([sequence[i]]))
            if i == start:
                block, total = atom, value
            else:
                width = i + 1 - start
                block, total = stage(
                    f"{width}c", start, i + 1, append_numbers(total, value), [block, atom]
                )
        blocks.append((block, total))
    head, number = blocks[0]
    for index, (block, value) in enumerate(blocks[1:], 2):
        head, number = stage(
            "blocks", 0, min(4 * index, len(sequence)), append_numbers(number, value), [head, block]
        )
    node = g.add(key + ".form", "LIFT_REFERENCE_FORM", [head])
    return dict(
        law=LAW, alphabet=ALPHABET_ID, node=node, citation=citation,
        cells=sequence, number=str(number), stages=stages,
    )
