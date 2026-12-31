"""Frozen external input audit; it does not score semantic/world truth.

The first 32 UD Arabic-PUD sentences were selected in original order before
running this adapter. CoNLL-U surface rows, including multiword tokens, supply
the independent segmentation reference. Some PUD clitics are separate word
rows with SpaceAfter=No rather than multiword-token ranges. We therefore report
both those surface units and their spacing-joined orthographic words. Neither
metric is falsely reported as syntactic/semantic interpretation accuracy.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from nabt.cognitive_fde.language_analysis import analyze, verify, REQUEST_SCHEMA

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evidence/fde_language_v1/external_pud"
SAMPLE_SHA256 = "84578fe438a6cda22f4b1c485c7268d8cc8cab4eb6dd6a853b3454afbdc36f93"
# A deliberately narrow category crosswalk. Other UD tags are unassessed;
# no lexical sense, case, attachment or semantic role is inferred from it.
UD_KIND = {"NOUN": "noun", "PROPN": "noun", "ADJ": "noun", "VERB": "verb", "AUX": "verb",
           "ADP": "particle", "CCONJ": "particle", "SCONJ": "particle", "PART": "particle"}


def cases():
    raw = (FIXTURE / "first32.conllu").read_bytes()
    manifest = json.loads((FIXTURE / "manifest.json").read_text())
    if sha256(raw).hexdigest() != SAMPLE_SHA256 or manifest["sample_sha256"] != SAMPLE_SHA256:
        raise ValueError("External UD reference differs from the fixed sample")
    records = []
    for block in raw.decode("utf-8").strip().split("\n\n"):
        meta, surface_rows, covered = {}, [], set()
        for line in block.splitlines():
            if line.startswith("# ") and " = " in line:
                key, value = line[2:].split(" = ", 1)
                meta[key] = value
            elif line and not line.startswith("#"):
                columns = line.split("\t")
                if len(columns) != 10:
                    raise ValueError("Invalid frozen CoNLL-U row")
                token_id, form = columns[:2]
                if "-" in token_id:
                    lo, hi = map(int, token_id.split("-"))
                    covered.update(range(lo, hi + 1))
                    surface_rows.append((form, columns[3], "SpaceAfter=No" not in columns[9].split("|")))
                elif "." not in token_id and int(token_id) not in covered:
                    surface_rows.append((form, columns[3], "SpaceAfter=No" not in columns[9].split("|")))
        orthographic, previous = [], None
        for form, pos, space_after in surface_rows:
            if previous is not None and not previous[2] and previous[1] != "PUNCT" and pos != "PUNCT":
                orthographic[-1] += form
            else:
                orthographic.append(form)
            previous = (form, pos, space_after)
        records.append({"id": meta["sent_id"], "text": meta["text"],
                        "gold_surface_forms": [r[0] for r in surface_rows],
                        "gold_surface_upos": [r[1] for r in surface_rows],
                        "gold_orthographic_forms": orthographic})
    if len(records) != 32 or [r["id"] for r in records] != manifest["sentence_ids"]:
        raise ValueError("External sample selection changed")
    return manifest, records


def gold_spans(text, forms):
    """Exact surface alignment only; no normalization or guessing over gaps."""
    cursor, spans = 0, []
    for form in forms:
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1
        if not text.startswith(form, cursor):
            return None
        end = cursor + len(form)
        spans.append((len(text[:cursor].encode()), len(text[:end].encode())))
        cursor = end
    if text[cursor:].strip():
        return None
    return spans


def evaluate():
    manifest, records = cases()
    rows, gold_count, predicted_count, correct_count = [], 0, 0, 0
    ud_count, ud_correct = 0, 0
    kind_eligible, kind_selected, kind_correct = 0, 0, 0
    for case in records:
        request = {"schema": REQUEST_SCHEMA, "text": case["text"], "source_id": "pud_" + case["id"],
                   "scope": "external_ud_pud"}
        report = analyze(request)
        replay = verify(report, expected_request=request)
        exact_source = report["source"]["raw_text"] == case["text"]
        gold = gold_spans(case["text"], case["gold_orthographic_forms"])
        ud_gold = gold_spans(case["text"], case["gold_surface_forms"])
        partition = report["source_partition"]
        predicted = ([(s["span"]["start"], s["span"]["end"]) for s in partition["segments"]
                      if s["kind"] != "spacing"] if partition["status"] == "PARTITIONED" else None)
        match = None
        if gold is not None and predicted is not None:
            gold_count += len(gold)
            predicted_count += len(predicted)
            correct_count += len(set(gold) & set(predicted))
            match = gold == predicted
            if ud_gold is not None:
                ud_count += len(ud_gold)
                ud_correct += len(set(ud_gold) & set(predicted))
        row = {"sentence_id": case["id"], "source_sha256": report["source"]["sha256"],
               "exact_source": exact_source, "replay_valid": replay["valid"],
               "reading_status": report["status"], "review_candidates": len(report["review_candidate_ids"]),
               "retained_alternatives": len(report["alternatives"]),
               "pending_codes": sorted({x["code"] for x in report["pending_obligations"]}),
               "gold_surface_aligned": gold is not None, "partition_status": partition["status"],
               "orthographic_sentence_exact": match,
               "world_support_admitted": any(p["world_evidence_admitted"] for p in report["propositions"])}
        morphology = report["morphology"]["report"]
        kind_rows = []
        if ud_gold is not None and morphology is not None:
            gold_kind = {span: UD_KIND[pos] for span, pos in zip(ud_gold, case["gold_surface_upos"])
                         if pos in UD_KIND}
            kind_eligible += len(gold_kind)
            for occurrence in morphology["occurrences"]:
                axis = occurrence["axes"]["kind"]
                span = (occurrence["span"]["start"], occurrence["span"]["end"])
                if axis["status"] != "LICENSED" or len(axis["candidates"]) != 1:
                    continue
                predicted_kind = axis["candidates"][0]
                expected_kind = gold_kind.get(span)
                exact = predicted_kind == expected_kind if expected_kind is not None else None
                kind_rows.append({"span": list(span), "predicted_kind": predicted_kind,
                                  "reference_kind": expected_kind, "correct": exact})
                if exact is not None:
                    kind_selected += 1
                    kind_correct += int(exact)
        row["selected_kind_assessments"] = kind_rows
        if match is False:
            row["missing_gold_spans"] = [list(s) for s in gold if s not in set(predicted)]
            row["extra_partition_spans"] = [list(s) for s in predicted if s not in set(gold)]
        rows.append(row)
    precision = correct_count / predicted_count if predicted_count else None
    recall = correct_count / gold_count if gold_count else None
    return {
        "schema": "nabt.fde-language-external-audit.v1",
        "runtime_source_sha256": {path: sha256((ROOT / path).read_bytes()).hexdigest() for path in (
            "src/nabt/cognitive_fde/language_analysis.py", "src/nabt/arabic_reader.py",
            "src/nabt/governor_reader.py", "src/nabt/text_morphology.py", "src/nabt/word_reader.py",
            "src/nabt/obligations.py", "tools/evaluate_fde_language.py")},
        "fixture": {"sample_sha256": SAMPLE_SHA256, "upstream_commit": manifest["commit"],
                    "selection": manifest["selection"], "sentences": len(rows), "license": manifest["license"]},
        "summary": {"exact_source_preserved": sum(r["exact_source"] for r in rows),
                    "replay_valid": sum(r["replay_valid"] for r in rows),
                    "reading_proposed": sum(r["reading_status"] == "READING_PROPOSED" for r in rows),
                    "reading_deferred": sum(r["reading_status"] == "DEFER" for r in rows),
                    "review_candidates": sum(r["review_candidates"] for r in rows),
                    "world_evidence_admitted": sum(r["world_support_admitted"] for r in rows)},
        "external_orthography": {"assessed_sentences": sum(r["orthographic_sentence_exact"] is not None for r in rows),
                                 "exact_sentences": sum(r["orthographic_sentence_exact"] is True for r in rows),
                                 "gold_tokens": gold_count, "predicted_tokens": predicted_count,
                                 "exact_span_matches": correct_count, "precision": precision, "recall": recall,
                                 "f1": 2 * correct_count / (gold_count + predicted_count) if gold_count + predicted_count else None},
        "external_ud_surface_units": {"gold_units": ud_count, "partition_units": predicted_count,
                                      "exact_span_matches": ud_correct,
                                      "f1": 2 * ud_correct / (ud_count + predicted_count) if ud_count + predicted_count else None,
                                      "interpretation": "Includes clitic word boundaries that the source partition does not claim to analyze."},
        "external_morphological_kind": {"crosswalk": UD_KIND, "eligible_gold_units": kind_eligible,
                                        "selected_aligned_units": kind_selected, "correct_selected_units": kind_correct,
                                        "selective_accuracy": kind_correct / kind_selected if kind_selected else None,
                                        "coverage": kind_selected / kind_eligible if kind_eligible else None,
                                        "scope": "SINGLETON_LICENSED_NOUN_VERB_PARTICLE_ONLY_ON_EXACT_UD_SPANS"},
        "rows": rows,
        "claim_limits": {"independent_gold_orthography": True, "generated_cases_mixed_into_gold": False,
                         "morphology_accuracy_measured": "LIMITED_SINGLETON_KIND_ONLY", "syntax_accuracy_measured": False,
                         "semantic_accuracy_measured": False, "all_arabic_sufficiency_established": False,
                         "interpretation": "External boundary/orthography audit; deferral is not correct parsing."},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate()
    text = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.output:
        # Preserve the first recorded audit rather than silently replacing it.
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
