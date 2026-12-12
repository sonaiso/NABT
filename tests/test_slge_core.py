import unittest

from nabt.slge_core import ParseError, compile_source, execute, parse, tokenize


class SlgeCoreTests(unittest.TestCase):
    def test_arabic_assignment_compiles_and_executes(self):
        graph = compile_source("عيّن س = اجمع 4 5;")
        self.assertEqual(execute(graph), {"س": 9})

    def test_arabic_branch_selects_one_graph_arm(self):
        source = "إذا أقل 2 3 إذن عيّن س = 7; وإلا عيّن س = 9;"
        self.assertEqual(execute(compile_source(source)), {"س": 7})

    def test_bounded_loop_runs_exactly_its_declared_count(self):
        source = "كرر 3 مرات عيّن س = اجمع 2 3;"
        self.assertEqual(execute(compile_source(source)), {"س": 5})

    def test_source_tokenization_preserves_arabic_identifier(self):
        self.assertEqual(tokenize("تخطى"), [("skip", "تخطى")])
        self.assertEqual(parse("تخطى").op, "skip")

    def test_unknown_characters_and_trailing_tokens_are_rejected(self):
        with self.assertRaises(ParseError):
            compile_source("تخطى@")
        with self.assertRaises(ParseError):
            compile_source("تخطى تخطى")


if __name__ == "__main__":
    unittest.main()
