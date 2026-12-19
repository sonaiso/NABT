"""Proof bridges are checked on actual bytes, occurrence order and negative cases."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from integrations.graded_count import lexical_audit as audit
from integrations.graded_count.verify import compare_octets
from tools.grammar_catalog import graded_arabic, graded_bytes as codec


class LexicalFoldTests(unittest.TestCase):
    def test_octets_and_concatenation(self):
        def reference(raw):
            return int.from_bytes(raw, "big") + (256 ** len(raw)-1) // 255
        probes = [b"", b"\0\xff\0\xff"] + [w.encode() for w in
                  ("يد", "يَدٌ", "كَتَبَ", "مَدَّ", "مَدَّ", "أُولَئِكَ")]
        groups = [[bytes([a]) for a in range(256)]]
        groups.extend([bytes([a, b]) for b in range(256)] for a in range(256))
        groups.append(probes)
        lines = [json.dumps(list(map(reference, group))) for group in groups]
        self.assertEqual(compare_octets(lines)["pairs"], 65536)
        self.assertNotEqual(reference(probes[-2]), reference(probes[-3]))
        for word in probes:
            for i in range(len(word)+1):
                self.assertEqual(codec.encode(word), 256 ** (len(word)-i) *
                                 codec.encode(word[:i]) + codec.encode(word[i:]))
        with self.assertRaises(ValueError):
            compare_octets(lines[:-1]+["[1]"])
        for n in (True, -1, 1.0, None):
            with self.assertRaises(ValueError):
                codec.decode(n)

    def test_interning_is_minimal_stable_and_restores_every_occurrence(self):
        raw = "\ufeffيَدٌ، يَدٌ! A \r\n دَمٌ   يد\tمَدَّ مَدَّ𐀀".encode()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            c = audit.Census(folder)
            first = c.add("first", raw)
            self.assertEqual((first["types"], first["occurrences"]), (5, 6))
            ids = c.index.copy()
            c.add("second", "يد ثم كَتَبَ".encode())
            self.assertTrue(ids.items() <= c.index.items())
            frozen = c.report()
            self.assertEqual((frozen["types"], frozen["occurrences"]), (7, 9))
            self.assertFalse(frozen["semantic_license"])
            ledger = (folder/"types.tsv").read_bytes().splitlines(keepends=True)
            self.assertEqual(audit.digest(b"".join(ledger[1:])), frozen["codebook_data_sha256"])
            records = list(audit.RECORD.iter_unpack((folder/"first.idx").read_bytes()))
            self.assertEqual([i for i, _, _ in records], [0, 0, 1, 2, 3, 4])
            for i, lo, hi in records:
                number = int(ledger[i+1].split(b"\t")[2], 16)
                self.assertEqual(codec.decode(number), raw[lo:hi])
            with self.assertRaises(ValueError):
                c.add("another_name", raw)
            with self.assertRaises(ValueError):
                c.add("first", b"changed")
            c.index["يد".encode()] = 0
            with self.assertRaises(ValueError):
                c.report()

    def test_independent_occurrence_scan(self):
        from integrations.graded_count.check_ledger import independent_runs
        for raw in ("", "ْ َ", "abc<input>الْبَيْتُ</input>ج", "  شّ..شَّ  ..مً", "ب𐀀ك\nدم"):
            b = raw.encode()
            self.assertEqual(list(independent_runs(b)), [(i, j) for i, j, _ in audit.spans(b)])

    def test_separators_and_invalid_bytes(self):
        self.assertEqual(list(audit.spans(b" \n#\t")), [])
        with self.assertRaises(UnicodeDecodeError):
            list(audit.spans(b"\xff"))
        c = audit.Census()
        self.assertEqual(c.add("gaps", b"\r\n")["types"], 0)
        with self.assertRaises(ValueError):
            c.add("../forged", b"data")

    def test_surface_does_not_inherit_a_license_from_a_mask(self):
        r = graded_arabic.execute({"mode": "wasl", "text": "كتب"})
        self.assertEqual(r["literal_marks"]["counts"],
                         {"ibtida": "48", "wasl": "45", "fasl": "45", "waqf": "48"})
        self.assertFalse(r["root_licensed"] or r["literal_marks"]["reading_selected"])
        self.assertEqual(codec.decode(int(r["source_identity"]["decimal"])), "كتب".encode())
        self.assertEqual(r["status"], "DEFER")
        for token in ("فَاكْتُبُوهُ", "نَجْشٌ", "أُولَئِكَ", "كَتَبَ", "كُتِبَ", "مَدَّ"):
            for mode in audit.MODES:
                r = graded_arabic.execute({"text": token, "mode": mode})
                self.assertEqual(r["four_modes"][mode]["primary"]["status"], r["status"])
                self.assertEqual(json.loads(json.dumps(r)), r)
                self.assertFalse(r["neural_selection_permitted"])

    def test_exact_and_conditional_inverse_and_source_conflict(self):
        from nabt import derivation
        from integrations.graded_count import partialmatch as match
        groups = match.compile_patterns(derivation.pattern_catalog()["patterns"])
        for token in ("كتب", "كَتَبَ", "كُتِبَ", "أحمد", "نَجْشٌ", "يَنْتَبِتَ"):
            candidates = list(match.candidates(token, groups))
            self.assertTrue(candidates)
            self.assertEqual(len(candidates), len({(p["id"], r) for p, r, *_ in candidates}))
            for p, root, profile, endings, _ in candidates:
                for ending in endings:
                    raw = derivation._fill(p, root) + ending
                    self.assertTrue(match.replay(token, raw, profile))
        self.assertTrue(match.replay("كَتب", "كَتَبَ", "LITERAL"))
        self.assertFalse(match.replay("كُتِبَ", "كَتَبَ", "LITERAL"))
        self.assertFalse(match.replay("كَتْب", "كَتَبَ", "LITERAL"))
        self.assertFalse(match.replay("مَدَّ", "مَدَّ", "LITERAL"))
        self.assertTrue(match.replay("أَحْمَدُ", "ءَحْمَدُ", "HAMZA_SEAT"))
        self.assertFalse(match.replay("أَحْمَدُ", "إَحْمَدُ", "HAMZA_SEAT"))

    def test_crossjoin_under_domain_restriction(self):
        from nabt import derivation
        from integrations.graded_count import crossjoin
        patterns = derivation.pattern_catalog()["patterns"]
        keys = ["بَتَتَ", "بُتِتَ", "بَتَت", "بتت"]
        table = {k.encode(): b"" for k in keys}
        # Exercise only an unrestricted domain. The expected input count
        # remains the complete Cartesian power of the reduced alphabet.
        domain = {"patterns": [next(p for p in patterns if p["id"] == "past.I.a")],
                  "radicals": "بت"}
        pairs, tuples, hits = crossjoin._join(table, domain)
        self.assertEqual((pairs, tuples, hits), (8, 16, 2))
        self.assertEqual({k.decode() for k, v in table.items() if v}, {"بَتَتَ", "بَتَت"})
