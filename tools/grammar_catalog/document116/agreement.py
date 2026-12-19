"""Finite lexical agreement hypotheses, independent of candidate selection."""

from nabt.discourse_laws import combine_compatibility, feature_compatibility

from .meaning import FEM

# Only the document lexicon is in scope. Dual and collective agreement need
# their own number checks. A disputed gender does not eliminate a competitor.
_FEMININE = FEM | {"بنت", "أرض", "ريح", "سماء", "عين", "إربد", "عمان"}
_VARIABLE = {"طريق", "سكين", "كأس", "سوق", "عمان#بلد"}
_VALUES = {"gender": {"m": 0, "f": 1}, "number": {"sg": 0, "dual": 1, "pl": 2},
           "person": {1: 1, 2: 2, 3: 3}}


def features(kind, term):
    """A number belongs to the occurrence. Never infer duality from its lemma."""
    stem = kind.split("#")[0]
    gender = "f" if stem.endswith("ة") or stem in _FEMININE else "m"
    if kind in _VARIABLE:
        gender = None
    number = "dual" if term.get("number") == "dual" else "sg"
    if kind in {"زوار", "بيانات", "جمل#تراكيب"}:
        number = "pl"
        if kind != "زوار":
            # Non-human broken/sound plurals are outside this agreement law.
            gender = None
    return dict(gender=gender, number=number, person=3)


def agreement(reading, target_features):
    return combine_compatibility([
        feature_compatibility(values[reading[key]], values.get(target_features.get(key)))
        for key, values in _VALUES.items() if reading.get(key) is not None
    ])
