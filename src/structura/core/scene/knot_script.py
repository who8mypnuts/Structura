"""Knot → EisenScript (KNOTS_TAB_PLAN Phase 2): a knot becomes a real structure in the script editor.

``knot_block`` writes the 'knot NAME { … }' block of a knot and ``knot_script`` wraps it in a complete
'#version 2' script whose call draws it, so a knot can be saved, opened, edited, built, previewed, rendered and
exported like any other structure. The text round-trips: ``compile_script(knot_script(knot))`` builds the same
beads, closure and radius back (``core.lang.v2.knot_block`` is the reader).
"""

from __future__ import annotations

import re

from .knot import Knot, KnotComponent

_NAME = re.compile(r"[^0-9A-Za-z_]")


def knot_name(name: str) -> str:
    """A script-safe knot name: '3_1' → 'k3_1', 'Borromean rings' → 'Borromean_rings'.

    Args:
        name: The knot's catalogue name.

    Returns:
        A name a 'knot NAME { … }' header and a 'knot[NAME]' call accept (a letter or '_' first, then word
        characters).
    """
    safe = _NAME.sub("_", name.strip()) or "knot"
    return safe if safe[0].isalpha() or safe[0] == "_" else f"k{safe}"


def _number(value: float) -> str:
    """A float as the shortest text that reads back to the same double."""
    return repr(float(value))


def _colour(component: KnotComponent) -> str:
    """The '{ color … }' prefix a call needs to draw a component in its colour ('' for the default colour)."""
    rgba = tuple(component.rgba) + (1.0,) * (4 - len(component.rgba))
    red, green, blue, alpha = (min(1.0, max(0.0, float(c))) for c in rgba[:4])
    hexed = f"#{round(red * 255):02x}{round(green * 255):02x}{round(blue * 255):02x}"
    return f"{{ color {hexed} a {_number(alpha)} }}" if alpha < 1.0 else f"{{ color {hexed} }}"


def knot_block(knot: Knot) -> str:
    """The 'knot NAME { … }' block of a knot: one 'component' line and its beads per component.

    Args:
        knot: The knot to write.

    Returns:
        The block text (no trailing newline).
    """
    lines = [f"knot {knot_name(knot.name)} {{"]
    for component in knot.components:
        closed = "true" if component.closed else "false"
        lines.append(f"  component closed {closed} radius {_number(component.radius)}")
        lines.extend(f"  bead {_number(x)} {_number(y)} {_number(z)}" for x, y, z in component.beads)
    lines.append("}")
    return "\n".join(lines)


def knot_script(knot: Knot, *, tag: str = "") -> str:
    """A complete script that draws a knot: the block and one call in the first component's colour.

    Args:
        knot: The knot to save as a structure.
        tag: A material tag for the call ('knot[NAME]::TAG'), e.g. a 'material' block the script declares.

    Returns:
        The '#version 2' script text (ends with a newline).
    """
    if not knot.components:
        raise ValueError(f"knot {knot.name!r} has no components")
    name = knot_name(knot.name)
    heading = f"// {knot.name} — {knot.doc}" if knot.doc else f"// {knot.name}"
    call = f"{_colour(knot.components[0])} knot[{name}]" + (f"::{tag}" if tag else "")
    return f"#version 2\n{heading}\n\n{knot_block(knot)}\n\n{call}\n"
