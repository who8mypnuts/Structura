"""Smoothing a knot's bead polyline before it is packed for rendering (KNOTS_TUBE_PLAN Task 2)."""

from __future__ import annotations

import numpy as np

from structura.core.scene.knot import MAX_BEADS, KnotComponent
from structura.core.scene.knot_smooth import SMOOTH_ITERATIONS, smooth_beads, smooth_component

SQUARE = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0))
OPEN = ((0.0, 0.0, 0.0), (0.5, 0.2, 0.0), (1.0, 0.0, 0.0))


def test_two_passes_double_a_closed_loop_twice_and_move_its_corners() -> None:
    smoothed = smooth_beads(SQUARE, True, 0.05)
    assert len(smoothed) == len(SQUARE) * 2**SMOOTH_ITERATIONS
    assert smoothed[0] != SQUARE[0]
    assert np.allclose(smoothed[0], (0.375, 0.0, 0.0), atol=1e-12)


def test_an_open_curve_keeps_its_endpoints() -> None:
    smoothed = smooth_beads(OPEN, False, 0.05)
    assert smoothed[0] == OPEN[0]
    assert smoothed[-1] == OPEN[-1]
    assert len(smoothed) > len(OPEN)


def test_the_capacity_limit_stops_the_doubling() -> None:
    beads = tuple((float(i), 0.0, 0.0) for i in range(600))
    smoothed = smooth_beads(beads, False, 0.001)
    assert len(smoothed) <= MAX_BEADS
    assert len(smoothed) == 600  # 600 -> 1200 would exceed the 1024-bead payload


def test_the_clearance_guard_falls_back_to_the_authored_beads() -> None:
    # A square whose non-adjacent diagonal (sqrt(2)) is far below the tube diameter (20): every pass fails.
    assert smooth_beads(SQUARE, True, 10.0) == SQUARE


def test_smooth_component_keeps_the_closure_radius_and_colour() -> None:
    component = KnotComponent(beads=SQUARE, closed=True, radius=0.03, rgba=(1.0, 0.0, 0.0, 1.0))
    smoothed = smooth_component(component)
    assert smoothed.closed is True
    assert smoothed.radius == 0.03
    assert smoothed.rgba == (1.0, 0.0, 0.0, 1.0)
    assert smoothed.beads == smooth_beads(SQUARE, True, 0.03)
