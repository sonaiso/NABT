"""Independent checks of the grading boundary and pinned evidence owners."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import unittest
from unittest.mock import patch

from nabt import alphabet, derivation
from tools.grammar_catalog import graded_morphology as gm


class GradedMorphologyTests(unittest.TestCase):
    def test_carriers_and_radicals_are_different_spaces(self):
        spaces = gm.finite_spaces()
        self.assertEqual(list(spaces), ["1c", "2c", "3c", "4c", "5c"])
        for n, row in enumerate(spaces.values(), 1):
            self.assertEqual(row["marks_per_carrier_string"], 4 ** n)
            self.assertEqual(row["raw_marked_strings"], 116 ** n)
            for field, letters, weak in (("carrier_strings", alphabet.CARRIERS, "اوي"),
                                         ("radical_strings", derivation.RADICALS, "وي")):
                partition = row[field]
                self.assertEqual(partition["total"], len(letters) ** n)
                self.assertEqual(sum(partition["disjoint"].values()), partition["total"])
                if n <= 3:
                    labels = {(True, True): "both", (True, False): "weak_only",
                              (False, True): "equal_final_pair_only", (False, False): "neither"}
                    brute = Counter(labels[any(c in weak for c in s), n > 1 and s[-1] == s[-2]]
                                    for s in product(letters, repeat=n))
                    self.assertEqual(Counter(partition["disjoint"]), brute)
        self.assertEqual(spaces["2c"]["raw_marked_strings"], 13456)
        self.assertEqual(spaces["5c"]["carrier_strings"]["total"], 20511149)

    def test_pinned_denominators_are_not_semantic_coverage(self):
        report = gm.inventory()
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(set(report["source_status"].values()), {"AVAILABLE"})
        data = report["evidence"]
        maq = data["maqayis"]
        self.assertTrue(maq["source_bytes_partitioned"])
        self.assertEqual(maq["heading_blocks"], 5605)
        self.assertEqual(maq["heading_status_counts"],
                         {"ROOT_HEADER_CANDIDATE": 4619, "REVIEW_REQUIRED": 328, "SECTION_HEADER": 658})
        keys = maq["candidate_spellings"]
        self.assertEqual(keys["distinct"], 4618)
        self.assertEqual(keys["by_length"], {"2": 468, "3": 4119, "4": 31})
        self.assertEqual(keys["outside_radical_alphabet"], 492)
        lexicon = data["mukhtar_lane"]
        self.assertEqual(lexicon["seat_folded_keys"]["distinct"], 3705)
        self.assertEqual(lexicon["root_family_pairs"], 1626)
        self.assertEqual(sum(lexicon["witness_rows_by_source"].values()), 1667)
        self.assertEqual(data["exact_common_radical_keys"], 2509)
        self.assertEqual(data["authored_senses"], {"lisan": 12, "maqayis": 5})
        self.assertEqual(data["cell_recipes"], {"masks": 5569, "rows": 13757})
        self.assertEqual(sum(data["concept_rows_by_category"].values()), 80)
        self.assertEqual(data["definition_rows"], 22)
        self.assertEqual(data["lineage_rows"], 10)
        self.assertFalse(report["all_roots_enumerated"])
        self.assertFalse(report["all_senses_enumerated"])
        self.assertFalse(report["semantic_license"])

    def test_installed_templates_and_nominal_domains(self):
        report = gm.inventory()
        groups = report["formal_templates"]
        self.assertEqual({k: sum(map(len, v.values())) for k, v in groups.items()},
                         {"nominal": 29, "past": 20, "imperative": 11, "imperfect": 11})
        ids = [i for families in groups.values() for group in families.values() for i in group]
        self.assertCountEqual(ids, [r["id"] for r in derivation.pattern_catalog()["patterns"]])
        laws = report["conditional_nominal_laws"]
        self.assertEqual(laws["cardinals"], [*range(1, 100), 100, 1000])
        self.assertEqual(laws["numeral_rows"], 202)
        self.assertIn("iMamnu", laws["inflection_classes"])

    def test_generator_counts_preserve_domain_and_origin(self):
        domains = gm.inventory()["generator_domains"]
        self.assertEqual(len(domains), 3)
        for row in domains:
            size = 28 ** row["arity"]
            if row["root_domain"] == "sound_triliteral_distinct":
                # No waw, yaa or hamza. Only positions two and three must differ.
                size = 25 * 25 * 24
            self.assertEqual(row["admissible_strings"], size)
            count = sum(row["template_count_by_origin"].values())
            self.assertEqual(row["formal_input_pairs"], count * size)
            self.assertLessEqual(max(row["eligible_keys_by_source"].values()), size)
        self.assertEqual(sum(r["template_count_by_origin"].get("LEAN_TEMPLATE", 0)
                             for r in domains), 31)

    def test_short_headings_and_duplicate_blocks_do_not_license_roots(self):
        raw = (gm.matrix.ROOT / gm.lexical_testimony.SOURCES["maqayis"][2]).read_bytes()
        for surface, count in (("يَدٌ", 1), ("دَمٌ", 1), ("كَتُو", 2)):
            result = gm.observe(surface)
            lookup = result["written_lookup"]
            self.assertEqual(len(lookup["maqayis_blocks"]), count)
            for block in lookup["maqayis_blocks"]:
                start, end = block["start_byte"], block["end_byte"]
                self.assertEqual(sha256(raw[start:end]).hexdigest(), block["block_sha256"])
                self.assertEqual(block["heading"], lookup["key"])
            if count == 1:
                self.assertFalse(result["root_candidates"])
            self.assertFalse(result["root_licensed"])

    def test_ambiguous_shapes_and_retained_senses_remain_separate(self):
        result = gm.observe("كَتَبَ")
        self.assertEqual({r["pattern_id"] for r in result["pattern_matches"]},
                         {"past.I.a", "grammar.masdar.bare.fa3al", "grammar.sifa.fa3al"})
        self.assertEqual([r["root"] for r in result["root_candidates"]], ["كتب"])
        self.assertEqual(len(result["masdar_families"]), 1)
        family = result["masdar_families"][0]
        self.assertEqual(len(family["lexical_witnesses"]), 2)
        for witness in family["lexical_witnesses"]:
            start, end = witness["utf8_span"]
            span = (gm.matrix.ROOT / witness["source"]).read_bytes()[start:end].decode()
            if "quote" in witness:
                self.assertEqual(span, witness["quote"])
            else:
                self.assertIn(witness["lemma"], span)
        self.assertEqual(len(gm.observe("فَهِمَ")["root_candidates"][0]["retained_sense_ids"]), 3)
        self.assertFalse(result["semantic_license"])
        self.assertEqual(result, json.loads(json.dumps(result)))
        family["lexical_witnesses"][0].clear()
        self.assertTrue(gm.observe("كَتَبَ")["masdar_families"][0]["lexical_witnesses"][0])

    def test_weak_geminate_quadriliteral_and_voice(self):
        for surface, roots in (("قَالَ", {"قول", "قيل"}), ("رَمَى", {"رمو", "رمي"}),
                               ("مَدَّ", {"مدد"}), ("دَحْرَجَ", {"دحرج"})):
            result = gm.observe(surface)
            self.assertEqual({r["root"] for r in result["root_candidates"]}, roots)
            self.assertTrue(result["cell_recipes"])
            self.assertTrue(all(r["rebuilt_cells"] == gm.verb_reading.as_cells(surface)
                                for r in result["cell_recipes"]))
            if surface == "مَدَّ":
                self.assertTrue(result["root_candidates"][0]["weak_profile"]["geminated"])
            if surface == "قَالَ":
                self.assertTrue(all(r["weak_profile"]["class"] == "ajwaf"
                                    for r in result["root_candidates"]))
        for surface, aspect, voice in (("كُتِبَ", "past", "passive"),
                                       ("يَكْتُبُ", "imperfect", "active"),
                                       ("اُكْتُبْ", "imperative", "active")):
            result = gm.observe(surface)
            readings = {(r["aspect"], r["voice"]) for r in result["cell_recipes"]}
            readings.update((r["form"], r["voice"]) for r in result["pattern_matches"])
            self.assertIn((aspect, voice), readings)

    def test_nouns_and_matrix_are_surface_conditional(self):
        for text, pattern in (("كَاتِبٌ", "nominal.faail"), ("مَكْتُوبٌ", "nominal.mafool")):
            result = gm.observe(text)
            self.assertIn(pattern, [r["pattern_id"] for r in result["pattern_matches"]])
            self.assertFalse(result["masdar_families"])
        self.assertEqual([r["category"] for r in gm.observe("مَوْعِد")["matrix_rows"]],
                         ["اسم زمان", "اسم مكان"])
        self.assertEqual(gm.observe("مَوْعِدٌ")["matrix_rows"], [])
        self.assertEqual(gm.observe("سَفَرْجَل")["matrix_rows"][0]["category"], "اسم خماسي مجرد")
        self.assertEqual([r["id"] for r in gm.observe("زَرْع")["matrix_rows"]
                          if r["definition_references"]], ["ق010", "ق022"])
        self.assertTrue(gm.observe("نَبَات")["matrix_rows"][0]["lineage_examples"])

    def test_source_withdrawal_or_hash_failure_cannot_reuse_cached_evidence(self):
        gm.observe("كَتَبَ")
        with patch.object(gm.verb_sources, "LANE", gm.verb_sources.DICTIONARY), \
             patch.object(gm.verb_reading, "RULES", "missing-rules.gz"):
            result = gm.observe("كَتَبَ")
            self.assertEqual(result["source_status"]["mukhtar_lane"], "REJECTED")
            self.assertEqual(result["source_status"]["verb_rules"], "UNAVAILABLE")
            self.assertIsNone(result["cell_recipes"])
            self.assertIsNone(result["masdar_families"])
            self.assertTrue(result["pattern_matches"])
            self.assertNotIn("cell_recipes", gm.inventory()["evidence"])
            self.assertFalse(result["semantic_license"])

    def test_caller_cannot_supply_roots_or_compound_inputs(self):
        for text in ("", None, True, {"root": "كتب"}, "كَتَبَ زَيْدٌ", "كَتَبَ،"):
            with self.assertRaises(ValueError):
                gm.observe(text)
