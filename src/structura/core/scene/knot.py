"""The knot object model (KNOTS_TAB_PLAN §5.1, Phases 0–2): a knot is one or more bead polylines.

A component is a closed or open polyline of beads with a tube radius and an optional colour. The builder stores
one component's geometry in one row of the scene's knot payload table (``KNOT_AUX_STRIDE`` floats: the bead count,
3 floats per bead, the closure flag and the tube radius) — the same row the renderer, the tessellator and the
emitters read (KNOTS_TAB_PLAN Phase 1). A component's own colour is packed next to the payload (``colour_row``) and
becomes that scene row's ``rgba``; without one the row takes the state's colour, like every other primitive.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Vec3 = tuple[float, float, float]

__all__ = ["KNOT_AUX_STRIDE", "MAX_BEADS", "Knot", "KnotComponent", "Vec3", "beads_of", "closed_of", "colour_row",
           "payload", "radius_of"]  # fmt: skip

# A payload row: bead count (0), 3 floats per bead, then the closure flag and the tube radius.
MAX_BEADS = 1024
KNOT_AUX_STRIDE = 1 + 3 * MAX_BEADS + 2


@dataclass(frozen=True)
class KnotComponent:
    """One knot component: a bead polyline closed or open, with a tube radius and an optional colour.

    Attributes:
        beads: The bead positions in scene units, in the knot's own frame.
        closed: Whether the polyline closes into a loop.
        radius: The tube radius in scene units.
        rgba: The component's own colour as (red, green, blue, alpha) in sRGB 0..1, or None to take the state's
            colour (a knot drawn inside '{ color … }' or a rule inherits it, like every other primitive).
    """

    beads: tuple[Vec3, ...]
    closed: bool = True
    radius: float = 0.02
    rgba: tuple[float, ...] | None = None


@dataclass(frozen=True)
class Knot:
    """A named knot: one or more components (a knot may be a link of several of them).

    Attributes:
        name: The catalogue or block name.
        doc: One line on what the knot is (empty for a script's 'knot NAME { … }' block).
        components: Its components in order.
        category: The catalogue's gallery group ('Torus', 'Prime', 'Composite', 'Links' …); empty for a knot
            declared in a script.
    """

    name: str
    doc: str
    components: tuple[KnotComponent, ...]
    category: str = ""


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


def colour_row(component: KnotComponent) -> np.ndarray:
    """The colour one component's scene row takes (float32[5]).

    Args:
        component: The component whose colour to pack.

    Returns:
        ``[red, green, blue, alpha, explicit]``: the component's own sRGB colour when it has one, else zeros with
        ``explicit = 0`` so the builder keeps the state's colour (a knot inherits '{ color … }' and rule colours
        like every other primitive).
    """
    row = np.zeros(5, np.float32)
    if component.rgba is not None:
        rgba = tuple(component.rgba) + (1.0,) * (4 - len(component.rgba))
        row[:4] = [min(1.0, max(0.0, float(c))) for c in rgba[:4]]
        row[4] = 1.0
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
