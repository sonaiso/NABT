"""A small executable kernel for licensed knowledge-state transitions.

The language model proposes TransitionProposal values. This module is the
deterministic licensing boundary; proposal scores never enter these checks.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import Iterable


class LicenseError(ValueError):
    pass


def _canon(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: object) -> str:
    return sha256(_canon(value)).hexdigest()


@dataclass(frozen=True, order=True)
class Scope:
    domains: frozenset[str]
    places: frozenset[str]
    time_start: int
    time_end: int

    def __post_init__(self) -> None:
        if not self.domains or not self.places or self.time_start > self.time_end:
            raise LicenseError("scope must be nonempty and have an ordered time interval")

    def is_within(self, parent: "Scope") -> bool:
        return (self.domains <= parent.domains and self.places <= parent.places
                and parent.time_start <= self.time_start <= self.time_end <= parent.time_end)

    def meet(self, other: "Scope") -> "Scope":
        domains, places = self.domains & other.domains, self.places & other.places
        start, end = max(self.time_start, other.time_start), min(self.time_end, other.time_end)
        if not domains or not places or start > end:
            raise LicenseError("transition scopes are incompatible")
        return Scope(domains, places, start, end)


@dataclass(frozen=True, order=True)
class Entity:
    identity: str
    kind: str
    type_id: str


@dataclass(frozen=True, order=True)
class Witness:
    witness_id: str
    content_digest: str
    source_id: str
    scope: Scope
    live: bool = True


@dataclass(frozen=True, order=True)
class Relation:
    relation_id: str
    subject: str
    predicate: str
    object: str
    rule_id: str
    witness_ids: tuple[str, ...]
    scope: Scope


@dataclass(frozen=True, order=True)
class Residual:
    residual_id: str
    kind: str
    description_digest: str


@dataclass(frozen=True, order=True)
class ClosureCertificate:
    residual_id: str
    resolution_rule: str
    witness_ids: tuple[str, ...]


@dataclass(frozen=True, order=True)
class RelationRetractionCertificate:
    relation_id: str
    rule_id: str
    witness_ids: tuple[str, ...]


@dataclass(frozen=True)
class KnowledgeState:
    state_id: str
    scope: Scope
    entities: tuple[Entity, ...]
    relations: tuple[Relation, ...]
    witnesses: tuple[Witness, ...]
    residuals: tuple[Residual, ...]

    def canonical_payload(self) -> dict:
        return {
            "state_id": self.state_id,
            "scope": _scope_payload(self.scope),
            "entities": [asdict(x) for x in sorted(self.entities)],
            "relations": [_relation_payload(x) for x in sorted(self.relations)],
            "witnesses": [_witness_payload(x) for x in sorted(self.witnesses)],
            "residuals": [asdict(x) for x in sorted(self.residuals)],
        }

    @property
    def state_digest(self) -> str:
        return digest(self.canonical_payload())


@dataclass(frozen=True)
class TransitionProposal:
    expected_state_digest: str
    target_state_id: str
    target_scope: Scope
    target_entities: tuple[Entity, ...]
    proposed_relations: tuple[Relation, ...]
    new_witnesses: tuple[Witness, ...] = ()
    target_residuals: tuple[Residual, ...] = ()
    closures: tuple[ClosureCertificate, ...] = ()
    relation_retractions: tuple[RelationRetractionCertificate, ...] = ()
    deleted_identities: tuple[str, ...] = ()
    deletion_witnesses: tuple[tuple[str, tuple[str, ...]], ...] = ()
    new_entity_witnesses: tuple[tuple[str, tuple[str, ...]], ...] = ()
    active_rules: frozenset[str] = frozenset()
    transition_id: str = ""


@dataclass(frozen=True)
class TransitionReceipt:
    transition_id: str
    input_digest: str
    output_digest: str
    scope: Scope
    trace: tuple[str, ...]
    licensed_relations: tuple[str, ...]
    closed_residuals: tuple[str, ...]


def _scope_payload(s: Scope) -> dict:
    return {"domains": sorted(s.domains), "places": sorted(s.places),
            "time_start": s.time_start, "time_end": s.time_end}


def _witness_payload(w: Witness) -> dict:
    return {"witness_id": w.witness_id, "content_digest": w.content_digest,
            "source_id": w.source_id, "scope": _scope_payload(w.scope), "live": w.live}


def _relation_payload(r: Relation) -> dict:
    return {"relation_id": r.relation_id, "subject": r.subject, "predicate": r.predicate,
            "object": r.object, "rule_id": r.rule_id, "witness_ids": list(r.witness_ids),
            "scope": _scope_payload(r.scope)}


def _unique(items: Iterable, key: str, what: str) -> dict:
    result = {}
    for item in items:
        value = getattr(item, key)
        if value in result:
            raise LicenseError(f"duplicate {what}: {value}")
        result[value] = item
    return result


def validate_state(state: KnowledgeState) -> None:
    """Reject malformed persisted states before a proposal can build on them."""
    entities = _unique(state.entities, "identity", "entity")
    witnesses = _unique(state.witnesses, "witness_id", "witness")
    _unique(state.residuals, "residual_id", "residual")
    relations = _unique(state.relations, "relation_id", "relation")
    for relation in relations.values():
        if relation.subject not in entities or relation.object not in entities:
            raise LicenseError("persisted relation references an unknown identity")
        if not relation.witness_ids or any(
            ref not in witnesses or not witnesses[ref].live
            or not relation.scope.is_within(witnesses[ref].scope)
            for ref in relation.witness_ids
        ):
            raise LicenseError("persisted relation has missing, revoked, or out-of-scope support")
        if not relation.scope.is_within(state.scope):
            raise LicenseError("persisted relation exceeds its containing state boundary")


def license_transition(state: KnowledgeState, proposal: TransitionProposal) -> tuple[KnowledgeState, TransitionReceipt]:
    """Atomically validate and apply one candidate state transition."""
    validate_state(state)
    if proposal.expected_state_digest != state.state_digest:
        raise LicenseError("stale input state; reload and recompute the proposal")
    if not proposal.target_scope.is_within(state.scope):
        raise LicenseError("scope widening requires a separate transfer certificate")

    old_entities = _unique(state.entities, "identity", "source identity")
    new_entities = _unique(proposal.target_entities, "identity", "target identity")
    old_witnesses = _unique(state.witnesses, "witness_id", "source witness")
    witnesses = {**old_witnesses, **_unique(proposal.new_witnesses, "witness_id", "new witness")}
    if set(old_witnesses) & {w.witness_id for w in proposal.new_witnesses}:
        raise LicenseError("witness IDs are immutable; version a changed witness")

    deleted = set(proposal.deleted_identities)
    if deleted - set(old_entities):
        raise LicenseError("cannot delete an identity absent from the input state")
    added_entities = set(new_entities) - set(old_entities)
    if not set(old_entities) - deleted <= set(new_entities) or set(new_entities) & deleted:
        raise LicenseError("every prior identity must persist or have an explicit deletion record")
    for entity_id in set(old_entities) & set(new_entities):
        if (old_entities[entity_id].kind, old_entities[entity_id].type_id) != (
            new_entities[entity_id].kind, new_entities[entity_id].type_id
        ):
            raise LicenseError(f"identity/type mutation needs a separate certified reclassification: {entity_id}")
    deletion_map = dict(proposal.deletion_witnesses)
    if set(deletion_map) != deleted:
        raise LicenseError("each deleted identity needs its own witness-backed certificate")
    for entity_id, refs in deletion_map.items():
        if not refs or any(
            ref not in witnesses or not witnesses[ref].live
            or not proposal.target_scope.is_within(witnesses[ref].scope) for ref in refs
        ):
            raise LicenseError(f"deletion of {entity_id} lacks a live witness")
    new_identity_map = dict(proposal.new_entity_witnesses)
    if set(new_identity_map) != added_entities:
        raise LicenseError("every newly introduced identity needs explicit live source witnesses")
    for entity_id, refs in new_identity_map.items():
        if not refs or any(
            ref not in witnesses or not witnesses[ref].live
            or not proposal.target_scope.is_within(witnesses[ref].scope)
            for ref in refs
        ):
            raise LicenseError(f"new identity {entity_id} lacks an in-scope live witness")

    old_residuals = _unique(state.residuals, "residual_id", "source residual")
    target_residuals = _unique(proposal.target_residuals, "residual_id", "target residual")
    closures = _unique(proposal.closures, "residual_id", "closure certificate")
    if set(old_residuals) != set(target_residuals) | set(closures) or set(target_residuals) & set(closures):
        raise LicenseError("every prior residual must persist or be explicitly closed")
    for residual_id, certificate in closures.items():
        if certificate.resolution_rule not in proposal.active_rules:
            raise LicenseError(f"closure rule is not active for residual {residual_id}")
        if not certificate.witness_ids or any(
            ref not in witnesses or not witnesses[ref].live
            or not proposal.target_scope.is_within(witnesses[ref].scope)
            for ref in certificate.witness_ids
        ):
            raise LicenseError(f"residual {residual_id} closure lacks live witnesses")

    prior_relations = _unique(state.relations, "relation_id", "prior relation")
    candidate_relations = _unique(proposal.proposed_relations, "relation_id", "relation")
    retractions = _unique(proposal.relation_retractions, "relation_id", "relation retraction")
    if set(candidate_relations) & set(prior_relations):
        raise LicenseError("relation identities are immutable; revise or retract the prior relation")
    if set(retractions) - set(prior_relations):
        raise LicenseError("cannot retract a relation absent from the input state")
    for relation_id, certificate in retractions.items():
        if relation_id not in prior_relations:
            raise LicenseError(f"cannot retract unknown relation {relation_id}")
        if certificate.rule_id not in proposal.active_rules or not certificate.witness_ids:
            raise LicenseError(f"relation retraction lacks an active rule or witnesses: {relation_id}")
        if any(
            ref not in witnesses or not witnesses[ref].live
            or not prior_relations[relation_id].scope.is_within(witnesses[ref].scope)
            for ref in certificate.witness_ids
        ):
            raise LicenseError(f"relation retraction lacks live evidence: {relation_id}")
    target_relation_set = {k: v for k, v in prior_relations.items() if k not in retractions}
    target_relation_set.update(candidate_relations)
    if any(r.subject not in new_entities or r.object not in new_entities for r in target_relation_set.values()):
        raise LicenseError("a retained relation refers to an identity removed from the state")
    if any(not r.scope.is_within(proposal.target_scope) for r in target_relation_set.values()):
        raise LicenseError("a retained relation exceeds the new state boundary; re-license or retract it")
    for relation in candidate_relations.values():
        if relation.subject not in new_entities or relation.object not in new_entities:
            raise LicenseError(f"relation {relation.relation_id} points to an unknown identity")
        if relation.rule_id not in proposal.active_rules:
            raise LicenseError(f"relation rule is not active: {relation.rule_id}")
        if not relation.witness_ids or any(
            ref not in witnesses or not witnesses[ref].live for ref in relation.witness_ids
        ):
            raise LicenseError(f"relation {relation.relation_id} lacks live evidence")
        if not relation.scope.is_within(proposal.target_scope):
            raise LicenseError(f"relation {relation.relation_id} exceeds the transition scope")
        if any(not relation.scope.is_within(witnesses[ref].scope) for ref in relation.witness_ids):
            raise LicenseError(f"relation {relation.relation_id} exceeds a witness scope")

    target = KnowledgeState(
        proposal.target_state_id, proposal.target_scope,
        tuple(sorted(new_entities.values())), tuple(sorted(target_relation_set.values())),
        tuple(sorted(witnesses.values())), tuple(sorted(target_residuals.values())),
    )
    receipt = TransitionReceipt(
        proposal.transition_id or digest({"from": state.state_digest, "to": target.state_digest})[:20],
        state.state_digest, target.state_digest, proposal.target_scope,
        (proposal.transition_id or "transition",), tuple(sorted(candidate_relations)),
        tuple(sorted(closures)),
    )
    return target, receipt


def identity_receipt(state: KnowledgeState) -> TransitionReceipt:
    return TransitionReceipt("identity", state.state_digest, state.state_digest,
                             state.scope, (), (), ())


def compose_receipts(first: TransitionReceipt, second: TransitionReceipt) -> TransitionReceipt:
    """Compose trace certificates only when state endpoints and scopes join."""
    if first.output_digest != second.input_digest:
        raise LicenseError("transition path is disconnected")
    scope = first.scope.meet(second.scope)
    return TransitionReceipt(
        f"{first.transition_id};{second.transition_id}", first.input_digest,
        second.output_digest, scope, first.trace + second.trace,
        first.licensed_relations + second.licensed_relations,
        first.closed_residuals + second.closed_residuals,
    )


def revoke_witness(state: KnowledgeState, witness_id: str) -> KnowledgeState:
    """Invalidate dependent relations and reopen auditable residual obligations."""
    witnesses = _unique(state.witnesses, "witness_id", "witness")
    if witness_id not in witnesses:
        raise LicenseError("unknown witness")
    if not witnesses[witness_id].live:
        return state
    revoked = Witness(**{**asdict(witnesses[witness_id]), "scope": witnesses[witness_id].scope, "live": False})
    retained = tuple(r for r in state.relations if witness_id not in r.witness_ids)
    invalidated = [r for r in state.relations if witness_id in r.witness_ids]
    residuals = list(state.residuals)
    for relation in invalidated:
        residuals.append(Residual(
            f"revoked:{relation.relation_id}:{witness_id}", "REVOKED_SUPPORT",
            digest({"relation": relation.relation_id, "witness": witness_id}),
        ))
    return KnowledgeState(
        state.state_id + ":revoked:" + witness_id, state.scope, state.entities,
        tuple(sorted(retained)), tuple(sorted((*[w for k, w in witnesses.items() if k != witness_id], revoked))),
        tuple(sorted(residuals)),
    )
