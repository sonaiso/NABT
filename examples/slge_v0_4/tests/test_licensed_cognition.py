import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from licensed_cognition import (
    ClosureCertificate, Entity, KnowledgeState, LicenseError, Relation, Residual,
    RelationRetractionCertificate, Scope, TransitionProposal, Witness, compose_receipts, identity_receipt,
    license_transition, revoke_witness,
)


def fixture():
    scope = Scope(frozenset({"education"}), frozenset({"amman"}), 10, 90)
    witness = Witness("w1", "sha256:doc1", "doc1", scope)
    state = KnowledgeState(
        "s0", scope,
        (Entity("student:7", "person", "student"), Entity("course:2", "course", "module")),
        (), (witness,), (Residual("r1", "MISSING_ASSESSMENT", "h:r1"),),
    )
    return scope, witness, state


class LicensedCognitionAlgebraTests(unittest.TestCase):
    def proposal(self, state, scope, *, relations=(), residuals=None, closures=(), **kw):
        return TransitionProposal(
            expected_state_digest=state.state_digest,
            target_state_id="s-next",
            target_scope=scope,
            target_entities=state.entities,
            proposed_relations=tuple(relations),
            target_residuals=tuple(state.residuals if residuals is None else residuals),
            closures=tuple(closures), active_rules=frozenset({"rule:grade", "rule:close"}),
            transition_id="t1", **kw,
        )

    def test_licensed_relation_keeps_identity_and_unresolved_residual(self):
        scope, witness, state = fixture()
        relation = Relation("rel:result", "student:7", "enrolled_in", "course:2",
                            "rule:grade", (witness.witness_id,), scope)
        next_state, receipt = license_transition(state, self.proposal(state, scope, relations=(relation,)))
        self.assertEqual({x.identity for x in next_state.entities}, {x.identity for x in state.entities})
        self.assertEqual([x.residual_id for x in next_state.residuals], ["r1"])
        self.assertEqual(receipt.licensed_relations, ("rel:result",))

    def test_residual_closure_requires_explicit_live_witness_and_rule(self):
        scope, witness, state = fixture()
        cert = ClosureCertificate("r1", "rule:close", (witness.witness_id,))
        next_state, receipt = license_transition(
            state, self.proposal(state, scope, residuals=(), closures=(cert,)))
        self.assertEqual(next_state.residuals, ())
        self.assertEqual(receipt.closed_residuals, ("r1",))

    def test_silent_residual_drop_is_rejected(self):
        scope, _, state = fixture()
        with self.assertRaisesRegex(LicenseError, "every prior residual"):
            license_transition(state, self.proposal(state, scope, residuals=()))

    def test_relation_without_rule_or_live_witness_is_rejected(self):
        scope, witness, state = fixture()
        relation = Relation("rel:bad", "student:7", "enrolled_in", "course:2",
                            "rule:unknown", (witness.witness_id,), scope)
        with self.assertRaisesRegex(LicenseError, "rule is not active"):
            license_transition(state, self.proposal(state, scope, relations=(relation,)))

    def test_scope_cannot_widen(self):
        scope, _, state = fixture()
        wider = Scope(frozenset({"education", "finance"}), scope.places, 10, 90)
        with self.assertRaisesRegex(LicenseError, "scope widening"):
            license_transition(state, self.proposal(state, wider))

    def test_identity_cannot_disappear_without_deletion_certificate(self):
        scope, _, state = fixture()
        p = self.proposal(state, scope)
        p = TransitionProposal(**{**p.__dict__, "target_entities": (state.entities[0],)})
        with self.assertRaisesRegex(LicenseError, "prior identity must persist"):
            license_transition(state, p)

    def test_explicit_deletion_requires_witness_and_retracts_dependent_relation(self):
        scope, witness, state = fixture()
        relation = Relation("rel:result", "student:7", "enrolled_in", "course:2",
                            "rule:grade", (witness.witness_id,), scope)
        related, _ = license_transition(state, self.proposal(state, scope, relations=(relation,)))
        p = TransitionProposal(
            expected_state_digest=related.state_digest,
            target_state_id="s-deleted", target_scope=scope,
            target_entities=tuple(e for e in related.entities if e.identity != "course:2"), proposed_relations=(),
            target_residuals=related.residuals,
            relation_retractions=(RelationRetractionCertificate("rel:result", "rule:close",
                                                                  (witness.witness_id,)),),
            deleted_identities=("course:2",),
            deletion_witnesses=(("course:2", (witness.witness_id,)),),
            active_rules=frozenset({"rule:close"}), transition_id="t-delete",
        )
        result, _ = license_transition(related, p)
        self.assertEqual({e.identity for e in result.entities}, {"student:7"})
        self.assertEqual(result.relations, ())

    def test_stale_proposal_is_rejected(self):
        scope, _, state = fixture()
        p = self.proposal(state, scope)
        p = TransitionProposal(**{**p.__dict__, "expected_state_digest": "stale"})
        with self.assertRaisesRegex(LicenseError, "stale input state"):
            license_transition(state, p)

    def test_witness_revocation_invalidates_relation_and_reopens_residual(self):
        scope, witness, state = fixture()
        relation = Relation("rel:result", "student:7", "enrolled_in", "course:2",
                            "rule:grade", (witness.witness_id,), scope)
        accepted, _ = license_transition(state, self.proposal(state, scope, relations=(relation,)))
        reopened = revoke_witness(accepted, "w1")
        self.assertEqual(reopened.relations, ())
        self.assertFalse(next(w for w in reopened.witnesses if w.witness_id == "w1").live)
        self.assertIn("REVOKED_SUPPORT", {r.kind for r in reopened.residuals})

    def test_composition_is_associative_on_connected_receipt_paths(self):
        scope, witness, state = fixture()
        relation = Relation("rel:result", "student:7", "enrolled_in", "course:2",
                            "rule:grade", (witness.witness_id,), scope)
        s1, r1 = license_transition(state, self.proposal(state, scope, relations=(relation,)))
        cert = ClosureCertificate("r1", "rule:close", (witness.witness_id,))
        p2 = TransitionProposal(s1.state_digest, "s2", scope, s1.entities, (),
                               target_residuals=(), closures=(cert,),
                               active_rules=frozenset({"rule:close"}), transition_id="t2")
        s2, r2 = license_transition(s1, p2)
        r3 = identity_receipt(s2)
        left = compose_receipts(compose_receipts(r1, r2), r3)
        right = compose_receipts(r1, compose_receipts(r2, r3))
        self.assertEqual(left, right)


if __name__ == "__main__":
    unittest.main()
