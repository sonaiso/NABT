"""Review every term, retaining unvocalized domains and dictionary alternatives.

The existing pinned heading index and Mukhtar alignment are retrieval aids
only. Neither a match nor a missing entry can authorize/veto a proposition.
"""

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256

from nabt.alphabet import HARAKAT, cell_id
from nabt.source_lexicon import SourceLexicon, source_registry

from .. import dictionary_reading
from ..operations import ROOT, exact_terms
from .lexicon import _ALIAS, _TANWIN, _read, lookup
from .segment import bare


@lru_cache(maxsize=1)
def _headings(raw):
    # SourceLexicon authenticates the installed bytes, including the Git blob.
    lex = SourceLexicon("maqayis", raw)
    index = defaultdict(list)
    for b in lex.blocks:
        if b.heading_status == "ROOT_HEADER_CANDIDATE":
            index[b.heading].append((b.start_byte, b.heading_end_byte, b.block_sha256))
    return index


def domains(word):
    """One mask per projected cell. Keep input spelling alongside these masks."""
    rows = _read(word)
    masks = []
    for ch, sign, doubled in rows:
        if ch == "آ":
            masks.extend([[cell_id("ء", 0)], [cell_id("ا", 3)]])
            continue
        base = _ALIAS.get(ch, ch)
        if doubled:
            masks.append([cell_id(base, 3)])
        possibilities = (HARAKAT.index(_TANWIN.get(sign, sign)),) if sign else range(3 if doubled else 4)
        masks.append([cell_id(base, h) for h in possibilities])
    return masks


def review(text):
    policy = source_registry()
    spec = policy["sources"]["maqayis"]
    with (ROOT / spec["checkout_default"]).open("rb") as fp:
        raw = fp.read(spec["bytes"] + 1)
    headings = _headings(raw)
    _, senses = dictionary_reading.resources()
    rows = []
    citations = {}
    for t in exact_terms(text):
        word = t["surface"]
        k = bare(word)
        candidates = [k]
        for prefix in ("ال", "بال", "وال", "فال", "كال", "لل"):
            if k.startswith(prefix) and len(k) > len(prefix):
                candidates.append(k[len(prefix) :])
        # Retain every exact heading hit after the declared lookup projection.
        hits = []
        for part in candidates:
            for a, b, stamp in headings.get(part, []):
                identity = "maqayis:" + str(a)
                citations[identity] = dict(heading=part, heading_span=[a, b], block_sha256=stamp)
                hits.append(identity)
        aliases = []
        for s in senses:
            if bare(s["lemma"]) in candidates and any(
                dictionary_reading.compatible(w, s["lemma"])
                for w in (word, word[1:].lstrip("َُِ") if k.startswith(("بال", "وال", "فال", "كال")) else "")
            ):
                name = "mukhtar:" + s["id"]
                citations[name] = {field: s[field] for field in ("lemma", "axis", "gloss_span", "root")}
                aliases.append(name)
        rows.append(
            dict(
                t,
                masks=domains(word),
                profile_candidates=lookup(word),
                heading_candidates=hits,
                dictionary_alternatives=aliases,
            )
        )
    return dict(
        terms=rows,
        citations=citations,
        authority="RETRIEVAL_ONLY",
        source_sha256=sha256(text.encode()).hexdigest(),
        maqayis_sha256=spec["sha256"],
        mukhtar_sha256=dictionary_reading.SOURCE_SHA,
        maqayis_heading_rows=sum(map(len, headings.values())),
        data_attribution=policy["attribution"],
        metadata_source="nabt.source-lexicon.v1",
    )
