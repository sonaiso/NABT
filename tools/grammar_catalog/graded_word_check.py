"""Streaming diagnostic for one exact written type at four boundaries.

The caller retains the original token. These compact observations cannot be
used as a receipt. Both projections go through graded_surface, including its
separate replay of conditional readings. No lexicon or model selects a path.
"""
from nabt.machine import DEAD_STATE, Machine
from . import graded_segments as segments, graded_surface as surface

MODES = segments.MODES
_WASL = Machine("wasl")
_WAQF = Machine("waqf")


def _evaluate(proposal, modes):
    # The two pinned machines have exactly the same edges. Analyse once
    # using the more permissive endpoint, then check each actual boundary.
    # Even ibtida is a complete isolated path on the wasl spelling.
    cells = proposal["cells"]
    analysis = _WAQF.analyse(cells) if proposal["status"] == "PROJECTED" else None
    shapes = []
    if analysis is not None and analysis.licensed:
        shapes = [part["shape"] for part in segments.project_analysis(analysis)]
    code = proposal["code"]
    for mode in modes:
        status = proposal["status"]
        failure, blocker = code, None
        if analysis is not None:
            status = "UNLICENSED_SHAPE"
            blocker = analysis.blocking_step
            failure = analysis.failure_code
            if failure is None:
                if mode in ("wasl", "fasl") and not _WASL.final(analysis.final_state):
                    failure = "INCOMPLETE_FINAL_STATE"
                elif mode == "fasl" and segments.separator(analysis.final_state) == DEAD_STATE:
                    failure = "SEPARATOR_REJECTED"
                elif mode == "ibtida" and not (analysis.trace and analysis.trace[0].state_after != DEAD_STATE):
                    failure = "ONSET_REJECTED"
                else:
                    status = "SEGMENTED" if code == "INSTALLED_PROPOSAL" else "HYPOTHESIS"
        yield mode, {"status": status, "code": code, "failure": failure,
                     "owner_status": proposal.get("owner", {}).get("status"),
                     "first_owner_status": proposal.get("first_owner", {}).get("status"),
                     "native_verified": proposal["native_verified"],
                     "blocking_step": blocker, "pending": list(proposal["pending"]),
                     "cells": list(cells) if cells is not None else None,
                     "shapes": list(shapes) if failure is None else [], "authority": "NONE"}


def check(token):
    """Return all primary and conditional outcomes, keyed by boundary.

    SEGMENTED is a successful path on an installed Python proposal. Native
    acquisition is not run here. HYPOTHESIS includes both authored primary
    projections and conditional readings. Neither can override the owner.
    """
    result = {}
    for ending, modes in (("wasl", ("ibtida", "wasl", "fasl")), ("waqf", ("waqf",))):
        primary = surface.project(token, ending)
        for mode, row in _evaluate(primary, modes):
            result[mode] = {"primary": row, "conditional": []}
        for alternative in surface.alternatives(primary):
            for mode, row in _evaluate(alternative, modes):
                result[mode]["conditional"].append(row)
    return result
