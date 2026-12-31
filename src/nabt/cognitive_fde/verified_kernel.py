"""Pure FDE kernel whose accepted Python AST is embedded and checked in Lean.

Inputs are validated finite trees and pairs of actual booleans. Validation,
ledger assembly and Python's interpreter are explicit external trust boundaries.
"""

def neg(value):
    return (value[1], value[0])


def conj(left, right):
    return (left[0] and right[0], left[1] or right[1])


def disj(left, right):
    return (left[0] or right[0], left[1] and right[1])


def fold(tree, environment, on_not, on_and, on_or):
    tag = tree[0]
    if tag == "atom":
        return environment[tree[1]]
    if tag == "not":
        return on_not(fold(tree[1], environment, on_not, on_and, on_or))
    if tag == "and":
        return on_and(fold(tree[1], environment, on_not, on_and, on_or),
                      fold(tree[2], environment, on_not, on_and, on_or))
    if tag == "or":
        return on_or(fold(tree[1], environment, on_not, on_and, on_or),
                     fold(tree[2], environment, on_not, on_and, on_or))
    raise ValueError("unknown formula constructor")


def evaluate(tree, environment):
    return fold(tree, environment, neg, conj, disj)


def clean(value):
    return value[0] and not value[1]


def all_clean(values):
    if not values:
        return True
    return clean(values[0]) and all_clean(values[1:])


def alternatives_ready(plans):
    if not plans:
        return False
    return all_clean(plans[0]) or alternatives_ready(plans[1:])


def goal_complete(value, plans, current, verified):
    return current and verified and clean(value) and alternatives_ready(plans)
