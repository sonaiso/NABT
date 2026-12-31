"""Independent finite oracles for the FDE extension, not natural-language tests."""
from __future__ import annotations

from dataclasses import replace
from copy import deepcopy
from itertools import combinations, product
import unittest

from nabt.cognitive_fde.core import (
    Atom, EvidenceRef, Ledger, Need, Node, Rejected, ResourceLimit, ReviewPolicy,
    Rule, Stage,
)
from tests.fde_legacy_fixture import fixture as legacy_fixture
from nabt.cognitive_fde.fde import (
    And, FDEEngine, FDERule, FDEValue, Not, Or, Ref,
)

SCOPE = "test:fde:unit-1"
SOURCE = "test:observations"
LAWS = "test:rules"
REVIEWER = "test:reviewer"
VALUES = (frozenset(), frozenset({"t"}), frozenset({"f"}), frozenset({"t", "f"}))


def node(name, stage=Stage.INPUT, positive=True, scope=SCOPE):
    return Node(stage, Atom(name, ("subject-1",), positive), scope)


def oracle_not(a):
    return frozenset(x for x, y in (("t", "f"), ("f", "t")) if y in a)


def oracle_and(a, b):
    answer = set()
    if "t" in a and "t" in b:
        answer.add("t")
    if "f" in a or "f" in b:
        answer.add("f")
    return frozenset(answer)


def oracle_or(a, b):
    answer = set()
    if "t" in a or "t" in b:
        answer.add("t")
    if "f" in a and "f" in b:
        answer.add("f")
    return frozenset(answer)


def as_set(value):
    return frozenset(x for x, yes in (("t", value.t), ("f", value.f)) if yes)


def new_ledger():
    return Ledger(ReviewPolicy(frozenset({
        (SOURCE, "FACT", REVIEWER, SCOPE),
        (LAWS, "RULE", REVIEWER, SCOPE),
    })))


def add_fact(ledger, fact, witness=None, approved=True):
    witness = witness or (fact.atom.predicate + ("+" if fact.atom.positive else "-"))
    ref = ledger.submit(witness, kind="FACT", scope=fact.scope, source=SOURCE,
                        source_revision=1, node=fact)
    if approved:
        ledger.approve(ref.id, REVIEWER, ref.revision)
    return ref


def add_license(ledger, rule, approved=True):
    ref = ledger.submit(rule.witness_id, kind="RULE", scope=rule.output.scope,
                        source=LAWS, source_revision=1, rule_commitment=rule.commitment)
    if approved:
        ledger.approve(ref.id, REVIEWER, ref.revision)
    return ref


def engine_for(values=None, rules=(), licenses=True):
    ledger = new_ledger()
    for p, value in (values or {}).items():
        if "t" in value:
            add_fact(ledger, p)
        if "f" in value:
            add_fact(ledger, p.opposite())
    if licenses:
        for rule in rules:
            add_license(ledger, rule)
    return FDEEngine(ledger, rules)


def subsets(items):
    items = tuple(items)
    for size in range(len(items) + 1):
        for combo in combinations(items, size):
            yield frozenset(combo)


def inclusion_minima(items):
    items = set(items)
    return {item for item in items if not any(other < item for other in items)}


def branch_fixture(active=None):
    """A genuine staged formula program, with no factual claims about a person."""
    p, q, r, s = (node(x) for x in "pqrs")
    c = node("concept", Stage.CONCEPTION)
    l = node("linked", Stage.LINKING)
    i = node("interpreted", Stage.INTERPRETATION)
    j = node("judged", Stage.JUDGMENT)
    rules = (
        FDERule("conceive", Or(Ref(p), And(Ref(q), Ref(r))), c, "law:c"),
        FDERule("link", And(Ref(c), Not(Ref(s))), l, "law:l"),
        FDERule("interpret", Ref(l), i, "law:i"),
        FDERule("judge", Ref(i), j, "law:j"),
    )
    ledger = new_ledger()
    active = {"p+", "s-", "law:c", "law:l", "law:i", "law:j"} if active is None else set(active)
    for n in (p, q, r, s):
        for literal in (n, n.opposite()):
            witness = literal.atom.predicate + ("+" if literal.atom.positive else "-")
            if witness in active:
                add_fact(ledger, literal, witness)
    for rule in rules:
        if rule.witness_id in active:
            add_license(ledger, rule)
    return FDEEngine(ledger, rules), {"p":p,"q":q,"r":r,"s":s,"c":c,"l":l,"i":i,"j":j}


class FDETruthTests(unittest.TestCase):
    def test_all_four_negation_and_sixteen_binary_entries_against_set_oracle(self):
        p, q = node("p"), node("q")
        for a in VALUES:
            e = engine_for({p:a})
            with self.subTest(operator="not", a=a):
                self.assertEqual(as_set(e.evaluate(Not(Ref(p))).value), oracle_not(a))
                self.assertEqual(as_set(FDEValue("t" in a, "f" in a).neg()), oracle_not(a))
            for b in VALUES:
                e = engine_for({p:a,q:b})
                with self.subTest(a=a,b=b):
                    self.assertEqual(as_set(e.evaluate(And(Ref(p),Ref(q))).value),oracle_and(a,b))
                    self.assertEqual(as_set(e.evaluate(Or(Ref(p),Ref(q))).value),oracle_or(a,b))
                    self.assertEqual(as_set(FDEValue("t" in a,"f" in a).conj(FDEValue("t" in b,"f" in b))),oracle_and(a,b))
                    self.assertEqual(as_set(FDEValue("t" in a,"f" in a).disj(FDEValue("t" in b,"f" in b))),oracle_or(a,b))

    def test_all_sixty_four_nested_valuations(self):
        p, q, r = (node(x) for x in "pqr")
        for a,b,c in product(VALUES,repeat=3):
            e=engine_for({p:a,q:b,r:c})
            expression=Not(Or(And(Ref(p),Not(Ref(q))),Ref(r)))
            expected=oracle_not(oracle_or(oracle_and(a,oracle_not(b)),c))
            self.assertEqual(as_set(e.evaluate(expression).value),expected,(a,b,c))

    def test_signed_reference_is_explicit_negation(self):
        p=node("p")
        for a in VALUES:
            e=engine_for({p:a})
            self.assertEqual(e.evaluate(p.opposite()).value,e.evaluate(Not(Ref(p))).value)
            self.assertEqual(e.evaluate(Not(Ref(p.opposite()))).value,e.evaluate(p).value)

    def test_conflict_cannot_explode_to_unrelated_proposition(self):
        p,q=node("p"),node("q")
        e=engine_for({p:VALUES[3]})
        self.assertEqual(e.evaluate(p).value.name,"B")
        self.assertEqual(e.evaluate(And(Ref(p),Not(Ref(p)))).value.name,"B")
        self.assertEqual(e.evaluate(q).value.name,"N")

    def test_material_conditional_does_not_install_modus_ponens(self):
        p,q=node("p"),node("q")
        e=engine_for({p:VALUES[3]})
        self.assertTrue(e.evaluate(p).value.t)
        self.assertTrue(e.evaluate(Or(Not(Ref(p)),Ref(q))).value.t)
        self.assertEqual(e.evaluate(q).value.name,"N")

    def test_type_validation_rejects_nonboolean_value(self):
        for a,b in ((1,False),(False,0),(None,False)):
            with self.assertRaises(Rejected): FDEValue(a,b)

    def test_connective_provenance_matches_independent_support_products(self):
        p,q=node("p"),node("q"); ledger=new_ledger()
        witnesses={"p+1":p,"p+2":p,"p-1":p.opposite(),
                   "q+1":q,"q-1":q.opposite(),"q-2":q.opposite()}
        for witness,literal in witnesses.items():add_fact(ledger,literal,witness)
        e=FDEEngine(ledger,())
        def refs(*ids):return frozenset(EvidenceRef(i,1) for i in ids)
        both=e.evaluate(And(Ref(p),Ref(q)))
        either=e.evaluate(Or(Ref(p),Ref(q)))
        self.assertEqual(set(both.positive_supports),{refs("p+1","q+1"),refs("p+2","q+1")})
        self.assertEqual(set(both.negative_supports),{refs("p-1"),refs("q-1"),refs("q-2")})
        self.assertEqual(set(either.positive_supports),{refs("p+1"),refs("p+2"),refs("q+1")})
        self.assertEqual(set(either.negative_supports),{refs("p-1","q-1"),refs("p-1","q-2")})
        negated=e.evaluate(Not(And(Ref(p),Ref(q))))
        self.assertEqual(negated.positive_supports,both.negative_supports)
        self.assertEqual(negated.negative_supports,both.positive_supports)

    def test_repeated_atoms_and_redundant_branches_keep_minimal_supports(self):
        p,q=node("p"),node("q"); e=engine_for({p:VALUES[1],q:VALUES[1]})
        base=e.evaluate(p).positive_supports
        self.assertEqual(e.evaluate(And(Ref(p),Ref(p))).positive_supports,base)
        self.assertEqual(e.evaluate(Or(Ref(p),And(Ref(p),Ref(q)))).positive_supports,base)


class FDEStageTests(unittest.TestCase):
    def test_actual_composite_rule_execution_through_all_stages(self):
        e,n=branch_fixture()
        for key in ("p","c","l","i","j"):
            self.assertEqual(e.evaluate(n[key]).value.name,"T",key)
        self.assertEqual(e.evaluate(n["s"]).value.name,"F")
        for rid in e.rules:
            self.assertEqual(e.evaluate_relation(rid).value.name,"T",rid)
        e.ledger.withdraw("p+")
        for key in ("c","l","i","j"):
            self.assertEqual(e.evaluate(n[key]).value.name,"N",key)
        add_fact(e.ledger,n["q"])
        self.assertEqual(e.evaluate(n["j"]).value.name,"N")
        add_fact(e.ledger,n["r"])
        self.assertEqual(e.evaluate(n["j"]).value.name,"T")

    def test_conflicting_premise_can_support_rule_without_erasing_conflict(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        e=engine_for({p:VALUES[3]},(rule,))
        self.assertEqual(e.evaluate(p).value.name,"B")
        self.assertEqual(e.evaluate_relation("c").value.name,"B")
        self.assertEqual(e.evaluate(c).value.name,"T")
        self.assertEqual(e.evaluate(c.opposite()).value.name,"F")

    def test_explicit_opposite_rules_create_conflict_at_every_derived_stage(self):
        p=node("p"); prior=p; rules=[]; nodes=[]
        for stage in tuple(Stage)[1:]:
            target=node("at_"+stage.name,stage); nodes.append(target)
            rules.extend((FDERule(stage.name+"+",Ref(prior),target,"law:"+stage.name+"+"),
                          FDERule(stage.name+"-",Ref(prior.opposite()),target.opposite(),"law:"+stage.name+"-")))
            prior=target
        e=engine_for({p:VALUES[3]},rules)
        for target in nodes:
            self.assertEqual(e.evaluate(target).value.name,"B")
        self.assertEqual(e.evaluate(node("unrelated",Stage.JUDGMENT)).value.name,"N")

    def test_relation_refutation_is_not_output_refutation(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        e=engine_for({p:VALUES[2]},(rule,),licenses=False)
        self.assertEqual(e.evaluate_relation("c").value.name,"F")
        self.assertEqual(e.evaluate(c).value.name,"N")

    def test_all_eight_relation_license_and_condition_states(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        for licensed,value in product((False,True),VALUES):
            e=engine_for({p:value},(rule,),licenses=licensed)
            relation=e.evaluate_relation("c")
            expected=oracle_and(frozenset({"t"}) if licensed else frozenset(),value)
            self.assertEqual(as_set(relation.value),expected,(licensed,value))
            self.assertEqual(e.evaluate(c).value,FDEValue(licensed and "t" in value,False))
            if relation.value.t:
                self.assertEqual(relation.positive_supports,(frozenset({EvidenceRef("p+",1),EvidenceRef("law:c",1)}),))
            if relation.value.f:
                self.assertEqual(relation.negative_supports,(frozenset({EvidenceRef("p-",1)}),))

    def test_missing_rule_license_is_neither_negative_premise_nor_output(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        e=engine_for({p:VALUES[1]},(rule,),licenses=False)
        self.assertEqual(e.evaluate_relation("c").value.name,"N")
        self.assertEqual(e.evaluate(c).value.name,"N")
        self.assertEqual(set(e.missing_sets(c)),{frozenset({Need("RULE",rule_id="c")})})
        add_license(e.ledger,rule,approved=False)
        self.assertEqual(e.evaluate(c).value.name,"N")
        e.ledger.approve("law:c",REVIEWER,1)
        self.assertEqual(e.evaluate(c).value.name,"T")

    def test_legacy_rules_keep_existing_license_commitments(self):
        old,target,_=legacy_fixture()
        e=FDEEngine(old.ledger,tuple(old.rules.values()))
        self.assertEqual(e.evaluate(target).status,"VERIFIED")
        for rule in old.rules.values():
            self.assertEqual(e.evaluate(rule.output).value.name,"T")
            self.assertEqual(e.evaluate_relation(rule.id).value.name,"T")

    def test_graph_snapshot_includes_all_phases_and_relations(self):
        e,n=branch_fixture(); snapshot=e.graph_snapshot()
        self.assertEqual(len(snapshot["relations"]),4)
        self.assertGreaterEqual(len(snapshot["nodes"]),8)
        self.assertEqual(snapshot["ledger_version"],e.ledger.version)
        self.assertEqual(snapshot["law_commitment"],e.law_commitment)
        phases={row["target"]["formula"]["node"]["stage"] for row in snapshot["nodes"]}
        self.assertEqual(phases,{stage.name for stage in Stage})


class FDECompletionTests(unittest.TestCase):
    def test_formula_completion_minima_against_independent_bruteforce(self):
        p,q=node("p"),node("q")
        universe=(p,p.opposite(),q,q.opposite())
        formulas=(
            (And(Ref(p),Ref(q)),lambda a,b:oracle_and(a,b)),
            (Or(Ref(p),Ref(q)),lambda a,b:oracle_or(a,b)),
            (Not(And(Ref(p),Ref(q))),lambda a,b:oracle_not(oracle_and(a,b))),
            (Or(Ref(p),Not(Ref(q))),lambda a,b:oracle_or(a,oracle_not(b))),
            (And(Ref(p),Not(Ref(p))),lambda a,b:oracle_and(a,oracle_not(a))),
        )
        for present in subsets(universe):
            ledger=new_ledger()
            for literal in present: add_fact(ledger,literal)
            e=FDEEngine(ledger,())
            missing=set(universe)-set(present)
            for formula,oracle in formulas:
                for polarity in (True,False):
                    feasible=[]
                    for addition in subsets(missing):
                        all_facts=present|addition
                        a=frozenset(x for x,n in (("t",p),("f",p.opposite())) if n in all_facts)
                        b=frozenset(x for x,n in (("t",q),("f",q.opposite())) if n in all_facts)
                        if ("t" if polarity else "f") in oracle(a,b): feasible.append(addition)
                    expected={frozenset(Need("FACT",node=n) for n in plan) for plan in inclusion_minima(feasible)}
                    self.assertEqual(set(e.missing_sets(formula,polarity=polarity)),expected,(present,formula,polarity))

    def test_inclusion_minimum_and_minimum_cardinality_are_distinct(self):
        p,q,r=(node(x) for x in "pqr")
        e=engine_for(); f=Or(Ref(p),And(Ref(q),Ref(r)))
        short=frozenset({Need("FACT",node=p)})
        long=frozenset({Need("FACT",node=q),Need("FACT",node=r)})
        self.assertEqual(set(e.missing_sets(f)),{short,long})
        self.assertEqual(set(e.minimum_missing_sets(f)),{short})

    def test_derived_completion_against_finite_rule_and_fact_enumeration(self):
        p,q,r=(node(x) for x in "pqr")
        c=node("c",Stage.CONCEPTION); l=node("l",Stage.LINKING)
        first=FDERule("first",Or(Ref(p),And(Ref(q),Ref(r))),c,"law:first")
        second=FDERule("second",Ref(c),l,"law:second")
        rules=(first,second)
        universe=("p","q","r","first","second")
        needs={x:Need("FACT",node=n) for x,n in (("p",p),("q",q),("r",r))}
        needs.update({x:Need("RULE",rule_id=x) for x in ("first","second")})
        for present in subsets(universe):
            ledger=new_ledger()
            for x,n in (("p",p),("q",q),("r",r)):
                if x in present:add_fact(ledger,n)
            for rule in rules:
                if rule.id in present:add_license(ledger,rule)
            e=FDEEngine(ledger,rules)
            feasible=[]
            for addition in subsets(set(universe)-set(present)):
                full=present|addition
                supported=("p" in full or {"q","r"}<=full) and {"first","second"}<=full
                if supported:feasible.append(addition)
            expected={frozenset(needs[x] for x in plan) for plan in inclusion_minima(feasible)}
            actual=set(e.missing_sets(l))
            self.assertEqual(actual,expected,present)
            # Real execution of each returned plan witnesses sufficiency, rather than
            # relying only on a second representation of the planning recurrence.
            for plan in actual:
                replay=Ledger.replay(ledger.policy,ledger.events)
                for need in plan:
                    if need.kind=="FACT":add_fact(replay,need.node)
                    else:add_license(replay,next(r for r in rules if r.id==need.rule_id))
                self.assertTrue(FDEEngine(replay,rules).evaluate(l).value.t)

    def test_relation_completion_both_polarities(self):
        p,q=node("p"),node("q"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",And(Ref(p),Ref(q)),c,"law:c")
        e=engine_for(rules=(rule,),licenses=False)
        self.assertEqual(set(e.relation_missing_sets("c")),{frozenset({Need("RULE",rule_id="c"),Need("FACT",node=p),Need("FACT",node=q)})})
        self.assertEqual(set(e.relation_missing_sets("c",polarity=False)),{
            frozenset({Need("FACT",node=p.opposite())}),frozenset({Need("FACT",node=q.opposite())})})

    def test_model_gap_is_not_executable_fact_addition(self):
        e=engine_for(); unknown=node("unknown",Stage.LINKING)
        self.assertEqual(set(e.missing_sets(unknown)),{frozenset({Need("MODEL_GAP",node=unknown)})})
        self.assertEqual(e.minimum_missing_sets(unknown),())
        with self.assertRaises(Rejected):add_fact(e.ledger,unknown)

    def test_executable_completion_excludes_shorter_model_gap_branch(self):
        p,q=node("p"),node("q"); unknown=node("unknown",Stage.LINKING)
        e=engine_for(); formula=Or(Ref(unknown),And(Ref(p),Ref(q)))
        gap=frozenset({Need("MODEL_GAP",node=unknown)})
        executable=frozenset({Need("FACT",node=p),Need("FACT",node=q)})
        self.assertEqual(set(e.missing_sets(formula)),{gap,executable})
        self.assertEqual(set(e.minimum_missing_sets(formula)),{executable})

    def test_existing_support_needs_empty_plan_even_if_conflicting(self):
        p=node("p"); e=engine_for({p:VALUES[3]})
        self.assertEqual(e.missing_sets(p),(frozenset(),))
        self.assertEqual(e.missing_sets(p,polarity=False),(frozenset(),))
        self.assertEqual(e.evaluate(p).status,"CONFLICT")

    def test_negative_and_signed_formula_plans_keep_required_polarity(self):
        p=node("p"); e=engine_for()
        expected=(frozenset({Need("FACT",node=p.opposite())}),)
        self.assertEqual(e.missing_sets(Not(Ref(p))),expected)
        self.assertEqual(e.missing_sets(Ref(p.opposite())),expected)
        self.assertEqual(e.missing_sets(Ref(p),polarity=False),expected)

    def test_completion_report_rejects_tampering_and_stale_ledger(self):
        p,q,r=(node(x) for x in "pqr")
        e=engine_for(); formula=Or(Ref(p),And(Ref(q),Ref(r)))
        report=e.completion_report(formula)
        self.assertEqual(report["minimum_cardinality"],1)
        self.assertTrue(e.verify_completion_report(report,formula))
        tampered=deepcopy(report); tampered["minimum_cardinality_plans"]=[[]]
        self.assertFalse(e.verify_completion_report(tampered,formula))
        self.assertFalse(e.verify_completion_report(report,Not(formula)))
        add_fact(e.ledger,p)
        self.assertFalse(e.verify_completion_report(report,formula))
        self.assertEqual(e.completion_report(formula)["minimum_cardinality"],0)

    def test_completion_report_does_not_promise_uncontested_judgment(self):
        p=node("p"); e=engine_for({p:VALUES[2]})
        report=e.completion_report(p)
        self.assertTrue(report["opposite_support_present"])
        self.assertTrue(report["conflict_requires_review"])
        add_fact(e.ledger,p)
        self.assertEqual(e.evaluate(p).value.name,"B")

    def test_metadata_assembly_race_rejects_mixed_completion_snapshot(self):
        p=node("p")
        class RacingLedger(Ledger):
            armed=False
            fired=False
            @property
            def records(self):
                if self.armed and not self.fired:
                    self.fired=True
                    self.approve("p+",REVIEWER,1)
                return super().records
        ledger=RacingLedger(new_ledger().policy)
        add_fact(ledger,p,approved=False)
        e=FDEEngine(ledger,())
        original_verify=e.verify_receipt
        def verify_then_arm(receipt):
            verified=original_verify(receipt)
            ledger.armed=True
            return verified
        e.verify_receipt=verify_then_arm
        # The mutation occurs on the first candidate-evidence metadata read,
        # after the receipt's validation, not during initial derivation.
        with self.assertRaisesRegex(Rejected,"assembling completion metadata"):
            e.completion_report(p)
        self.assertTrue(ledger.fired)
        self.assertEqual(e.evaluate(p).value.name,"T")

    def test_fixed_rule_witness_binding_conflicts_are_nonexecutable(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        for bad_kind in ("kind","scope","commitment"):
            ledger=new_ledger(); add_fact(ledger,p)
            if bad_kind=="kind":add_fact(ledger,p,"law:c")
            else:
                ledger.submit("law:c",kind="RULE",scope="other" if bad_kind=="scope" else SCOPE,
                              source=LAWS,source_revision=1,
                              rule_commitment="wrong" if bad_kind=="commitment" else rule.commitment)
            e=FDEEngine(ledger,(rule,))
            self.assertEqual(e.evaluate(c).value.name,"N")
            self.assertEqual(set(e.missing_sets(c)),{frozenset({Need("RULE_BINDING_CONFLICT",rule_id="c")})})
            self.assertEqual(e.minimum_missing_sets(c),())
            self.assertEqual(e.relation_minimum_missing_sets("c"),())

    def test_compatible_pending_and_withdrawn_rule_witnesses_remain_repairable(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        rule=FDERule("c",Ref(p),c,"law:c")
        e=engine_for({p:VALUES[1]},(rule,),licenses=False)
        add_license(e.ledger,rule,approved=False)
        expected=(frozenset({Need("RULE",rule_id="c")}),)
        self.assertEqual(e.minimum_missing_sets(c),expected)
        e.ledger.approve("law:c",REVIEWER,1)
        e.ledger.withdraw("law:c")
        self.assertEqual(e.minimum_missing_sets(c),expected)


class FDELifecycleTests(unittest.TestCase):
    def test_withdraw_restore_review_affects_all_descendants_and_old_receipt(self):
        e,n=branch_fixture(); old=e.evaluate(n["j"])
        old_support=old.positive_supports[0]
        e.ledger.withdraw("p+")
        self.assertFalse(e.verify_receipt(old))
        self.assertFalse(e.verify_support(n["j"],old_support))
        for key in ("p","c","l","i","j"):
            self.assertEqual(e.evaluate(n[key]).value.name,"N")
        ref=e.ledger.restore("p+")
        self.assertEqual(ref.revision,3)
        self.assertEqual(e.evaluate(n["j"]).value.name,"N")
        e.ledger.approve(ref.id,REVIEWER,ref.revision)
        self.assertEqual(e.evaluate(n["j"]).value.name,"T")
        self.assertFalse(e.verify_receipt(old))
        self.assertFalse(e.verify_support(n["j"],old_support))
        self.assertIn(EvidenceRef("p+",3),e.evaluate(n["j"]).positive_supports[0])

    def test_alternative_support_survives_one_withdrawal(self):
        e,n=branch_fixture({"p+","q+","r+","s-","law:c","law:l","law:i","law:j"})
        self.assertEqual(len(e.evaluate(n["j"]).positive_supports),2)
        e.ledger.withdraw("p+")
        self.assertEqual(e.evaluate(n["j"]).value.name,"T")
        self.assertEqual(len(e.evaluate(n["j"]).positive_supports),1)
        e.ledger.withdraw("q+")
        self.assertEqual(e.evaluate(n["j"]).value.name,"N")
        expected={frozenset({Need("FACT",node=n["p"])}),frozenset({Need("FACT",node=n["q"])})}
        self.assertEqual(set(e.missing_sets(n["j"])),expected)

    def test_independent_polarities_withdraw_and_restore(self):
        p=node("p"); e=engine_for({p:VALUES[3]})
        old=e.evaluate(p)
        e.ledger.withdraw("p-")
        self.assertEqual(e.evaluate(p).value.name,"T")
        r=e.ledger.restore("p-")
        self.assertEqual(e.evaluate(p).value.name,"T")
        e.ledger.approve(r.id,REVIEWER,r.revision)
        self.assertEqual(e.evaluate(p).value.name,"B")
        e.ledger.withdraw("p+")
        self.assertEqual(e.evaluate(p).value.name,"F")
        self.assertFalse(e.verify_receipt(old))

    def test_rule_license_lifecycle_and_receipt_replay(self):
        e,n=branch_fixture(); old=e.evaluate_relation("link")
        e.ledger.withdraw("law:l")
        self.assertEqual(e.evaluate_relation("link").value.name,"N")
        self.assertEqual(e.evaluate(n["j"]).value.name,"N")
        r=e.ledger.restore("law:l")
        self.assertEqual(e.evaluate(n["j"]).value.name,"N")
        e.ledger.approve(r.id,REVIEWER,r.revision)
        self.assertEqual(e.evaluate(n["j"]).value.name,"T")
        self.assertFalse(e.verify_receipt(old))
        clone=FDEEngine(Ledger.replay(e.ledger.policy,e.ledger.events),tuple(e.rules.values()))
        self.assertEqual(e.evaluate(n["j"]),clone.evaluate(n["j"]))

    def test_receipt_tampering_and_new_opposition_are_detected(self):
        p=node("p"); e=engine_for({p:VALUES[1]}); receipt=e.evaluate(p)
        self.assertTrue(e.verify_receipt(receipt))
        for bad in (replace(receipt,positive_supports=()),
                    replace(receipt,value=FDEValue(False,False)),
                    replace(receipt,ledger_version=receipt.ledger_version+1),
                    replace(receipt,law_commitment="fabricated")):
            self.assertFalse(e.verify_receipt(bad))
        self.assertFalse(e.verify_support(p,frozenset()))
        self.assertFalse(e.verify_support(p,frozenset({EvidenceRef("invented",1)})))
        add_fact(e.ledger,p.opposite())
        self.assertFalse(e.verify_receipt(receipt))
        self.assertEqual(e.evaluate(p).value.name,"B")

    def test_changed_formula_cannot_reuse_old_rule_license(self):
        p,q=node("p"),node("q"); c=node("c",Stage.CONCEPTION)
        original=FDERule("c",Ref(p),c,"law:c")
        e=engine_for({p:VALUES[1],q:VALUES[1]},(original,))
        changed=replace(original,condition=Ref(q))
        altered=FDEEngine(e.ledger,(changed,))
        self.assertEqual(altered.evaluate(c).value.name,"N")


class FDEBoundaryTests(unittest.TestCase):
    def test_scope_stage_and_cycle_constraints(self):
        p=node("p"); c=node("c",Stage.CONCEPTION); l=node("l",Stage.LINKING)
        invalid=(lambda:FDERule("cross",Ref(node("x",scope="elsewhere")),c,"law:x"),
                 lambda:FDERule("skip",Ref(p),l,"law:x"),
                 lambda:FDERule("cycle",Ref(c),c,"law:x"),
                 lambda:FDERule("back",Ref(l),c,"law:x"),
                 lambda:FDERule("source",Ref(p),p,"law:x"))
        for action in invalid:
            with self.assertRaises(Rejected):action()

    def test_duplicate_rule_and_license_identifiers_rejected(self):
        p=node("p"); c=node("c",Stage.CONCEPTION)
        a=FDERule("a",Ref(p),c,"law:a")
        with self.assertRaises(Rejected):FDEEngine(new_ledger(),(a,a))
        b=FDERule("b",Ref(p),c,"law:a")
        with self.assertRaises(Rejected):FDEEngine(new_ledger(),(a,b))

    def test_resource_exhaustion_is_not_unknown_information(self):
        e,n=branch_fixture(); e.max_proofs=1
        with self.assertRaises(ResourceLimit):e.evaluate(n["j"])

    def test_untrusted_witness_and_pending_review_do_not_count_as_support(self):
        p=node("p"); ledger=new_ledger()
        r=add_fact(ledger,p,approved=False); e=FDEEngine(ledger,())
        self.assertEqual(e.evaluate(p).value.name,"N")
        with self.assertRaises(Rejected):ledger.approve(r.id,"model-self-review",r.revision)
        ledger.approve(r.id,REVIEWER,r.revision)
        self.assertEqual(e.evaluate(p).value.name,"T")


if __name__ == "__main__":
    unittest.main()
