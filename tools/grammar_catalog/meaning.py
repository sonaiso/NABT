"""Two typed relations on checked premises. No string or neural input here."""

import operator
from fractions import Fraction

OPS = {
    "GT": operator.gt,
    "GE": operator.ge,
    "LT": operator.lt,
    "LE": operator.le,
    "EQ": operator.eq,
}


def compare(op, limit, measured):
    if op not in OPS or type(limit) not in (int, Fraction):
        return "DEFER"
    if measured is None:
        return "INCOMPLETE"
    if type(measured) not in (int, Fraction):
        return "DEFER"
    return "SUFFICIENT" if OPS[op](measured, limit) else "BLOCKED"


def analogy(
    source, branch, same=True, scoped=True, source_clear=True, target_clear=True
):
    xs = (source, branch, same, scoped, source_clear, target_clear)
    if any(x is not None and type(x) is not bool for x in xs):
        return "DEFER"
    if False in xs:
        return "BLOCKED"
    return "INCOMPLETE" if None in xs else "SUFFICIENT"


def measure(op, limit, observed):
    """Inputs are value, dimension, multiplier in the canonical unit."""
    if observed is None:
        return compare(op, limit[0] * limit[2], None)
    if observed[1] != limit[1] or not limit[1] or min(observed[2], limit[2]) <= 0:
        return "DEFER"
    return compare(op, limit[0] * limit[2], observed[0] * observed[2])
