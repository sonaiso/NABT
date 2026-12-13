"""Typed, scope-aware composition law for reusable SLGE program modules.

This implementation checks structural compatibility. It does not claim a
Lean proof of semantic preservation; the resulting proof_status stays TESTED.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Mapping


class CompositionError(Exception):
    pass


@dataclass(frozen=True)
class Module:
    module_id: str
    version: str
    inputs: Mapping[str, str]
    output: str
    scope: tuple[str, ...]
    effects: FrozenSet[str] = frozenset({"PURE"})
    proof_status: str = "UNPROVED"
    children: tuple[str, ...] = ()

    def __post_init__(self):
        allowed = {"PURE", "READ", "PROPOSE", "AUTHORIZE", "WRITE", "REVOKE"}
        if not self.module_id or not self.version:
            raise CompositionError("module id and version are required")
        if not self.inputs:
            raise CompositionError("module must declare input ports")
        unknown = set(self.effects) - allowed
        if unknown:
            raise CompositionError(f"unknown effects: {sorted(unknown)}")
        if "PURE" in self.effects and len(self.effects) > 1:
            raise CompositionError("PURE cannot be combined with effectful capabilities")


def compose(after: Module, before: Module, *, granted_effects: FrozenSet[str] = frozenset({"PURE"})) -> Module:
    """Compose before -> after on the named `input` port, requiring exact scope."""
    if set(after.inputs) != {"input"}:
        raise CompositionError("composed module must expose exactly one `input` port")
    if after.inputs["input"] != before.output:
        raise CompositionError(f"type mismatch: {before.output} cannot feed {after.inputs['input']}")
    if after.scope != before.scope:
        raise CompositionError("scope mismatch blocks composition")
    effects = (before.effects - {"PURE"}) | (after.effects - {"PURE"})
    granted = set(granted_effects) - {"PURE"}
    if not effects.issubset(granted):
        raise CompositionError(f"effects require explicit grant: {sorted(effects - granted)}")
    return Module(
        module_id=f"({before.module_id}>>{after.module_id})",
        version=f"{before.version}+{after.version}",
        inputs=dict(before.inputs), output=after.output, scope=before.scope,
        effects=frozenset(effects or {"PURE"}), proof_status="TESTED",
        children=(before.module_id, after.module_id),
    )


def compose_all(modules: tuple[Module, ...], *, granted_effects: FrozenSet[str] = frozenset({"PURE"})) -> Module:
    if not modules:
        raise CompositionError("cannot compose an empty module sequence")
    result = modules[0]
    for item in modules[1:]:
        result = compose(item, result, granted_effects=granted_effects)
    return result
