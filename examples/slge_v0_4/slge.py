"""SLGE algebraic language reference compiler and interpreter.

The Python AST is used only as a parser. User code is never eval'd or exec'd.
Supported language: typed declarations, assignments, arithmetic/boolean expressions,
if/else, and statically bounded range loops.
"""
from __future__ import annotations

import ast
import json
from dataclasses import asdict, dataclass, field
from typing import Any


class SLGEError(Exception):
    pass


class ParseError(SLGEError):
    pass


class TypeCheckError(SLGEError):
    pass


class ContractViolation(SLGEError):
    pass


@dataclass(frozen=True)
class Expr:
    node_id: int
    op: str
    ty: str
    args: tuple["Expr", ...] = ()
    value: Any = None
    name: str | None = None
    line: int | None = None


@dataclass(frozen=True)
class Stmt:
    op: str
    name: str | None = None
    ty: str | None = None
    expr: Expr | None = None
    body: tuple["Stmt", ...] = ()
    otherwise: tuple["Stmt", ...] = ()
    loop_var: str | None = None
    start: int | None = None
    stop: int | None = None
    step: int | None = None
    line: int | None = None


@dataclass
class Program:
    schema_version: str
    inputs: dict[str, str]
    variables: dict[str, str]
    statements: tuple[Stmt, ...]
    output: str
    output_type: str
    max_loop_iterations: int

    def as_dict(self) -> dict[str, Any]:
        nodes: dict[int, dict[str, Any]] = {}

        def collect_expr(e: Expr) -> None:
            for child in e.args:
                collect_expr(child)
            nodes[e.node_id] = {
                "id": e.node_id, "op": e.op, "type": e.ty,
                "value": e.value, "name": e.name, "line": e.line,
                "args": [a.node_id for a in e.args],
            }

        def stmt_dict(s: Stmt) -> dict[str, Any]:
            if s.expr:
                collect_expr(s.expr)
            return {
                "op": s.op, "name": s.name, "type": s.ty,
                "expr": s.expr.node_id if s.expr else None,
                "body": [stmt_dict(x) for x in s.body],
                "otherwise": [stmt_dict(x) for x in s.otherwise],
                "loop_var": s.loop_var, "start": s.start,
                "stop": s.stop, "step": s.step, "line": s.line,
            }

        return {
            "schema_version": self.schema_version,
            "algebra": {
                "carrier": ["Int", "Bool"],
                "operators": ["add", "sub", "mul", "floordiv", "mod", "neg",
                              "eq", "ne", "lt", "le", "gt", "ge", "and", "or", "not"],
                "control": ["if", "bounded_range"],
            },
            "inputs": self.inputs,
            "variables": self.variables,
            "statements": [stmt_dict(s) for s in self.statements],
            "nodes": [nodes[k] for k in sorted(nodes)],
            "output": {"name": self.output, "type": self.output_type},
            "max_loop_iterations": self.max_loop_iterations,
        }


class Compiler:
    def __init__(self, max_loop_iterations: int = 10000):
        if max_loop_iterations < 0:
            raise ValueError("max_loop_iterations must be nonnegative")
        self.max_loop_iterations = max_loop_iterations
        self.next_node_id = 0
        self.types: dict[str, str] = {}
        self.inputs: dict[str, str] = {}
        self.assigned: set[str] = set()

    def compile(self, source: str) -> Program:
        try:
            tree = ast.parse(source, mode="exec")
        except SyntaxError as e:
            raise ParseError(f"syntax error at line {e.lineno}: {e.msg}") from e
        if not tree.body:
            raise ParseError("empty program")

        for item in tree.body:
            if not isinstance(item, ast.AnnAssign):
                continue
            if not isinstance(item.target, ast.Name):
                raise ParseError("typed declaration target must be a variable name")
            name, ty = item.target.id, self._type_name(item.annotation)
            is_input = self._is_input_annotation(item.annotation)
            if name in self.types:
                raise TypeCheckError(f"duplicate declaration: {name}")
            self.types[name] = ty
            if is_input and item.value is not None:
                raise TypeCheckError(f"input {name} cannot have an initializer")
            if is_input and name == "result":
                raise TypeCheckError("result cannot be an input")
            if is_input:
                self.inputs[name] = ty

        self.assigned = set(self.inputs)

        statements: list[Stmt] = []
        for item in tree.body:
            if isinstance(item, ast.AnnAssign):
                name = item.target.id
                if item.value is not None:
                    expr = self._expr(item.value, self.types)
                    self._expect(expr.ty, self.types[name], item.lineno, "initializer")
                    statements.append(Stmt("assign", name=name, ty=self.types[name],
                                           expr=expr, line=item.lineno))
                    self.assigned.add(name)
            else:
                statements.append(self._stmt(item, self.types))

        if "result" not in self.types:
            raise TypeCheckError("declare result with an explicit type")
        if "result" in self.inputs:
            raise TypeCheckError("result cannot be an input")
        if "result" not in self.assigned:
            raise TypeCheckError("result is not definitely assigned on every path")
        return Program("0.1", dict(self.inputs), dict(self.types), tuple(statements),
                       "result", self.types["result"], self.max_loop_iterations)

    def _type_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name) and node.id in ("int", "bool"):
            return node.id
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "Input":
            target = node.slice
            if isinstance(target, ast.Name) and target.id in ("int", "bool"):
                return target.id
        raise TypeCheckError("only int and bool types are supported")

    def _is_input_annotation(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "Input"

    def _new(self, op: str, ty: str, args=(), value=None, name=None, line=None) -> Expr:
        node_id = self.next_node_id
        self.next_node_id += 1
        return Expr(node_id, op, ty, tuple(args), value, name, line)

    def _expect(self, actual: str, expected: str, line: int | None, context: str) -> None:
        if actual != expected:
            raise TypeCheckError(f"line {line}: {context} expects {expected}, got {actual}")

    def _expr(self, n: ast.AST, env: dict[str, str]) -> Expr:
        line = getattr(n, "lineno", None)
        if isinstance(n, ast.Constant) and type(n.value) in (int, bool):
            return self._new("const", "bool" if type(n.value) is bool else "int",
                             value=n.value, line=line)
        if isinstance(n, ast.Name):
            if n.id not in env:
                raise TypeCheckError(f"line {line}: undeclared variable {n.id}")
            if n.id not in self.assigned:
                raise TypeCheckError(f"line {line}: variable {n.id} may be read before assignment")
            return self._new("var", env[n.id], name=n.id, line=line)
        if isinstance(n, ast.UnaryOp):
            arg = self._expr(n.operand, env)
            if isinstance(n.op, ast.USub):
                self._expect(arg.ty, "int", line, "unary minus")
                return self._new("neg", "int", [arg], line=line)
            if isinstance(n.op, ast.Not):
                self._expect(arg.ty, "bool", line, "not")
                return self._new("not", "bool", [arg], line=line)
            raise ParseError(f"line {line}: unsupported unary operator")
        if isinstance(n, ast.BinOp):
            ops = {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul",
                   ast.FloorDiv: "floordiv", ast.Mod: "mod"}
            op = next((v for k, v in ops.items() if isinstance(n.op, k)), None)
            if op is None:
                raise ParseError(f"line {line}: unsupported arithmetic operator")
            left, right = self._expr(n.left, env), self._expr(n.right, env)
            self._expect(left.ty, "int", line, op)
            self._expect(right.ty, "int", line, op)
            if op in ("floordiv", "mod") and right.op == "const" and right.value == 0:
                raise ContractViolation(f"line {line}: divisor is statically zero")
            return self._new(op, "int", [left, right], line=line)
        if isinstance(n, ast.BoolOp):
            op = "and" if isinstance(n.op, ast.And) else "or" if isinstance(n.op, ast.Or) else None
            if op is None:
                raise ParseError(f"line {line}: unsupported boolean operator")
            args = [self._expr(x, env) for x in n.values]
            for x in args:
                self._expect(x.ty, "bool", line, op)
            return self._new(op, "bool", args, line=line)
        if isinstance(n, ast.Compare):
            if len(n.ops) != 1 or len(n.comparators) != 1:
                raise ParseError(f"line {line}: chained comparisons are not supported")
            ops = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt",
                   ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}
            op = next((v for k, v in ops.items() if isinstance(n.ops[0], k)), None)
            if op is None:
                raise ParseError(f"line {line}: unsupported comparison")
            left, right = self._expr(n.left, env), self._expr(n.comparators[0], env)
            self._expect(right.ty, left.ty, line, "comparison")
            if op not in ("eq", "ne") and left.ty != "int":
                raise TypeCheckError(f"line {line}: ordered comparison requires int")
            return self._new(op, "bool", [left, right], line=line)
        raise ParseError(f"line {line}: unsupported expression {type(n).__name__}")

    def _stmt(self, n: ast.stmt, env: dict[str, str]) -> Stmt:
        line = getattr(n, "lineno", None)
        if isinstance(n, ast.Assign):
            if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name):
                raise ParseError(f"line {line}: assignment target must be one variable")
            name = n.targets[0].id
            if name not in env:
                raise TypeCheckError(f"line {line}: declare {name} with a type first")
            expr = self._expr(n.value, env)
            self._expect(expr.ty, env[name], line, f"assignment to {name}")
            self.assigned.add(name)
            return Stmt("assign", name=name, ty=env[name], expr=expr, line=line)
        if isinstance(n, ast.If):
            cond = self._expr(n.test, env)
            self._expect(cond.ty, "bool", line, "if condition")
            before = dict(env)
            assigned_before = set(self.assigned)
            left_env, right_env = dict(env), dict(env)
            self.assigned = set(assigned_before)
            body = tuple(self._stmt(x, left_env) for x in n.body)
            left_assigned = set(self.assigned)
            self.assigned = set(assigned_before)
            otherwise = tuple(self._stmt(x, right_env) for x in n.orelse)
            right_assigned = set(self.assigned)
            if left_env != right_env:
                raise TypeCheckError(f"line {line}: if/else branches must leave the same declared variable types")
            env.clear()
            env.update(left_env)
            self.assigned = left_assigned & right_assigned
            return Stmt("if", expr=cond, body=body, otherwise=otherwise, line=line)
        if isinstance(n, ast.For):
            if not isinstance(n.target, ast.Name) or not isinstance(n.iter, ast.Call):
                raise ParseError(f"line {line}: only for i in range(constant bounds) is supported")
            if not isinstance(n.iter.func, ast.Name) or n.iter.func.id != "range":
                raise ParseError(f"line {line}: only range loops are supported")
            if n.iter.keywords or not 1 <= len(n.iter.args) <= 3:
                raise ParseError(f"line {line}: range accepts 1 to 3 positional constants")
            vals = []
            for arg in n.iter.args:
                if not isinstance(arg, ast.Constant) or type(arg.value) is not int:
                    raise TypeCheckError(f"line {line}: range bounds must be integer constants")
                vals.append(arg.value)
            if len(vals) == 1:
                start, stop, step = 0, vals[0], 1
            elif len(vals) == 2:
                start, stop, step = vals[0], vals[1], 1
            else:
                start, stop, step = vals
            if step == 0:
                raise ContractViolation(f"line {line}: range step cannot be zero")
            count = len(range(start, stop, step))
            if count > self.max_loop_iterations:
                raise ContractViolation(f"line {line}: loop bound {count} exceeds configured maximum")
            loop_var = n.target.id
            pre = dict(env)
            assigned_pre = set(self.assigned)
            body_env = dict(env)
            body_env[loop_var] = "int"
            self.assigned = set(assigned_pre) | {loop_var}
            body = tuple(self._stmt(x, body_env) for x in n.body)
            body_assigned = set(self.assigned)
            # A loop can execute zero times; it cannot introduce possibly uninitialized variables.
            if any(k not in pre and k != loop_var for k in body_env):
                raise TypeCheckError(f"line {line}: loop body cannot introduce variables")
            for k, v in pre.items():
                if k in body_env and body_env[k] != v:
                    raise TypeCheckError(f"line {line}: loop changes type of {k}")
            env.update(pre)
            self.assigned = body_assigned if count > 0 else assigned_pre
            if loop_var not in pre:
                self.assigned.discard(loop_var)
            return Stmt("for_range", body=body, loop_var=loop_var,
                        start=start, stop=stop, step=step, line=line)
        if isinstance(n, ast.Pass):
            return Stmt("pass", line=line)
        raise ParseError(f"line {line}: unsupported statement {type(n).__name__}")

    def _assigns(self, s: Stmt, name: str) -> bool:
        if s.op == "assign" and s.name == name:
            return True
        if s.op == "if":
            return any(self._assigns(x, name) for x in s.body + s.otherwise)
        if s.op == "for_range":
            return any(self._assigns(x, name) for x in s.body)
        return False


def _eval_expr(e: Expr, env: dict[str, Any]) -> Any:
    if e.op == "const":
        return e.value
    if e.op == "var":
        if e.name not in env:
            raise ContractViolation(f"line {e.line}: uninitialized variable {e.name}")
        return env[e.name]
    xs = [_eval_expr(a, env) for a in e.args]
    if e.op == "add": return xs[0] + xs[1]
    if e.op == "sub": return xs[0] - xs[1]
    if e.op == "mul": return xs[0] * xs[1]
    if e.op == "floordiv":
        if xs[1] == 0: raise ContractViolation(f"line {e.line}: divisor is zero")
        return xs[0] // xs[1]
    if e.op == "mod":
        if xs[1] == 0: raise ContractViolation(f"line {e.line}: divisor is zero")
        return xs[0] % xs[1]
    if e.op == "neg": return -xs[0]
    if e.op == "not": return not xs[0]
    if e.op == "and": return all(xs)
    if e.op == "or": return any(xs)
    if e.op == "eq": return xs[0] == xs[1]
    if e.op == "ne": return xs[0] != xs[1]
    if e.op == "lt": return xs[0] < xs[1]
    if e.op == "le": return xs[0] <= xs[1]
    if e.op == "gt": return xs[0] > xs[1]
    if e.op == "ge": return xs[0] >= xs[1]
    raise ContractViolation(f"unknown graph operation {e.op}")


def execute(program: Program, inputs: dict[str, Any]) -> dict[str, Any]:
    if set(inputs) != set(program.inputs):
        raise ContractViolation(f"input names must be exactly {sorted(program.inputs)}")
    env: dict[str, Any] = {}
    for name, ty in program.inputs.items():
        value = inputs[name]
        if (ty == "int" and type(value) is not int) or (ty == "bool" and type(value) is not bool):
            raise ContractViolation(f"input {name} must have type {ty}")
        env[name] = value

    def run(stmts: tuple[Stmt, ...]) -> None:
        for s in stmts:
            if s.op == "assign":
                env[s.name] = _eval_expr(s.expr, env)
            elif s.op == "if":
                run(s.body if _eval_expr(s.expr, env) else s.otherwise)
            elif s.op == "for_range":
                for i in range(s.start, s.stop, s.step):
                    env[s.loop_var] = i
                    run(s.body)
            elif s.op == "pass":
                continue
            else:
                raise ContractViolation(f"unknown statement operation {s.op}")

    run(program.statements)
    if program.output not in env:
        raise ContractViolation("output was not assigned on this execution path")
    result = env[program.output]
    if (program.output_type == "int" and type(result) is not int) or (
        program.output_type == "bool" and type(result) is not bool
    ):
        raise ContractViolation("runtime output violates declared type")
    return {"result": result, "environment": env, "graph": program.as_dict()}


def compile_source(source: str, max_loop_iterations: int = 10000) -> Program:
    return Compiler(max_loop_iterations=max_loop_iterations).compile(source)


def run_source(source: str, inputs: dict[str, Any], max_loop_iterations: int = 10000) -> dict[str, Any]:
    return execute(compile_source(source, max_loop_iterations), inputs)


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Compile and run the SLGE algebraic language subset")
    parser.add_argument("file")
    parser.add_argument("--inputs", default="{}")
    parser.add_argument("--graph", action="store_true")
    args = parser.parse_args()
    with open(args.file, encoding="utf-8") as f:
        program = compile_source(f.read())
    if args.graph:
        print(json.dumps(program.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(execute(program, json.loads(args.inputs)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
