"""SLGE v0.3 assembly: Python-like frontend -> licensed process graph runtime.

The graph is a deterministic execution trace of a bounded SLGE program. It is
not a formal Lean refinement proof, an Arabic parser, or a causal identifier.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from process_runtime import OperationSpec, ProcessEngine, Scope, default_operations
from slge import Expr, Program, Stmt, compile_source


class AssemblyError(Exception):
    pass


@dataclass
class AssemblyResult:
    result: Any
    environment: dict[str, Any]
    graph: dict[str, Any]
    control_trace: list[dict[str, Any]]
    program_digest: str
    output_node: str
    external_receipt: dict[str, Any] | None = None


def _runtime_type(ty: str) -> str:
    mapping = {"int": "Int", "bool": "Bool"}
    if ty not in mapping:
        raise AssemblyError(f"unsupported v0.3 frontend type: {ty}")
    return mapping[ty]


def _digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _operations() -> list[OperationSpec]:
    specs = default_operations()
    binary = {
        "sub": ("math.sub", lambda a, b: a - b),
        "floordiv": ("math.floordiv", lambda a, b: a // b),
        "mod": ("math.mod", lambda a, b: a % b),
    }
    for op, (op_id, fn) in binary.items():
        specs.append(OperationSpec(op_id, "1", {"left": "Int", "right": "Int"}, "Int",
                                   lambda v, fn=fn: fn(v["left"], v["right"]),
                                   f"integer-{op}",
                                   precondition=(lambda v: v["right"] != 0) if op in ("floordiv", "mod") else (lambda _: True)))
    specs.extend([
        OperationSpec("math.neg", "1", {"value": "Int"}, "Int",
                      lambda v: -v["value"], "integer-negation"),
        OperationSpec("logic.not", "1", {"value": "Bool"}, "Bool",
                      lambda v: not v["value"], "boolean-negation"),
    ])
    comparison = {
        "eq": lambda a, b: a == b, "ne": lambda a, b: a != b,
        "lt": lambda a, b: a < b, "le": lambda a, b: a <= b,
        "gt": lambda a, b: a > b, "ge": lambda a, b: a >= b,
    }
    for op, fn in comparison.items():
        for ty in ("Int", "Bool"):
            if op not in ("eq", "ne") and ty == "Bool":
                continue
            specs.append(OperationSpec(
                f"compare.{op}.{ty}", "1", {"left": ty, "right": ty}, "Bool",
                lambda v, fn=fn: fn(v["left"], v["right"]), f"comparison-{op}-{ty.lower()}"))
    for op, fn in (("and", all), ("or", any)):
        for arity in range(2, 9):
            ports = {f"arg{i}": "Bool" for i in range(arity)}
            specs.append(OperationSpec(
                f"logic.{op}.{arity}", "1", ports, "Bool",
                lambda v, fn=fn, ports=tuple(ports): fn(v[p] for p in ports),
                f"boolean-{op}-{arity}"))
    return specs


class SLGEAssembly:
    """Composes the existing compiler and process engine without side effects."""

    def __init__(self, scope: Scope, max_loop_iterations: int = 10000):
        self.scope = scope
        self.max_loop_iterations = max_loop_iterations

    def compile_and_run(
        self,
        source: str,
        inputs: dict[str, Any],
        *,
        input_labels: dict[str, str] | None = None,
        ntp_gateway: Any | None = None,
    ) -> AssemblyResult:
        program = compile_source(source, self.max_loop_iterations)
        compiled = self._compiled_inputs(program, inputs)
        program_digest = _digest({"source": source, "version": program.schema_version})
        engine = ProcessEngine()
        for spec in _operations_seeded(program):
            # _operations_seeded returns builtins plus operations needed by this frontend.
            engine.register(spec)

        program_evidence = f"program:{program_digest}"
        engine.register_evidence(program_evidence, program_digest)
        catalog_evidence = "slge-catalog:v0.3"
        engine.register_evidence(catalog_evidence, _digest(catalog_evidence))
        self._add_source(engine, "__program", program_digest, "String", program_evidence)

        rule_nodes: dict[str, str] = {}
        for spec in engine.operations.values():
            rid = f"__rule:{spec.op_id}:{spec.version}"
            rule_nodes[spec.op_id] = rid
            engine.add_source(rid, spec.rule_id, "String", self.scope, (catalog_evidence,))

        labels = input_labels or {}
        env: dict[str, str] = {}
        for name, value in compiled.items():
            eid = labels.get(name, f"fixture-input:{name}:{_digest(value)}")
            if eid not in engine.evidence:
                engine.register_evidence(eid, _digest({"input": name, "value": value}))
            node_id = f"input:{name}"
            engine.add_source(node_id, value, _runtime_type(program.inputs[name]), self.scope, (eid,))
            env[name] = node_id

        control_trace: list[dict[str, Any]] = []
        serial = 0

        def fresh(prefix: str) -> str:
            nonlocal serial
            serial += 1
            return f"{prefix}:{serial}"

        def expr_node(expr: Expr, local_env: dict[str, str]) -> str:
            if expr.op == "var":
                if expr.name not in local_env:
                    raise AssemblyError(f"unbound variable in lowered graph: {expr.name}")
                return local_env[expr.name]
            if expr.op == "const":
                node_id = fresh("const")
                self._add_source(engine, node_id, expr.value, _runtime_type(expr.ty), program_evidence)
                return node_id
            args = [expr_node(child, local_env) for child in expr.args]
            op_id = self._op_id(expr)
            node_id = fresh(f"expr:{expr.op}")
            if expr.op in ("and", "or"):
                refs = {f"arg{i}": ref for i, ref in enumerate(args)}
            elif expr.op in ("neg", "not"):
                refs = {"value": args[0]}
            else:
                refs = {"left": args[0], "right": args[1]}
            engine.add_operation(node_id, op_id, refs, self.scope,
                                 support_refs=(rule_nodes[op_id],))
            return node_id

        def assigned_names(stmts: tuple[Stmt, ...]) -> set[str]:
            found: set[str] = set()
            for stmt in stmts:
                if stmt.op == "assign" and stmt.name:
                    found.add(stmt.name)
                found |= assigned_names(stmt.body)
                found |= assigned_names(stmt.otherwise)
            return found

        def run_statements(stmts: tuple[Stmt, ...], local_env: dict[str, str]) -> None:
            for stmt in stmts:
                if stmt.op == "pass":
                    continue
                if stmt.op == "assign":
                    local_env[stmt.name] = expr_node(stmt.expr, local_env)
                    continue
                if stmt.op == "if":
                    cond_id = expr_node(stmt.expr, local_env)
                    engine.recompute_to(cond_id)
                    cond = engine.nodes[cond_id]
                    if cond.status != "COMPUTED" or type(cond.value) is not bool:
                        raise AssemblyError(f"if condition is not computed Bool: {cond.error}")
                    before = dict(local_env)
                    chosen = stmt.body if cond.value else stmt.otherwise
                    run_statements(chosen, local_env)
                    candidates = assigned_names(stmt.body + stmt.otherwise)
                    for name in sorted(candidates):
                        if name not in before and name not in local_env:
                            continue
                        selected_ref = local_env.get(name, before.get(name))
                        if selected_ref is None:
                            continue
                        ty = program.variables.get(name, "int")
                        op_id = f"control.select.{str(cond.value).lower()}.{_runtime_type(ty)}"
                        phi_id = fresh(f"phi:{name}")
                        engine.add_operation(
                            phi_id, op_id,
                            {"condition": cond_id, "value": selected_ref}, self.scope,
                            support_refs=(rule_nodes[op_id],))
                        local_env[name] = phi_id
                    control_trace.append({"kind": "if", "line": stmt.line,
                                          "condition_node": cond_id, "selected": bool(cond.value),
                                          "branch": "then" if cond.value else "else"})
                    continue
                if stmt.op == "for_range":
                    values = list(range(stmt.start, stmt.stop, stmt.step))
                    previous_loop_binding = local_env.get(stmt.loop_var)
                    control_trace.append({"kind": "bounded_range", "line": stmt.line,
                                          "iterations": len(values), "values": values})
                    for idx in values:
                        loop_node = fresh(f"loop:{stmt.loop_var}")
                        self._add_source(engine, loop_node, idx, "Int", program_evidence)
                        local_env[stmt.loop_var] = loop_node
                        run_statements(stmt.body, local_env)
                    if not values and previous_loop_binding is None:
                        local_env.pop(stmt.loop_var, None)
                    continue
                raise AssemblyError(f"unsupported lowered statement: {stmt.op}")

        run_statements(program.statements, env)
        if program.output not in env:
            raise AssemblyError("compiled output has no graph value")
        engine.recompute_all()
        out_id = env[program.output]
        out = engine.nodes[out_id]
        if out.status not in ("LICENSED", "COMPUTED"):
            raise AssemblyError(f"output is not computed: {out.status}: {out.error}")
        resolved_env = {
            name: engine.nodes[node_id].value
            for name, node_id in env.items()
            if node_id in engine.nodes
        }
        external_receipt = None
        if ntp_gateway is not None:
            # The external owner receives the actual computed output as its
            # input. Its receipt remains a separate claim from SLGE's graph.
            external_receipt = ntp_gateway.replay_integer_result(out.value, program_digest)
        return AssemblyResult(out.value, resolved_env, engine.snapshot(), control_trace,
                              program_digest, out_id, external_receipt)

    def _compiled_inputs(self, program: Program, inputs: dict[str, Any]) -> dict[str, Any]:
        if set(inputs) != set(program.inputs):
            raise AssemblyError(f"input names must be exactly {sorted(program.inputs)}")
        for name, ty in program.inputs.items():
            value = inputs[name]
            if (ty == "int" and type(value) is not int) or (ty == "bool" and type(value) is not bool):
                raise AssemblyError(f"input {name} must be exact type {ty}")
        return dict(inputs)

    def _add_source(self, engine: ProcessEngine, node_id: str, value: Any, ty: str, evidence: str) -> None:
        engine.add_source(node_id, value, ty, self.scope, (evidence,))

    @staticmethod
    def _op_id(expr: Expr) -> str:
        if expr.op in ("add", "mul"):
            return {"add": "math.add", "mul": "math.multiply"}[expr.op]
        if expr.op in ("sub", "floordiv", "mod"):
            return f"math.{expr.op}"
        if expr.op == "neg":
            return "math.neg"
        if expr.op == "not":
            return "logic.not"
        if expr.op in ("and", "or"):
            return f"logic.{expr.op}.{len(expr.args)}"
        if expr.op in ("eq", "ne", "lt", "le", "gt", "ge"):
            return f"compare.{expr.op}.{_runtime_type(expr.args[0].ty)}"
        raise AssemblyError(f"no catalog mapping for expression operator {expr.op}")


def _operations_seeded(program: Program) -> list[OperationSpec]:
    all_specs = _operations()
    by_id = {spec.op_id: spec for spec in all_specs}
    required: set[str] = set()

    def visit_expr(expr: Expr) -> None:
        if expr.op not in ("const", "var"):
            required.add(SLGEAssembly._op_id(expr))
        for child in expr.args:
            visit_expr(child)

    def visit_statements(stmts: tuple[Stmt, ...]) -> None:
        for stmt in stmts:
            if stmt.expr:
                visit_expr(stmt.expr)
            if stmt.op == "if":
                names = _assigned_names(stmt.body + stmt.otherwise)
                for name in names:
                    ty = _runtime_type(program.variables.get(name, "int"))
                    required.add(f"control.select.true.{ty}")
                    required.add(f"control.select.false.{ty}")
            visit_statements(stmt.body)
            visit_statements(stmt.otherwise)

    visit_statements(program.statements)
    for ty in ("Int", "Bool"):
        for truth in ("true", "false"):
            expected = truth == "true"
            op_id = f"control.select.{truth}.{ty}"
            by_id[op_id] = OperationSpec(
                op_id, "1", {"condition": "Bool", "value": ty}, ty,
                lambda v: v["value"], f"phi-select-{truth}-{ty.lower()}",
                precondition=lambda v, expected=expected: v["condition"] is expected)
    missing = required - set(by_id)
    if missing:
        raise AssemblyError(f"no registered operation specs: {sorted(missing)}")
    return [by_id[op_id] for op_id in sorted(required)]


def _assigned_names(stmts: tuple[Stmt, ...]) -> set[str]:
    names: set[str] = set()
    for stmt in stmts:
        if stmt.op == "assign" and stmt.name:
            names.add(stmt.name)
        names |= _assigned_names(stmt.body)
        names |= _assigned_names(stmt.otherwise)
    return names
