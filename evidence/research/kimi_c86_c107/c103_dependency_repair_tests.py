import unittest
from training import governed_loop as g

def ready():
    return g.Evidence(**{k:True for k in g.Evidence.__dataclass_fields__ if k!="counterexamples"})
def proposal(name,deps=(),payload=None):
    return g.Proposal(name,payload or name,.99,ready(),deps)

class TestC103Repair(unittest.TestCase):
    def test_dangling(self):
        c=g.GovernedCore()
        self.assertFalse(c.promote(proposal("a",("missing",)))["promoted"])
        self.assertEqual(c.version,0)
    def test_self(self):
        c=g.GovernedCore()
        self.assertFalse(c.promote(proposal("a",("a",)))["promoted"])
    def test_challenged_dependency(self):
        c=g.GovernedCore(); c.promote(proposal("a"))
        c.reassess("a",contradiction_certificate=True)
        r=g.run_bidirectional_loop(c,proposal("b",("a",)))
        self.assertEqual(r["decision"],"request_knowledge")
        self.assertFalse(r["feedback"]["accepted_as_governing"])
        self.assertEqual(r["requests"][0]["node_id"],"a")
    def test_suspension_transitive(self):
        c=g.GovernedCore()
        for x in [proposal("a"),proposal("b",("a",)),proposal("c",("b",))]:
            self.assertTrue(c.promote(x)["promoted"])
        r=c.reassess("a",contradiction_certificate=True)
        self.assertEqual(r["suspended"],["b","c"])
        self.assertEqual(c.active_entries(),{})
        self.assertEqual(c.promote(proposal("b",("a",)))["decision"],"request_knowledge")
    def test_identity_includes_dependencies(self):
        c=g.GovernedCore();c.promote(proposal("a"));c.promote(proposal("b",("a",)))
        with self.assertRaises(ValueError): c.promote(proposal("b"))
    def test_valid_predecessors(self):
        c=g.GovernedCore();self.assertTrue(c.promote(proposal("a"))["promoted"])
        self.assertTrue(c.promote(proposal("b",("a",)))["promoted"])
        self.assertTrue(c.promote(proposal("b",("a",)))["already_present"])
if __name__=="__main__": unittest.main()
