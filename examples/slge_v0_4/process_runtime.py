"""Generic, evidence-aware process graph and incremental recomputation runtime.

This is a deterministic local reference runtime. It does not call external systems.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable


class ProcessError(Exception):
    pass


class UnknownOperation(ProcessError):
    pass


class GraphCycle(ProcessError):
    pass


@dataclass(frozen=True)
class Scope:
    domain: str
    context: str
    world: str
    version: str
    time_frame: str | None = None
    region: str | None = None
    spatial_frame: str | None = None

    def key(self) -> tuple:
        return (self.domain, self.context, self.world, self.version,
                self.time_frame, self.region, self.spatial_frame)


@dataclass
class OperationSpec:
    op_id: str
    version: str
    input_types: dict[str, str]
    output_type: str
    compute: Callable[[dict[str, Any]], Any]
    rule_id: str
    precondition: Callable[[dict[str, Any]], bool] = lambda _: True


@dataclass
class Node:
    node_id: str
    kind: str
    scope: Scope
    value_type: str
    value: Any = None
    op_id: str | None = None
    input_refs: dict[str, str] = field(default_factory=dict)
    support_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    licensed: bool = False
    status: str = "PROPOSED"
    digest: str | None = None
    trace: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class ProcessEngine:
    """Recompute only the dependency descendants of changed evidence or values."""

    def __init__(self):
        self.operations: dict[str, OperationSpec] = {}
        self.nodes: dict[str, Node] = {}
        self.evidence: dict[str, dict[str, str]] = {}
        self.recompute_count: dict[str, int] = {}

    def register_evidence(self, evidence_id: str, digest: str, status: str = "VALID") -> None:
        if status not in ("VALID", "REVOKED", "EXPIRED", "DISPUTED"):
            raise ProcessError(f"invalid evidence status: {status}")
        if not evidence_id or not digest:
            raise ProcessError("evidence id and digest are required")
        self.evidence[evidence_id] = {"digest": digest, "status": status}

    def register(self, spec: OperationSpec) -> None:
        if spec.op_id in self.operations:
            raise ProcessError(f"operation already registered: {spec.op_id}")
        if set(spec.input_types) == set():
            raise ProcessError("operation must declare at least one input port")
        self.operations[spec.op_id] = spec

    def revise_operation(self, spec: OperationSpec) -> set[str]:
        if spec.op_id not in self.operations:
            raise UnknownOperation(spec.op_id)
        for node in self.nodes.values():
            if node.kind == "operation" and node.op_id == spec.op_id:
                if set(node.input_refs) != set(spec.input_types):
                    raise ProcessError(f"{spec.op_id}: revised signature changes connected ports")
                for port, ref in node.input_refs.items():
                    if self.nodes[ref].value_type != spec.input_types[port]:
                        raise ProcessError(f"{spec.op_id}.{port}: revised type breaks existing graph")
        self.operations[spec.op_id] = spec
        roots = {node_id for node_id, node in self.nodes.items()
                 if node.kind == "operation" and node.op_id == spec.op_id}
        affected = set()
        for root in roots:
            affected |= self._descendants({root})
        self._recompute(affected)
        return affected

    def add_source(
        self,
        node_id: str,
        value: Any,
        value_type: str,
        scope: Scope,
        evidence_refs: tuple[str, ...],
    ) -> None:
        self._unique(node_id)
        self._check_value_type(value, value_type)
        source_status = self._evidence_status(evidence_refs)
        licensed = source_status == "LICENSED"
        node = Node(
            node_id=node_id, kind="source", scope=scope, value_type=value_type,
            value=value, evidence_refs=tuple(evidence_refs), licensed=licensed,
            status=source_status,
            digest=self._digest({"value": value, "type": value_type, "scope": scope.key(),
                                 "evidence": evidence_refs}),
            trace={"kind": "source", "evidence_refs": list(evidence_refs)},
        )
        self.nodes[node_id] = node
        self.recompute_count[node_id] = 0

    def add_operation(
        self,
        node_id: str,
        op_id: str,
        input_refs: dict[str, str],
        scope: Scope,
        support_refs: tuple[str, ...] = (),
    ) -> None:
        self._unique(node_id)
        if op_id not in self.operations:
            raise UnknownOperation(op_id)
        spec = self.operations[op_id]
        if set(input_refs) != set(spec.input_types):
            raise ProcessError(f"{op_id}: expected ports {sorted(spec.input_types)}")
        refs = tuple(input_refs.values()) + tuple(support_refs)
        for ref in refs:
            if ref not in self.nodes:
                raise ProcessError(f"unknown dependency {ref}")
        for port, ref in input_refs.items():
            if self.nodes[ref].value_type != spec.input_types[port]:
                raise ProcessError(
                    f"{op_id}.{port}: expected {spec.input_types[port]}, got {self.nodes[ref].value_type}"
                )
        node = Node(node_id=node_id, kind="operation", scope=scope,
                    value_type=spec.output_type, op_id=op_id,
                    input_refs=dict(input_refs), support_refs=tuple(support_refs))
        self.nodes[node_id] = node
        self.recompute_count[node_id] = 0
        self._assert_acyclic()

    def revise_source(
        self, node_id: str, value: Any, evidence_refs: tuple[str, ...],
        scope: Scope | None = None,
    ) -> set[str]:
        node = self._node(node_id)
        if node.kind != "source":
            raise ProcessError(f"{node_id} is not a source")
        self._check_value_type(value, node.value_type)
        node.value = value
        if scope is not None:
            node.scope = scope
        node.evidence_refs = tuple(evidence_refs)
        node.status = self._evidence_status(node.evidence_refs)
        node.licensed = node.status == "LICENSED"
        node.error = None
        node.digest = self._digest({"value": value, "type": node.value_type,
                                    "scope": node.scope.key(), "evidence": evidence_refs})
        node.trace = {"kind": "source_revision", "evidence_refs": list(evidence_refs)}
        affected = self._descendants({node_id})
        self._recompute(affected)
        return affected

    def revoke_evidence(self, evidence_id: str, reason: str) -> set[str]:
        if evidence_id not in self.evidence:
            raise ProcessError(f"unknown evidence: {evidence_id}")
        self.evidence[evidence_id]["status"] = "REVOKED"
        affected_sources: set[str] = set()
        for node_id, node in self.nodes.items():
            if node.kind == "source" and evidence_id in node.evidence_refs:
                node.status = "REVOKED"
                node.licensed = False
                node.error = reason
                node.trace = {"kind": "evidence_revocation", "evidence_id": evidence_id,
                              "reason": reason}
                affected_sources.add(node_id)
        affected = self._descendants(affected_sources) if affected_sources else set()
        self._recompute(affected)
        return affected

    def revoke_source(self, node_id: str, reason: str) -> set[str]:
        node = self._node(node_id)
        if node.kind != "source":
            raise ProcessError(f"{node_id} is not a source")
        node.licensed = False
        node.status = "REVOKED"
        node.error = reason
        node.trace = {"kind": "revocation", "reason": reason,
                      "old_evidence_refs": list(node.evidence_refs)}
        affected = self._descendants({node_id})
        self._recompute(affected)
        return affected

    def recompute_all(self) -> list[str]:
        order = self._topological_order()
        self._recompute(set(order))
        return order

    def recompute_to(self, node_id: str) -> list[str]:
        """Recompute only the dependency ancestors needed to evaluate node_id."""
        self._node(node_id)
        needed: set[str] = set()
        stack = [node_id]
        while stack:
            current = stack.pop()
            if current in needed:
                continue
            needed.add(current)
            node = self.nodes[current]
            stack.extend(node.input_refs.values())
            stack.extend(node.support_refs)
        order = [item for item in self._topological_order() if item in needed]
        self._recompute(needed)
        return order

    def snapshot(self) -> dict[str, Any]:
        return {
            "nodes": {
                key: {
                    "kind": n.kind,
                    "status": n.status,
                    "value": n.value,
                    "value_type": n.value_type,
                    "scope": n.scope.__dict__,
                    "digest": n.digest,
                    "trace": n.trace,
                    "error": n.error,
                    "input_refs": n.input_refs,
                    "support_refs": list(n.support_refs),
                    "evidence_refs": list(n.evidence_refs),
                }
                for key, n in sorted(self.nodes.items())
            }
        }

    def _recompute(self, affected: set[str]) -> None:
        if not affected:
            return
        order = self._topological_order()
        for node_id in order:
            if node_id not in affected:
                continue
            node = self.nodes[node_id]
            if node.kind != "operation":
                continue
            self.recompute_count[node_id] += 1
            spec = self.operations[node.op_id]
            dep_ids = list(node.input_refs.values()) + list(node.support_refs)
            deps = [self.nodes[d] for d in dep_ids]
            if any(d.status == "REVOKED" for d in deps):
                node.status = "BLOCKED"
                node.value = None
                node.error = "dependency evidence was revoked"
                node.digest = None
                node.trace = {"op_id": spec.op_id, "blocked_by": dep_ids}
                continue
            if any(d.status not in ("LICENSED", "COMPUTED") for d in deps):
                node.status = "BLOCKED"
                node.value = None
                node.error = "dependency is not licensed or computed"
                node.digest = None
                node.trace = {"op_id": spec.op_id, "blocked_by": dep_ids}
                continue
            if any(d.scope.key() != node.scope.key() for d in deps):
                node.status = "BLOCKED"
                node.value = None
                node.error = "scope mismatch"
                node.digest = None
                node.trace = {"op_id": spec.op_id, "scope_mismatch": dep_ids}
                continue
            values = {port: self.nodes[ref].value for port, ref in node.input_refs.items()}
            try:
                if not spec.precondition(values):
                    raise ProcessError("operation precondition failed")
                result = spec.compute(values)
                self._check_value_type(result, spec.output_type)
                node.value = result
                node.status = "COMPUTED"
                node.error = None
                node.digest = self._digest({
                    "op": spec.op_id, "op_version": spec.version,
                    "rule": spec.rule_id, "inputs": {
                        k: self.nodes[v].digest for k, v in node.input_refs.items()
                    }, "support": [self.nodes[x].digest for x in node.support_refs],
                    "scope": node.scope.key(), "result": result,
                })
                node.trace = {
                    "op_id": spec.op_id, "op_version": spec.version,
                    "rule_id": spec.rule_id, "input_refs": node.input_refs,
                    "support_refs": list(node.support_refs),
                    "input_digests": {k: self.nodes[v].digest for k, v in node.input_refs.items()},
                    "result_digest": node.digest,
                }
            except Exception as exc:
                node.value = None
                node.status = "BLOCKED"
                node.error = str(exc)
                node.digest = None
                node.trace = {"op_id": spec.op_id, "rule_id": spec.rule_id,
                              "input_refs": node.input_refs, "failure": str(exc)}

    def _descendants(self, roots: set[str]) -> set[str]:
        result = set(roots)
        changed = True
        while changed:
            changed = False
            for node_id, node in self.nodes.items():
                deps = set(node.input_refs.values()) | set(node.support_refs)
                if node_id not in result and deps.intersection(result):
                    result.add(node_id)
                    changed = True
        return result

    def _topological_order(self) -> list[str]:
        indegree = {node_id: 0 for node_id in self.nodes}
        children = {node_id: [] for node_id in self.nodes}
        for node_id, node in self.nodes.items():
            deps = set(node.input_refs.values()) | set(node.support_refs)
            indegree[node_id] = len(deps)
            for dep in deps:
                children[dep].append(node_id)
        ready = sorted(n for n, d in indegree.items() if d == 0)
        order: list[str] = []
        while ready:
            node_id = ready.pop(0)
            order.append(node_id)
            for child in sorted(children[node_id]):
                indegree[child] -= 1
                if indegree[child] == 0:
                    ready.append(child)
                    ready.sort()
        if len(order) != len(self.nodes):
            raise GraphCycle("dependency cycle; declare a fixed-point block with invariant and termination proof")
        return order

    def _assert_acyclic(self) -> None:
        self._topological_order()

    def _unique(self, node_id: str) -> None:
        if node_id in self.nodes:
            raise ProcessError(f"duplicate node: {node_id}")

    def _node(self, node_id: str) -> Node:
        if node_id not in self.nodes:
            raise ProcessError(f"unknown node: {node_id}")
        return self.nodes[node_id]

    def _evidence_status(self, refs: tuple[str, ...]) -> str:
        if not refs:
            return "PROPOSED"
        records = [self.evidence.get(ref) for ref in refs]
        if any(record is not None and record["status"] == "REVOKED" for record in records):
            return "REVOKED"
        if all(record is not None and record["status"] == "VALID" for record in records):
            return "LICENSED"
        return "PROPOSED"

    @staticmethod
    def _check_value_type(value: Any, value_type: str) -> None:
        ok = {
            "Int": type(value) is int,
            "Bool": type(value) is bool,
            "String": type(value) is str,
            "Record": isinstance(value, dict),
            "Any": True,
        }.get(value_type, False)
        if not ok:
            raise ProcessError(f"value {value!r} does not inhabit {value_type}")

    @staticmethod
    def _digest(payload: Any) -> str:
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


def default_operations() -> list[OperationSpec]:
    """Small examples only; real domain operations live in a versioned catalog."""
    return [
        OperationSpec(
            op_id="math.add", version="1", input_types={"left": "Int", "right": "Int"},
            output_type="Int", compute=lambda x: x["left"] + x["right"],
            rule_id="integer-addition",
        ),
        OperationSpec(
            op_id="math.multiply", version="1", input_types={"left": "Int", "right": "Int"},
            output_type="Int", compute=lambda x: x["left"] * x["right"],
            rule_id="integer-multiplication",
        ),
        OperationSpec(
            op_id="decision.all_true", version="1",
            input_types={"premises": "Record"}, output_type="Bool",
            compute=lambda x: all(x["premises"].values()),
            rule_id="all-premises-required",
            precondition=lambda x: all(type(v) is bool for v in x["premises"].values()),
        ),
    ]
