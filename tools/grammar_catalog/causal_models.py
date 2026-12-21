"""Internal finite SCM probes. No bridge from an utterance to an actual cause."""

from dataclasses import asdict, dataclass
from fractions import Fraction

SCENARIOS = ("direct", "joint", "overdetermination", "preemption", "mediation",
             "interruption", "omission", "confounding", "probability")


@dataclass(frozen=True)
class Equation:
    name: str
    time: int
    op: str = "input"
    parents: tuple[str, ...] = ()


def _check(equations, context, do):
    times, inputs = {}, set()
    arity = {"input": 0, "copy": 1, "not": 1, "and": 2, "or": 2, "unless": 2}
    if type(equations) is not tuple or not equations:
        raise ValueError("Expected a nonempty ordered tuple of equations")
    for eq in equations:
        if (type(eq) is not Equation or type(eq.name) is not str or not eq.name
                or eq.name in times or type(eq.time) is not int or eq.time < 0
                or type(eq.parents) is not tuple or type(eq.op) is not str
                or arity.get(eq.op) != len(eq.parents)):
            raise ValueError("Invalid or duplicate equation")
        for parent in eq.parents:
            if type(parent) is not str or parent not in times or times[parent] >= eq.time:
                raise ValueError("Require earlier parents in topological order")
        if len(eq.parents) != len(set(eq.parents)):
            raise ValueError("Repeated parent")
        times[eq.name] = eq.time
        if eq.op == "input":
            inputs.add(eq.name)
    for values in context, do:
        if type(values) is not dict or any(type(k) is not str or type(v) is not bool
                                           for k, v in values.items()):
            raise ValueError("Expected a Boolean assignment")
    if context.keys() != inputs or not do.keys() <= times.keys():
        raise ValueError("Incomplete context, extra inputs or unknown intervention")


def solve(equations: tuple[Equation, ...], context: dict[str, bool],
          do: dict[str, bool] | None = None) -> dict[str, bool]:
    """Replace exactly the selected equations, then recompute descendants."""
    do = {} if do is None else do
    _check(equations, context, do)
    values = {}
    for eq in equations:
        args = [values[p] for p in eq.parents]
        if eq.name in do:
            value = do[eq.name]
        elif eq.op == "input":
            value = context[eq.name]
        elif eq.op == "copy":
            value = args[0]
        elif eq.op == "not":
            value = not args[0]
        elif eq.op == "and":
            value = all(args)
        elif eq.op == "or":
            value = any(args)
        else:  # unless
            value = args[0] and not args[1]
        values[eq.name] = value
    return values


def _positive_paths(equations, values, replaced=()):
    """True positive-input paths into Y. A conjunction needs both contributions."""
    paths = {}
    for eq in equations:
        parents = eq.parents
        if eq.op == "unless":
            parents = parents[:1]
        paths[eq.name] = []
        if values[eq.name]:
            if eq.op == "input" or eq.name in replaced:
                paths[eq.name].append([eq.name])
            elif eq.op != "not":
                paths[eq.name] = [p + [eq.name] for k in parents for p in paths[k]]
    return paths["Y"]


def risks(equations: tuple[Equation, ...], population: tuple[tuple[dict, int], ...]) -> dict:
    """Exact P(Y | A) and P(Y | do(A)), given explicit positive integer masses."""
    if type(population) is not tuple or not population:
        raise ValueError("Empty population")
    observed = [0, 0]
    counts = [0, 0]
    assigned = [0, 0]
    for row in population:
        if type(row) is not tuple or len(row) != 2 or type(row[1]) is not int or row[1] <= 0:
            raise ValueError("Expected a context and a positive integer mass")
        context, mass = row
        factual = solve(equations, context)
        if not {"A", "Y"} <= factual.keys():
            raise ValueError("A and Y required")
        index = int(factual["A"])
        counts[index] += mass
        observed[index] += mass * factual["Y"]
        for i in (0, 1):
            assigned[i] += mass * solve(equations, context, {"A": bool(i)})["Y"]
    off, on = (Fraction(x, sum(counts)) for x in assigned)
    return {"given_A0": str(Fraction(observed[0], counts[0])) if counts[0] else None,
            "given_A1": str(Fraction(observed[1], counts[1])) if counts[1] else None,
            "do_A0": str(off), "do_A1": str(on), "risk_difference": str(on - off)}


def _example(name):
    eq = Equation
    a, b = eq("A", 1), eq("B", 1)
    both = {"A": True, "B": True}
    simple = (({"U": False}, 1), ({"U": True}, 1))
    if name in ("direct", "confounding"):
        parent = "A" if name == "direct" else "U"
        return (eq("U", 0), eq("A", 1, "copy", ("U",)),
                eq("Y", 2, "copy", (parent,))), {"U": True}, simple
    if name == "joint":
        return (a, b, eq("Y", 2, "and", ("A", "B"))), both, ()
    if name in ("overdetermination", "preemption"):
        second = (eq("H2", 2, "copy", ("B",)) if name == "overdetermination" else
                  eq("H2", 3, "unless", ("B", "H1")))
        return (a, b, eq("H1", 2, "copy", ("A",)), second,
                eq("Y", 4, "or", ("H1", "H2"))), both, ()
    if name == "mediation":
        return (a, eq("M", 2, "copy", ("A",)),
                eq("Y", 3, "copy", ("M",))), {"A": True}, ()
    if name == "interruption":
        return (a, eq("M", 2, "copy", ("A",)), eq("Stop", 3),
                eq("Y", 4, "unless", ("M", "Stop"))), {"A": True, "Stop": True}, ()
    if name == "omission":
        return (a, eq("Hazard", 1), eq("Absent", 2, "not", ("A",)),
                eq("Y", 3, "and", ("Absent", "Hazard"))), {"A": False, "Hazard": True}, ()
    if name == "probability":
        pop = tuple(({"A": flag, "B": susceptible}, 1 if susceptible else 3)
                    for flag in (False, True) for susceptible in (False, True))
        return (a, b, eq("Y", 2, "and", ("A", "B"))), {"A": True, "B": False}, pop
    raise ValueError("Unknown scenario")


def probe(name: str) -> dict:
    """Fixed authored counterexamples only. A is a candidate, not an attribution."""
    if type(name) is not str or name not in SCENARIOS:
        raise ValueError("Unknown scenario")
    equations, context, population = _example(name)
    factual = solve(equations, context)
    intervention = {"A": not factual["A"]}
    alternative = solve(equations, context, intervention)
    probes = {}
    for k in ("A", "B", "M", "Stop"):
        if k in factual:
            for bit in (False, True):
                probes[f"{k}={int(bit)}"] = solve(equations, context, {k: bit})
    if "B" in factual:
        probes["A=0,B=0"] = solve(equations, context, {"A": False, "B": False})
    return {
        "schema": "nabt.synthetic-scm.v1", "scenario": name, "authority": "NONE",
        "world_truth": None, "responsibility": None, "cause": "A", "effect": "Y",
        "equations": [dict(asdict(eq), parents=list(eq.parents)) for eq in equations],
        "context": context, "factual": factual, "intervention": intervention,
        "counterfactual": alternative, "but_for": factual["Y"] != alternative["Y"],
        "active_paths": _positive_paths(equations, factual),
        "counterfactual_paths": _positive_paths(equations, alternative, intervention),
        "controlled_worlds": probes,
        "population": [{"context": c, "mass": m} for c, m in population],
        "risks": risks(equations, population) if population else None,
    }
