"""Smooth a knot's bead polyline before it is packed for rendering (KNOTS_TUBE_PLAN).

The catalogue's beads are lattice walks: correct knots, but with square corners. Rendering them as a tube
directly gives a boxy, faceted knot. Two Chaikin corner-cutting passes round the corners while staying inside
the original polyline's convex hull. The result is the *rendered* representation; the block text keeps the
authored beads.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import pairwise

import numpy as np

from .knot import MAX_BEADS, KnotComponent, Vec3

__all__ = ["SMOOTH_ITERATIONS", "smooth_beads", "smooth_component"]

SMOOTH_ITERATIONS = 2
CLEARANCE_FACTOR = 1.5  # a non-local strand may not come closer than 1.5 tube radii


def _chaikin(points: np.ndarray, closed: bool, iterations: int) -> np.ndarray:
    """Chaikin corner cutting: a closed loop stays closed, an open curve keeps its endpoints."""
    p = points.astype(np.float64, copy=False)
    for _ in range(iterations):
        if closed:
            nxt = np.roll(p, -1, axis=0)
            loop = np.empty((2 * len(p), 3), np.float64)
            loop[0::2] = 0.75 * p + 0.25 * nxt
            loop[1::2] = 0.25 * p + 0.75 * nxt
            p = loop
        else:
            cut: list[np.ndarray] = [p[0]]
            for a, b in pairwise(p):
                cut.extend((0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b))
            cut.append(p[-1])
            p = np.asarray(cut, np.float64)
    return p


def _iterations_for(count: int, limit: int) -> int:
    """The largest number of doublings that keeps a component within the payload's bead capacity."""
    iterations = 0
    while iterations < limit and count * 2 <= MAX_BEADS:
        count *= 2
        iterations += 1
    return iterations


def _clearance(points: np.ndarray, closed: bool, radius: float, window: int) -> bool:
    """True when non-local beads stay at least ``CLEARANCE_FACTOR`` radii apart.

    ``window`` skips indices that are near along the curve: after smoothing those are neighbours on the same
    strand, not a different part of the knot. The guard is a cheap sanity check, not a topology proof.
    """
    n = len(points)
    window = max(1, min(window, n // 4))
    if n < 2 * window + 3:
        return True
    gaps = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)
    index = np.arange(n)
    distance = np.abs(index[:, None] - index[None, :])
    if closed:
        distance = np.minimum(distance, n - distance)
    gaps[distance <= window] = np.inf
    return bool(gaps.min() >= CLEARANCE_FACTOR * radius)


@lru_cache(maxsize=256)
def _smooth_cached(beads: tuple[Vec3, ...], closed: bool, radius: float, limit: int) -> tuple[Vec3, ...]:
    points = np.asarray(beads, np.float64)
    if len(points) < 3:
        return beads
    for candidate in range(_iterations_for(len(points), limit), -1, -1):
        smoothed = _chaikin(points, closed, candidate)
        if _clearance(smoothed, closed, radius, 2 ** (candidate + 2)):
            return tuple((float(x), float(y), float(z)) for x, y, z in smoothed)
    return beads


def smooth_beads(
    beads: tuple[Vec3, ...], closed: bool, radius: float, *, iterations: int = SMOOTH_ITERATIONS
) -> tuple[Vec3, ...]:
    """The rendered beads: up to ``iterations`` Chaikin passes, capped by MAX_BEADS and the clearance guard."""
    return _smooth_cached(tuple(beads), bool(closed), float(radius), int(iterations))


def smooth_component(component: KnotComponent) -> KnotComponent:
    """A copy of ``component`` with smoothed beads (its colour, closure and radius unchanged)."""
    return KnotComponent(
        beads=smooth_beads(component.beads, component.closed, component.radius),
        closed=component.closed,
        radius=component.radius,
        rgba=component.rgba,
    )
