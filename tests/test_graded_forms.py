"""Exhaustive identity streaming plus independent checks of role attribution."""
from collections import Counter
from itertools import islice
import json
import unittest
from unittest.mock import patch

from nabt.alphabet import parse_word, render_word
from nabt.codec import decode_number
from tests import oracle
from tools.grammar_catalog import graded_forms as forms


class GradedFormsTests(unittest.TestCase):
    def test_stream_all_waqf_fibers_with_no_repeated_identity(self):
        report = forms.inventory()
        source = forms.graded_roles.inventory(include_rows=True)["rows"]
        used = set()
        expected = {"CV": 84, "CVV": 84, "CVC": 2296, "CVVC": 2352,
                    "CVCC": 64288, "CVVCC": 65856, "CV+CV": 84**2, "CV+CV+CV": 84**3}
        self.assertEqual(set(forms.FAMILIES), set(expected))
        for family, total in expected.items():
            previous = seen = witnessed = 0
            roles = Counter()
            rows = Counter()
            for row in forms.iter_forms(family):
                number = int(row["number"])
                if number <= previous or row["family_index"] != seen:
                    self.fail(f"Non-increasing identity or skipped index at {family} {seen}")
                previous = number
                seen += 1
                linked = row["candidates"]
                if linked or seen in (1, total) or seen % 4096 == 0:
                    cells = tuple(row["cells"])
                    self.assertEqual(cells, decode_number(number))
                    accepted, _, weight = oracle.run(cells, "waqf")
                    self.assertTrue(accepted)
                    self.assertEqual(weight, family.count("C"))
                    self.assertEqual(json.loads(json.dumps(row, allow_nan=False)), row)
                    self.assertEqual(row["authority"], "NONE")
                    self.assertFalse(row["role_licensed"])
                if linked:
                    witnessed += 1
                    roles.update({c["role"] for c in linked})
                    for c in linked:
                        self.assertNotIn(c["row"], used)
                        used.add(c["row"])
                        rows[c["role"]] += 1
                        original = source[c["row"]]
                        for field in ("template", "witness", "requirements", "role"):
                            self.assertEqual(c[field], original[field])
            summary = report["families"][family]
            self.assertEqual((seen, summary["forms"]), (total, total))
            self.assertEqual((summary["witnessed_forms"], summary["unwitnessed_forms"]),
                             (witnessed, total - witnessed))
            self.assertEqual(roles, summary["role_counts"])
            self.assertEqual(rows, summary["rows_by_role"])
            self.assertEqual(sum(rows.values()), summary["witness_rows"])
        self.assertEqual(len(used) + sum(report["excluded_rows"].values()), len(source))

    def test_exact_projection_and_author_guides_remain_distinct(self):
        first = {render_word(r["cells"]): r for r in forms.iter_forms("CV")}
        long = {render_word(r["cells"]): r for r in forms.iter_forms("CVV")}
        linked = first["وَ"]["candidates"]
        self.assertTrue(all(c["coding"] == "STRICT_A116" for c in linked))
        self.assertTrue({"oath", "conjunction"} <= {c["role"] for c in linked})
        self.assertGreater(len(linked), len({c["role"] for c in linked}))
        linked = long["مَاْ"]["candidates"]
        self.assertTrue({"masdariyya", "interrogative"} <= {c["role"] for c in linked})
        self.assertTrue(all(c["a116_guide"] == "مَاْ" and c["template"] == "مَا" for c in linked))
        self.assertTrue(all("NATIVE_REPLAY" in c["projection_pending"] for c in linked))
        self.assertTrue(any(c["coding"] == "AUTHORED_MADDA_PROJECTION"
                            for c in long["ءَاْ"]["candidates"]))
        self.assertEqual(first["بَ"]["cells"], list(parse_word("بَ")))

    def test_wasl_and_empty_families(self):
        report = forms.inventory("wasl")
        self.assertEqual(report["authority"], "NONE")
        self.assertFalse(report["complete_arabic"])
        for family in ("CVCC", "CVVCC"):
            self.assertEqual(report["families"][family]["forms"], 0)
            self.assertEqual(list(forms.iter_forms(family, "wasl")), [])
        self.assertEqual(sum(r["forms"] for r in report["families"].values()), 604576)

    def test_lazy_projection_once_per_template_and_no_partial_completion(self):
        data = forms.graded_roles.inventory(include_rows=True)
        owner = forms.graded_surface.project
        with patch.object(forms.graded_surface, "project", wraps=owner) as spy:
            stream = forms.iter_forms("CV+CV+CV")
            self.assertEqual(spy.call_count, 0)
            first = list(islice(stream, 3))
            self.assertEqual([x["family_index"] for x in first], [0, 1, 2])
            spelling = [c.args[0] for c in spy.call_args_list]
            self.assertEqual(len(spelling), len(set(spelling)))
            self.assertLess(len(spelling), len(data["rows"]))
        with patch.object(forms.graded_roles, "inventory", return_value={"rows": [
                {"row": 0, "template": "ب", "role": "missing_mark"}]}):
            report = forms.inventory()
            self.assertEqual(report["excluded_rows"], {"MISSING_VOCALIZATION": 1})
            self.assertFalse(any(r["witnessed_forms"] for r in report["families"].values()))
        for family, mode in (("CCVV", "wasl"), ("CV", "other"), (True, "waqf")):
            with self.assertRaises(ValueError):
                next(forms.iter_forms(family, mode))

    def test_all_marked_short_addresses_include_unlicensed_combinations(self):
        data = forms.short_inventory()
        self.assertEqual(data["marked_addresses"], 116 + 116**2)
        self.assertEqual(data["carrier_keys"], 29 + 29**2)
        self.assertEqual(data["matched_headings"], 468)
        self.assertFalse(data["root_license"] or data["role_license"])
        for mode, counts in data["modes"].items():
            self.assertEqual(counts["1c"]["BLOCKED"]["raw"], 32)
            self.assertEqual(counts["2c"]["BLOCKED"]["raw"], 4020)
            self.assertEqual(sum(x["heading_candidate"] for x in counts["2c"].values()), 468 * 16)
            self.assertEqual(counts["2c"]["CVC"]["role_candidate"], 26)
            self.assertEqual(counts["2c"]["CVC"]["both"], 21)
            self.assertEqual(counts["2c"]["CV+CV"]["raw"], 7056)
