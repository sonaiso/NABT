"""Count literal A116 mark completions without selecting a vocalization.

Every original carrier contributes exactly one cell. An explicit mark fixes
that cell, and a missing mark allows all four states. This is a question about
the installed word machine, not a spelling-to-pronunciation conversion.
"""
from functools import lru_cache
import unicodedata

from nabt.alphabet import ALPHABET_ID, ALPHABET_SIZE, CARRIERS, HARAKAT, MAX_CELLS, cell_id
from nabt.machine import DEAD_STATE, STATE_COUNT, Machine
from tools import aligned_acquisition as aligned
from . import graded_segments as sg


_OPTIONS = {c: tuple(cell_id(c, i) for i in range(len(HARAKAT))) for c in CARRIERS}
_MARK = {c: i for i, c in enumerate(HARAKAT)}
_FEATURES = {
    **{c: "HAMZA_SEAT" for c in "أإؤئ"},
    **{c: "TANWIN" for c in "ًٌٍ"},
    "ّ": "SHADDA", "آ": "MADDA", "ٱ": "HAMZAT_WASL", "ة": "TA_MARBUTA",
    "ى": "ALIF_MAQSURA", "ٰ": "DAGGER_ALIF", "ـ": "TATWEEL",
    "\u0653": "COMBINING_MADDA", "\u0654": "COMBINING_HAMZA", "\u0655": "COMBINING_HAMZA",
}


@lru_cache(maxsize=1)
def _law():
    """Materialize public transition results once, preserving all labelled edges."""
    wasl, waqf = Machine("wasl"), Machine("waqf")
    edges, modes = [], []
    for q in range(STATE_COUNT):
        edges.append(tuple(wasl.transition(q, a)[0] for a in range(ALPHABET_SIZE)))
        # As in sg.inspect, ibtida additionally requires an entire waqf path.
        # Every surviving nonempty path already has a live first transition.
        flags = {"ibtida": waqf.final(q), "wasl": wasl.final(q),
                 "fasl": wasl.final(q) and sg.separator(q) != DEAD_STATE,
                 "waqf": waqf.final(q)}
        modes.append(tuple(i for i, key in enumerate(sg.MODES) if flags[key]))
    return tuple(edges), tuple(modes), wasl.table_sha256


def _cells(link):
    if link is None:
        return None
    cells = []
    while link:
        link, atom = link
        cells.append(atom)
    return tuple(reversed(cells))


def _count_paths(choices):
    """One forward pass. Each live state stores a count and at most one path.

    Distinct prefixes entering the same state have exactly the same remaining
    continuations. After a merge no final path through it can be unique.
    """
    edges, modes, _ = _law()
    live = {0: (1, ())}
    for options in choices:
        after = {}
        for q, (n, link) in live.items():
            row = edges[q]
            for atom in options:
                target = row[atom]
                if target == DEAD_STATE:
                    continue
                if target in after:
                    after[target] = (after[target][0] + n, None)
                else:
                    after[target] = (n, (link, atom) if n == 1 else None)
        live = after
        if not live:
            break
    totals, unique = [0] * len(sg.MODES), [None] * len(sg.MODES)
    for q, (n, link) in live.items():
        for i in modes[q]:
            totals[i] += n
            unique[i] = link if totals[i] == 1 else None
    return tuple(totals), tuple(_cells(link) for link in unique)


def _excluded(token, features):
    """Separate malformed evidence from spelling needing an independent bridge."""
    for c in token:
        if c in _OPTIONS or c in _MARK:
            continue
        if c.isspace() or c in aligned._SEPARATORS:
            return "REJECT", "WORD_BOUNDARY_NOT_ALLOWED", ()
        if c in _FEATURES:
            features.add(_FEATURES[c])
        elif unicodedata.category(c).startswith("M"):
            features.add("UNSUPPORTED_MARK")
        else:
            features.add("UNKNOWN_CARRIER")
    labels = tuple(sorted(features))
    for piece in aligned._pieces(token):
        error = aligned._classification(piece["raw"])
        if error:
            return "REJECT", error, labels
    return "DEFER", "UNKNOWN_CARRIER" if "UNKNOWN_CARRIER" in features else "UNSUPPORTED_ORTHOGRAPHY", labels


def _compute(token):
    # A written alif is retained literally even at a possible article onset.
    # No inference about length, elision, support alif or hamza is made.
    features = {"ALIF"} if "ا" in token else set()
    choices = []
    i = missing = 0
    while i < len(token):
        options = _OPTIONS.get(token[i])
        if options is None:
            return (*_excluded(token, features), None, None, None, None)
        i += 1
        if i < len(token) and token[i] in _MARK:
            options = (options[_MARK[token[i]]],)
            i += 1
        else:
            missing += 1
        choices.append(options)
        if len(choices) > MAX_CELLS:
            return "DEFER", "RESOURCE_LIMIT", (), None, None, None, None
    counts, singleton = _count_paths(choices)
    code = "NO_MARKS" if missing == len(choices) else "PARTIAL_MARKS" if missing else "COMPLETE_MARKS"
    return "COUNTED", code, tuple(features), len(choices), missing, counts, singleton


# Cache immutable summaries for common tokens, never a caller's mutable report.
_cached = lru_cache(maxsize=32768)(_compute)


def count(token):
    """Return integer counts and conditional singleton witnesses per boundary.

    A zero is an exact empty set. A deferred or malformed source has no count.
    Singleton cells witness cardinality only and never alter the source.
    """
    out = {"schema": "nabt.graded-partial.v1", "scope": "LITERAL_A116_MARK_MASK",
           "alphabet_id": ALPHABET_ID, "source": None, "modes": list(sg.MODES),
           "counts": None, "singleton": None, "length": None, "missing": None,
           "features": [], "authority": "NONE", "reading_selected": False,
           "following_word_checked": False}
    if type(token) is not str or not token:
        return dict(out, status="REJECT", code="INVALID_TEXT")
    if len(token) > 2 * MAX_CELLS:
        return dict(out, status="DEFER", code="RESOURCE_LIMIT")
    try:
        token.encode("utf-8", errors="strict")
    except UnicodeError:
        return dict(out, status="REJECT", code="INVALID_UNICODE")
    compute = _cached if len(token) <= 128 else _compute
    status, code, features, length, missing, totals, singleton = compute(token)
    out.update(source=token, status=status, code=code, features=list(features),
               length=length, missing=missing)
    if totals is not None:
        out["table_sha256"] = _law()[2]
        out["counts"] = dict(zip(sg.MODES, totals, strict=True))
        out["singleton"] = {m: list(s) if s is not None else None
                            for m, s in zip(sg.MODES, singleton, strict=True)}
    return out
