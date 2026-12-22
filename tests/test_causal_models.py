"""Independent checks for the synthetic intervention probes."""
from itertools import product
import json
from unittest import TestCase

from tools.grammar_catalog.causal_models import Equation, SCENARIOS, probe, risks, solve


class CausalModelTests(TestCase):
    def test_replay_and_limits(self):
        self.assertEqual(len(set(SCENARIOS)), 9)
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                r = probe(scenario)
                self.assertEqual(json.loads(json.dumps(r)), probe(scenario))
                self.assertEqual(r["authority"], "NONE")
                self.assertIsNone(r["world_truth"])
                self.assertIsNone(r["responsibility"])
                self.assertEqual(r["factual"]["Y"] != r["counterfactual"]["Y"], r["but_for"])
                self.assertEqual(r["intervention"], {"A": not r["factual"]["A"]})
                r["factual"].clear()
                self.assertIn("Y", probe(scenario)["factual"])

    def test_regular_sequence_underdetermines_mechanism(self):
        direct, conf = probe("direct"), probe("confounding")
        self.assertEqual(direct["factual"], conf["factual"])
        for result in (direct, conf):
            self.assertEqual(result["risks"]["given_A0"], "0")
            self.assertEqual(result["risks"]["given_A1"], "1")
        self.assertTrue(direct["but_for"])
        self.assertFalse(conf["but_for"])
        self.assertEqual(direct["risks"]["risk_difference"], "1")
        self.assertEqual(conf["risks"]["risk_difference"], "0")
        self.assertEqual(conf["risks"]["do_A0"], "1/2")
        self.assertEqual(conf["active_paths"], [["U", "Y"]])

    def test_alternative_sufficiency_and_preemption(self):
        simultaneous, prior = probe("overdetermination"), probe("preemption")
        self.assertEqual(simultaneous["active_paths"], [["A", "H1", "Y"], ["B", "H2", "Y"]])
        self.assertEqual(prior["active_paths"], [["A", "H1", "Y"]])
        self.assertFalse(prior["factual"]["H2"])
        self.assertTrue(simultaneous["factual"]["H2"])
        for r in simultaneous, prior:
            self.assertTrue(r["factual"]["Y"])
            self.assertFalse(r["but_for"])
            self.assertTrue(r["counterfactual"]["H2"])
            self.assertEqual(r["counterfactual_paths"], [["B", "H2", "Y"]])
            self.assertTrue(r["controlled_worlds"]["B=0"]["Y"])
            self.assertFalse(r["controlled_worlds"]["A=0,B=0"]["Y"])

    def test_joint_necessity(self):
        r = probe("joint")
        self.assertTrue(r["factual"]["Y"])
        self.assertFalse(r["counterfactual"]["Y"])
        self.assertFalse(r["controlled_worlds"]["B=0"]["Y"])

    def test_intermediate_and_suppression(self):
        med = probe("mediation")
        self.assertEqual(med["active_paths"], [["A", "M", "Y"]])
        self.assertFalse(med["controlled_worlds"]["M=0"]["Y"])
        cut = probe("interruption")
        self.assertTrue(cut["factual"]["M"])
        self.assertFalse(cut["factual"]["Y"])
        self.assertTrue(cut["controlled_worlds"]["Stop=0"]["Y"])
        self.assertFalse(cut["but_for"])

    def test_explicit_omission_and_condition(self):
        r = probe("omission")
        self.assertFalse(r["factual"]["A"])
        self.assertTrue(r["factual"]["Absent"])
        self.assertTrue(r["factual"]["Y"])
        self.assertFalse(r["counterfactual"]["Y"])
        eq = tuple(Equation(e["name"], e["time"], e["op"], tuple(e["parents"]))
                   for e in r["equations"])
        self.assertFalse(solve(eq, {"A": False, "Hazard": False})["Y"])
        with self.assertRaises(ValueError):
            solve(eq, {"Hazard": True})

    def test_population_and_individual(self):
        r = probe("probability")
        self.assertEqual(r["risks"]["risk_difference"], "1/4")
        self.assertFalse(r["but_for"])
        self.assertFalse(r["factual"]["Y"])
        self.assertTrue(r["controlled_worlds"]["B=1"]["Y"])

    def test_no_observation_is_not_zero_probability(self):
        graph = (Equation("A", 0), Equation("Y", 1, "copy", ("A",)))
        self.assertEqual(risks(graph, (({"A": True}, 8),)),
                         dict(given_A0=None, given_A1="1", do_A0="0", do_A1="1",
                              risk_difference="1"))
        for mass in [0, -1, True, "3", 0.5]:
            with self.assertRaises(ValueError):
                risks(graph, (({"A": False}, mass),))

    def test_truth_tables_and_recomputation(self):
        for op, outcomes in (("and", "0001"), ("or", "0111"), ("unless", "0010")):
            eq = (Equation("A", 0), Equation("B", 1), Equation("Y", 2, op, ("A", "B")))
            for (a, b), out in zip(product((False, True), repeat=2), outcomes):
                env = {"A": a, "B": b}
                self.assertEqual(solve(eq, env)["Y"], out == "1")
                self.assertEqual(solve(eq, env, {"Y": out == "0"})["Y"], out == "0")
                self.assertEqual(env, {"A": a, "B": b})

    def test_reject_ambiguous_or_invalid_inputs(self):
        a = Equation("A", 1)
        for scenario in ["", "automatic", True, None, {}]:
            with self.assertRaises(ValueError):
                probe(scenario)
        for eq in [(a, a), (Equation("A", True),), (Equation("A", -1),),
                   (a, Equation("Y", 1, "copy", ("A",))),
                   (a, Equation("Y", 0, "copy", ("A",))),
                   (a, Equation("Y", 2, "copy", ("Y",))),
                   (a, Equation("Y", 2, "copy", ("B",))),
                   (a, Equation("Y", 2, "and", ("A", "A"))),
                   (a, Equation("Y", 2, "and", ("A",))),
                   (a, Equation("Y", 2, "external", ("A",)))]:
            with self.assertRaises(ValueError):
                solve(eq, {"A": True})
        for env, action in [({}, {}), ({"A": True, "B": False}, {}), ({"A": 1}, {}),
                            ({"A": False}, {"A": 1}), ({"A": False}, {"Y": True})]:
            with self.assertRaises(ValueError):
                solve((a,), env, action)
