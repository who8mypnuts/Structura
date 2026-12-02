"""Static per-rule bounds used for capacity planning (children, scene events and output rows per rule
application: a knot[NAME] writes one row per component)."""

from __future__ import annotations

import numpy as np

from ..lang.compile.program import RuleProgram
from ..lang.compile.setops import SetOp

RULE_CUSTOM, RULE_AMBIGUOUS = 0, 1


def _own(program: RuleProgram, r: int) -> tuple[int, int, int]:
    """(children, events, rows) of one application of a custom rule (a custom rule emits no row itself)."""
    start, count = program.rule_act[r]
    children = events = 0
    for a in range(start, start + count):
        if program.act_kind[a] == 1:
            events += int(program.setop_code[program.act_setop[a]] == SetOp.EVENT)
            continue
        lstart, nloops = program.act_loops[a]
        product = 1
        for k in range(lstart, lstart + nloops):
            product *= max(1, int(program.loop_reps[k]))
        children += product
    return children, events, 0


def _rows(program: RuleProgram, r: int) -> int:
    """The output rows one application of a primitive rule writes (a knot's components, else one)."""
    return max(1, int(program.rule_knot_count[r]))


def application_limits(program: RuleProgram) -> np.ndarray:
    """int64[R, 3]: worst-case (children, events, output rows) of applying each rule (retirement and ambiguity
    included)."""
    n = len(program.rule_kind)
    memo: dict[int, tuple[int, int, int]] = {}

    def visit(r: int, stack: frozenset[int]) -> tuple[int, int, int]:
        if r in memo:
            return memo[r]
        if r in stack:
            return (0, 0, 0)
        stack = stack | {r}
        kind = program.rule_kind[r]
        if kind == RULE_AMBIGUOUS:
            start, count = program.rule_alt[r]
            parts = [visit(int(program.alts[k]), stack) for k in range(start, start + count)]
            result = (max(p[0] for p in parts), max(p[1] for p in parts), max(p[2] for p in parts))
        elif kind == RULE_CUSTOM:
            result = _own(program, r)
            if program.rule_retire[r] >= 0:
                retired = visit(int(program.rule_retire[r]), stack)
                result = tuple(max(a, b) for a, b in zip(result, retired, strict=True))  # type: ignore[assignment]
        else:
            result = (0, 0, _rows(program, r))
        memo[r] = result
        return result

    return np.asarray([visit(r, frozenset()) for r in range(n)], np.int64).reshape(n, 3)
