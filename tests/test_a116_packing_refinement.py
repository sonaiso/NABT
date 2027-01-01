"""Source-binding attacks and finite, independent bit-string packing checks.

These tests do not replace the unbounded-list Lean theorem.  In particular an
accepted expression AST is not proof acceptance, and SOURCE_AST_BOUND only
means that the generated source agrees with the installed Python source.
"""

import ast
from hashlib import sha256
from pathlib import Path
import random
import struct
import tempfile
import unittest
from unittest.mock import patch

from nabt.alphabet import MAX_CELLS
from nabt.codec import pack_cells
from nabt.errors import NabtError
from tools import check_a116_packing_refinement as binding


def independent_bitstring_frame(cells):
    """Concatenate binary digits, not the implementation's buffered recurrence."""
    digits = "".join(format(cell, "07b") for cell in cells)
    digits += "0" * (-len(digits) % 8)
    body = bytes(int(digits[i:i + 8], 2) for i in range(0, len(digits), 8))
    return b"NABT\x01" + struct.pack(">I", len(cells)) + body


class PackingASTBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = binding.SOURCE.read_text(encoding="utf-8")

    def mutate_pack(self, old, new):
        tree = ast.parse(self.source)
        fn = next(node for node in tree.body
                  if isinstance(node, ast.FunctionDef) and node.name == "pack_cells")
        lines = self.source.splitlines(keepends=True)
        prefix = "".join(lines[:fn.lineno - 1])
        body = "".join(lines[fn.lineno - 1:fn.end_lineno])
        suffix = "".join(lines[fn.end_lineno:])
        self.assertEqual(body.count(old), 1, "mutation must identify exactly one site")
        return prefix + body.replace(old, new) + suffix

    def assert_rejected(self, source):
        with self.assertRaises(binding.BindingError):
            binding.extract(source)

    def test_installed_source_is_bound_with_explicit_nonclaims(self):
        result = binding.verify_source_binding()
        self.assertEqual(result["status"], "SOURCE_AST_BOUND")
        self.assertEqual(result["source_sha256"], sha256(self.source.encode()).hexdigest())
        self.assertEqual(result["program"], binding.extract(self.source))
        self.assertEqual(result["theorem"], "Nabt.A116PackingPython.python_payload_refines")
        for field in ("whole_runtime_refinement", "decoder_refinement",
                      "header_builtin_refinement", "external_truth_established"):
            self.assertIs(result[field], False)

    def test_extraction_is_deterministic_but_source_hash_keeps_comments(self):
        changed = self.source + "\n# source provenance changes, AST stays the same\n"
        _, first = binding.generate(self.source)
        _, second = binding.generate(changed)
        self.assertEqual(first["program"], second["program"])
        self.assertEqual(first["ast_sha256"], second["ast_sha256"])
        self.assertNotEqual(first["source_sha256"], second["source_sha256"])

    def test_numeric_change_is_extracted_instead_of_replaced_by_expected_code(self):
        changed = self.mutate_pack("buffer = (buffer << 7) | a",
                                   "buffer = (buffer << 6) | a")
        original = binding.extract(self.source)
        mutated = binding.extract(changed)
        self.assertEqual(mutated["append"], ["bor", ["shl", ["buffer"], ["lit", 6]], ["atom"]])
        self.assertNotEqual(mutated["append"], original["append"])
        generated, metadata = binding.generate(changed)
        self.assertIn("(.lit 6)", generated)
        self.assertEqual(metadata["program"], mutated)

    def test_stale_generated_source_rejects_numeric_source_mutation(self):
        changed = self.mutate_pack("buffer = (buffer << 7) | a",
                                   "buffer = (buffer << 6) | a")
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / "codec.py"
            generated = Path(name) / "Source.lean"
            source.write_text(changed, encoding="utf-8")
            generated.write_text(binding.generate(self.source)[0], encoding="utf-8")
            with patch.object(binding, "SOURCE", source), patch.object(binding, "GENERATED", generated):
                with self.assertRaises(binding.BindingError):
                    binding.verify_source_binding()

    def test_tampered_generated_source_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            generated = Path(name) / "Source.lean"
            generated.write_text(binding.generate(self.source)[0] + "\n-- altered\n", encoding="utf-8")
            with patch.object(binding, "GENERATED", generated):
                with self.assertRaises(binding.BindingError):
                    binding.verify_source_binding()

    def test_control_flow_validation_and_frame_mutations_rejected(self):
        mutations = (
            ("values = validate_cells(cells)", "values = tuple(cells)"),
            ("buffer = 0", "buffer = 1"),
            ("bits = 0", "bits = 1"),
            ("for a in values:", "for a in reversed(values):"),
            ("while bits >= 8:", "while bits > 8:"),
            ("while bits >= 8:", "if bits >= 8:"),
            ("bits += 7", "bits -= 7"),
            ("bits -= 8", "bits += 8"),
            ("buffer &= (1 << bits) - 1", "buffer |= (1 << bits) - 1"),
            ("if bits:", "if not bits:"),
            ("return MAGIC + len(values).to_bytes(4, \"big\") + bytes(body)",
             "return bytes(body)"),
            ("len(values).to_bytes(4, \"big\")", "len(values).to_bytes(4, \"little\")"),
            ("body.append((buffer >> bits) & 255)",
             "body.append((buffer >> bits) & 255)\n            body.append(0)"),
        )
        for old, new in mutations:
            with self.subTest(mutation=(old, new)):
                self.assert_rejected(self.mutate_pack(old, new))

    def test_signature_decorator_and_extra_statement_rejected(self):
        mutations = (
            ("def pack_cells(cells: Iterable[int]) -> bytes:",
             "def pack_cells(cells: Iterable[int] = ()) -> bytes:"),
            ("def pack_cells(cells: Iterable[int]) -> bytes:",
             "@staticmethod\ndef pack_cells(cells: Iterable[int]) -> bytes:"),
            ("body = bytearray()", "body = bytearray()\n    print(values)"),
        )
        for old, new in mutations:
            with self.subTest(mutation=new):
                self.assert_rejected(self.mutate_pack(old, new))

    def test_host_rebinding_and_helper_changes_rejected(self):
        mutations = (
            self.source + "\npack_cells = lambda cells: b'forged'\n",
            self.source + "\nbytearray = list\n",
            self.source + "\nvalidate_cells = tuple\n",
            self.source + "\nglobals()['pack_cells'] = bytes\n",
            self.source.replace('MAGIC = b"NABT\\x01"', 'MAGIC = b"FAKE\\x01"'),
            self.source.replace("from .alphabet import ALPHABET_ID, MAX_CELLS, validate_cell, validate_cells",
                                "from .alphabet import ALPHABET_ID, MAX_CELLS, validate_cell, parse_word as validate_cells"),
        )
        for source in mutations:
            with self.subTest(source_suffix=source[-80:]):
                self.assertNotEqual(source, self.source)
                self.assert_rejected(source)

    def test_missing_duplicate_and_nested_pack_definition_rejected(self):
        self.assert_rejected(self.source.replace("def pack_cells(", "def other_pack_cells("))
        self.assert_rejected(self.source + "\ndef pack_cells(cells):\n    return b''\n")
        self.assert_rejected(self.source + "\ndef replace():\n    global pack_cells\n    pack_cells = bytes\n")

    def test_expression_subset_rejects_python_only_and_wrong_type_literals(self):
        expressions = ("True", "False", "1.0", "'7'", "None", "-1", "4097",
                       "buffer * 128", "buffer // 128", "buffer ^ a", "len(values)",
                       "values", "a if bits else buffer", "buffer.__class__", "[a][0]")
        for expression in expressions:
            with self.subTest(expression=expression):
                self.assert_rejected(self.mutate_pack("buffer = (buffer << 7) | a",
                                                     "buffer = " + expression))

    def test_loop_threshold_rejects_boolean_negative_and_nonliteral(self):
        for threshold in ("True", "-1", "4097", "a", "4 + 4", "8.0"):
            with self.subTest(threshold=threshold):
                self.assert_rejected(self.mutate_pack("while bits >= 8:",
                                                     "while bits >= " + threshold + ":"))

    def test_width_update_and_guard_constants_cannot_change_the_nat_invariant(self):
        for old, new in (("bits += 7", "bits += 6"),
                         ("bits += 7", "bits += 8"),
                         ("bits += 7", "bits += 6 + 1"),
                         ("bits -= 8", "bits -= 7"),
                         ("bits -= 8", "bits -= 9"),
                         ("while bits >= 8:", "while bits >= 0:"),
                         ("while bits >= 8:", "while bits >= 7:")):
            with self.subTest(mutation=new):
                self.assert_rejected(self.mutate_pack(old, new))

    def test_expression_depth_bound_is_fail_closed(self):
        deep = "a"
        for _ in range(20):
            deep = "(" + deep + " + 0)"
        self.assert_rejected(self.mutate_pack("buffer = (buffer << 7) | a", "buffer = " + deep))

    def test_malformed_or_truncated_source_raises_binding_error(self):
        for source in ("def pack_cells(:", "", "def pack_cells(cells):\n    pass\n"):
            with self.subTest(source=source):
                self.assert_rejected(source)

    def test_python_negative_subtraction_cannot_hide_as_lean_nat_zero(self):
        # Nat's (0 - 1) is 0; Python's is -1.  A generated rfl proof must not
        # silently erase this difference in any permitted numeric expression.
        mutations = (
            ("buffer = (buffer << 7) | a", "buffer = ((buffer << 7) | a) + (0 - 1)"),
            ("bits += 7", "bits += 7 + (0 - 1)"),
            ("bits -= 8", "bits -= 8 + (0 - 1)"),
            ("body.append((buffer >> bits) & 255)", "body.append(((buffer >> bits) & 255) + (0 - 1))"),
            ("buffer &= (1 << bits) - 1", "buffer &= ((1 << bits) - 1) + (0 - 1)"),
            ("body.append(buffer << (8 - bits))", "body.append((buffer << (8 - bits)) + (0 - 1))"),
            ("buffer = (buffer << 7) | a", "buffer = (buffer << (7 + (0 - 1))) | a"),
        )
        for old, new in mutations:
            with self.subTest(mutation=new):
                self.assert_rejected(self.mutate_pack(old, new))

    def test_padding_cannot_read_last_python_atom_when_model_sets_atom_zero(self):
        # The source's a survives the for-loop.  The modeled finish deliberately
        # has no last-atom state, so its zero placeholder must not erase a read.
        for expression in ("buffer << ((8 - bits) + a)",
                           "(buffer << (8 - bits)) + a", "a"):
            with self.subTest(expression=expression):
                self.assert_rejected(self.mutate_pack("body.append(buffer << (8 - bits))",
                                                     "body.append(" + expression + ")"))


class PackingIndependentOracleTests(unittest.TestCase):
    def test_hand_calculated_frames_include_empty_and_padding(self):
        self.assertEqual(pack_cells(()), b"NABT\x01\x00\x00\x00\x00")
        self.assertEqual(pack_cells((0,)), b"NABT\x01\x00\x00\x00\x01\x00")
        self.assertEqual(pack_cells((115,)), b"NABT\x01\x00\x00\x00\x01\xe6")
        self.assertEqual(pack_cells((0, 115)), b"NABT\x01\x00\x00\x00\x02\x01\xcc")

    def test_all_116_cells_against_digit_concatenation(self):
        for cell in range(116):
            with self.subTest(cell=cell):
                self.assertEqual(pack_cells((cell,)), independent_bitstring_frame((cell,)))

    def test_all_13456_ordered_pairs_against_digit_concatenation(self):
        count = 0
        for first in range(116):
            for second in range(116):
                cells = (first, second)
                self.assertEqual(pack_cells(cells), independent_bitstring_frame(cells), cells)
                count += 1
        self.assertEqual(count, 13456)

    def test_every_padding_width_and_multibyte_carry_against_independent_oracle(self):
        rng = random.Random(116_7_8)
        for length in range(65):
            for cells in ((0,) * length, (115,) * length,
                          tuple(index % 116 for index in range(length)),
                          tuple(rng.randrange(116) for _ in range(length))):
                self.assertEqual(pack_cells(cells), independent_bitstring_frame(cells), cells)

    def test_runtime_budget_boundary_remains_separate_from_unbounded_list_theorem(self):
        cells = tuple(i % 116 for i in range(MAX_CELLS))
        self.assertEqual(pack_cells(cells), independent_bitstring_frame(cells))
        with self.assertRaises(NabtError) as raised:
            pack_cells(cells + (0,))
        self.assertEqual(raised.exception.code, "RESOURCE_LIMIT")
        self.assertEqual(raised.exception.status, "DEFER")

    def test_framed_count_and_iterator_are_not_inferred_from_payload_bytes(self):
        for cells in ((), (0,), (0, 0), (115, 0, 7, 115), tuple(range(116))):
            self.assertEqual(pack_cells(iter(cells)), independent_bitstring_frame(cells))
        self.assertNotEqual(pack_cells(()), pack_cells((0,)))
        self.assertNotEqual(pack_cells((0,)), pack_cells((0, 0)))

    def test_actual_validation_rejects_boolean_outside_domain_and_nonintegers(self):
        for bad in (True, False, -1, 116, 127, 128, 1.0, "1", None):
            with self.subTest(value=bad):
                with self.assertRaises(NabtError):
                    pack_cells((bad,))
        for bad in ("", b"", bytearray(), None, 1):
            with self.subTest(sequence=bad):
                with self.assertRaises(NabtError):
                    pack_cells(bad)


if __name__ == "__main__":
    unittest.main()
