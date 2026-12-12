"""Executable SLGE-AR Core v0.1 for a deliberately closed Arabic token grammar.

Lean proves the normalized-token parser round trip and compiler/interpreter
equivalence in ``formal/Nabt/SLGECore.lean``.  This Python lexer is tested for
conformance examples, but UTF-8 tokenization and arbitrary Arabic prose are not
covered by that Lean theorem.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import TypeAlias


Token: TypeAlias = tuple[str, str]
_LEX = re.compile(r"\d+|[A-Za-z_][A-Za-z_0-9]*|[\u0600-\u06FF]+|[+<:=;]")
_KEYWORDS = {
    "تخطى": "skip",
    "عيّن": "assign",
    "اجمع": "plus",
    "أقل": "less",
    "إذا": "if",
    "إذن": "then",
    "وإلا": "else",
    "كرر": "repeat",
    "مرات": "times",
}


class ParseError(ValueError):
    pass


def tokenize(source: str) -> list[Token]:
    """Tokenize the declared source grammar; reject every unrecognized byte/char."""
    out: list[Token] = []
    pos = 0
    while pos < len(source):
        if source[pos].isspace():
            pos += 1
            continue
        match = _LEX.match(source, pos)
        if match is None:
            raise ParseError(f"unexpected character at offset {pos}")
        text = match.group(0)
        pos = match.end()
        if text.isdecimal():
            out.append(("num", str(int(text))))
        elif text in _KEYWORDS:
            out.append((_KEYWORDS[text], text))
        elif text in {"+", "<", "=", ";", ":"}:
            out.append(({"+": "plus", "<": "less", "=": "equals", ";": "semi", ":": "colon"}[text], text))
        else:
            out.append(("ident", text))
    return out


@dataclass(frozen=True)
class Expr:
    op: str
    value: int | str | None = None
    left: Expr | None = None
    right: Expr | None = None


@dataclass(frozen=True)
class Stmt:
    op: str
    name: str | None = None
    expr: Expr | None = None
    yes: Stmt | None = None
    no: Stmt | None = None
    count: int | None = None
    body: Stmt | None = None


@dataclass(frozen=True)
class Graph:
    op: str
    name: str | None = None
    expr: Expr | None = None
    yes: Graph | None = None
    no: Graph | None = None
    count: int | None = None
    body: Graph | None = None


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0

    def take(self, kind: str) -> str:
        if self.i >= len(self.tokens) or self.tokens[self.i][0] != kind:
            got = "EOF" if self.i >= len(self.tokens) else self.tokens[self.i][0]
            raise ParseError(f"expected {kind}, got {got}")
        value = self.tokens[self.i][1]
        self.i += 1
        return value

    def expr(self) -> Expr:
        kind, value = self.tokens[self.i] if self.i < len(self.tokens) else ("EOF", "")
        if kind == "num":
            self.i += 1
            return Expr("nat", int(value))
        if kind in {"plus", "less"}:
            self.i += 1
            return Expr(kind, left=self.expr(), right=self.expr())
        raise ParseError(f"expected expression, got {kind}")

    def stmt(self) -> Stmt:
        kind = self.tokens[self.i][0] if self.i < len(self.tokens) else "EOF"
        if kind == "skip":
            self.i += 1
            return Stmt("skip")
        if kind == "assign":
            self.i += 1
            name = self.take("ident")
            self.take("equals")
            expr = self.expr()
            self.take("semi")
            return Stmt("assign", name=name, expr=expr)
        if kind == "if":
            self.i += 1
            condition = self.expr()
            self.take("then")
            yes = self.stmt()
            self.take("else")
            return Stmt("branch", expr=condition, yes=yes, no=self.stmt())
        if kind == "repeat":
            self.i += 1
            count = int(self.take("num"))
            self.take("times")
            return Stmt("bounded_loop", count=count, body=self.stmt())
        raise ParseError(f"expected statement, got {kind}")


def parse(source: str) -> Stmt:
    parser = Parser(tokenize(source))
    result = parser.stmt()
    if parser.i != len(parser.tokens):
        raise ParseError("trailing tokens")
    return result


def compile_graph(stmt: Stmt) -> Graph:
    if stmt.op == "skip":
        return Graph("halt")
    if stmt.op == "assign":
        return Graph("write", name=stmt.name, expr=stmt.expr)
    if stmt.op == "branch":
        assert stmt.expr and stmt.yes and stmt.no
        return Graph("choose", expr=stmt.expr, yes=compile_graph(stmt.yes), no=compile_graph(stmt.no))
    if stmt.op == "bounded_loop":
        assert stmt.count is not None and stmt.body
        return Graph("repeat_fuel", count=stmt.count, body=compile_graph(stmt.body))
    raise ParseError(f"unsupported statement: {stmt.op}")


def eval_expr(expr: Expr, env: dict[str, int]) -> int:
    if expr.op == "nat":
        assert isinstance(expr.value, int)
        return expr.value
    assert expr.left and expr.right
    left, right = eval_expr(expr.left, env), eval_expr(expr.right, env)
    if expr.op == "plus":
        return left + right
    if expr.op == "less":
        return int(left < right)
    raise ParseError(f"unsupported expression: {expr.op}")


def execute(graph: Graph, env: dict[str, int] | None = None) -> dict[str, int]:
    state = dict(env or {})
    if graph.op == "halt":
        return state
    if graph.op == "write":
        assert graph.name is not None and graph.expr
        state[graph.name] = eval_expr(graph.expr, state)
        return state
    if graph.op == "choose":
        assert graph.expr and graph.yes and graph.no
        return execute(graph.yes if eval_expr(graph.expr, state) != 0 else graph.no, state)
    if graph.op == "repeat_fuel":
        assert graph.count is not None and graph.body
        for _ in range(graph.count):
            state = execute(graph.body, state)
        return state
    raise ParseError(f"unsupported graph node: {graph.op}")


def compile_source(source: str) -> Graph:
    return compile_graph(parse(source))
