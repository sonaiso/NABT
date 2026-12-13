import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules import CompositionError, Module, compose, compose_all

SCOPE = ("education", "pilot", "actual", "v0.3")


class AlgebraicModuleCompositionTests(unittest.TestCase):
    def test_typed_same_scope_modules_compose(self):
        source = Module("decode", "1", {"raw": "Bytes"}, "Text", SCOPE)
        parse = Module("parse", "1", {"input": "Text"}, "AST", SCOPE)
        result = compose(parse, source)
        self.assertEqual(result.inputs, {"raw": "Bytes"})
        self.assertEqual(result.output, "AST")
        self.assertEqual(result.children, ("decode", "parse"))
        self.assertEqual(result.proof_status, "TESTED")

    def test_type_mismatch_is_rejected(self):
        left = Module("source", "1", {"x": "Int"}, "Int", SCOPE)
        right = Module("text-op", "1", {"input": "Text"}, "Text", SCOPE)
        with self.assertRaises(CompositionError):
            compose(right, left)

    def test_scope_mismatch_is_rejected(self):
        left = Module("left", "1", {"x": "Int"}, "Int", SCOPE)
        right = Module("right", "1", {"input": "Int"}, "Bool", ("other",))
        with self.assertRaises(CompositionError):
            compose(right, left)

    def test_effect_requires_grant(self):
        read = Module("read", "1", {"request": "Query"}, "Record", SCOPE,
                      frozenset({"READ"}))
        transform = Module("transform", "1", {"input": "Record"}, "Claim", SCOPE)
        with self.assertRaises(CompositionError):
            compose(transform, read)
        result = compose(transform, read, granted_effects=frozenset({"READ"}))
        self.assertEqual(result.effects, frozenset({"READ"}))

    def test_recursive_sequence_composes_associatively_in_signature(self):
        a = Module("a", "1", {"x": "Int"}, "Int", SCOPE)
        b = Module("b", "1", {"input": "Int"}, "Int", SCOPE)
        c = Module("c", "1", {"input": "Int"}, "Bool", SCOPE)
        left = compose(c, compose(b, a))
        flat = compose_all((a, b, c))
        self.assertEqual((left.inputs, left.output, left.scope, left.effects),
                         (flat.inputs, flat.output, flat.scope, flat.effects))


if __name__ == "__main__":
    unittest.main()
