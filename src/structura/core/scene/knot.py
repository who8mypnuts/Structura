"""The knot object model (KNOTS_TAB_PLAN §5.1, Phases 0–2): a knot is one or more bead polylines.

A component is a closed or open polyline of beads with a tube radius and a colour. The builder stores one
component's geometry in one row of the scene's knot payload table (``KNOT_AUX_STRIDE`` floats: the bead count,
3 floats per bead, the closure flag and the tube radius) — the same row the renderer, the tessellator and the
emitters read (KNOTS_TAB_PLAN Phase 1).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Vec3 = tuple[float, float, float]

__all__ = ["KNOT_AUX_STRIDE", "MAX_BEADS", "Knot", "KnotComponent", "Vec3", "beads_of", "closed_of", "payload",
           "radius_of"]  # fmt: skip

# A payload row: bead count (0), 3 floats per bead, then the closure flag and the tube radius.
MAX_BEADS = 1024
KNOT_AUX_STRIDE = 1 + 3 * MAX_BEADS + 2


@dataclass(frozen=True)
class KnotComponent:
    """One knot component: a bead polyline closed or open, with a tube radius and a colour.

    Attributes:
        beads: The bead positions in scene units, in the knot's own frame.
        closed: Whether the polyline closes into a loop.
        radius: The tube radius in scene units.
        rgba: The colour of the component as (red, green, blue, alpha).
    """

    beads: tuple[Vec3, ...]
    closed: bool = True
    radius: float = 0.02
    rgba: tuple[float, ...] = (0.8, 0.2, 0.2, 1.0)


@dataclass(frozen=True)
class Knot:
    """A named knot: one or more components (a knot may be a link of several of them).

    Attributes:
        name: The catalogue or block name.
        doc: One line on what the knot is (empty for a script's 'knot NAME { … }' block).
        components: Its components in order.
    """

    name: str
    doc: str
    components: tuple[KnotComponent, ...]


def payload(component: KnotComponent) -> np.ndarray:
    """The knot payload row of one component (float32, ``KNOT_AUX_STRIDE`` floats).

    Args:
        component: The component to pack.

    Returns:
        The payload row: ``[bead count, x y z … (per bead), closed, radius]``.

    Raises:
        ValueError: The component has no beads or more beads than a payload row holds.
    """
    n = len(component.beads)
    if not 0 < n <= MAX_BEADS:
        raise ValueError(f"a knot component holds 1 to {MAX_BEADS} beads (got {n})")
    row = np.zeros(KNOT_AUX_STRIDE, np.float32)
    row[0] = n
    for i, (x, y, z) in enumerate(component.beads):
        row[1 + 3 * i], row[2 + 3 * i], row[3 + 3 * i] = x, y, z
    row[3 * n + 1], row[3 * n + 2] = float(component.closed), component.radius
    return row


def beads_of(row: np.ndarray) -> tuple[Vec3, ...]:
    """The beads of a payload row (the positions ``payload`` wrote).

    Args:
        row: A knot payload row.

    Returns:
        The bead positions in the component's own frame.
    """
    n = int(row[0])
    return tuple((float(row[1 + 3 * i]), float(row[2 + 3 * i]), float(row[3 + 3 * i])) for i in range(n))


def closed_of(row: np.ndarray) -> bool:
    """Whether a payload row's polyline closes into a loop."""
    return bool(int(row[3 * int(row[0]) + 1]))


def radius_of(row: np.ndarray) -> float:
    """The tube radius of a payload row."""
    return float(row[3 * int(row[0]) + 2])
