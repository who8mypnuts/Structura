"""Curated knot library (KNOTS_TAB_PLAN Phase 0): the named knots of the "Knots" dock panel.

A knot is a name plus one or more components; a component is a closed or open bead polyline with a tube radius
and an optional colour (``core.scene.knot``). Phase 0 fixes this catalogue format and seeds it with the first
curated knots; a knot can also be declared in a script's own 'knot NAME { … }' block (Phase 2,
``core.lang.v2.blocks``), and both forms travel to the builder as the same ``Knot``.
"""

from __future__ import annotations

import tomllib
from functools import cache
from pathlib import Path

from .knot import Knot, KnotComponent

__all__ = ["KNOTS_FILE", "Knot", "KnotComponent", "knots"]

KNOTS_FILE = Path(__file__).resolve().parent / "knot_library.toml"


@cache
def knots() -> dict[str, Knot]:
    """Returns every curated knot of knot_library.toml by name, in file order (read once).

    Returns:
        The curated knots keyed by name.

    Raises:
        ValueError: If a curated knot has no component or a component has no beads.
    """
    table = tomllib.loads(KNOTS_FILE.read_text(encoding="utf-8"))
    out: dict[str, Knot] = {}
    for entry in table["knot"]:
        name = str(entry["name"])
        components: tuple[KnotComponent, ...] = tuple(
            KnotComponent(
                beads=tuple((float(bead[0]), float(bead[1]), float(bead[2])) for bead in comp["beads"]),
                closed=bool(comp.get("closed", False)),
                radius=float(comp.get("radius", 0.0)),
                rgba=tuple(float(c) for c in comp["rgba"]) if "rgba" in comp else None,
            )
            for comp in entry["components"]
        )
        if not components:
            raise ValueError(f"knot {name!r}: no components")
        for comp in components:
            if not comp.beads:
                raise ValueError(f"knot {name!r}: component without beads")
        out[name] = Knot(name=name, doc=str(entry.get("doc", "")), components=components)
    return out
