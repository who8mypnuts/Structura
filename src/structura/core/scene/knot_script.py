"""Knot → EisenScript (KNOTS_TAB_PLAN Phase 2): a knot becomes a real structure in the script editor.

``knot_block`` writes the 'knot NAME { … }' block of a knot and ``knot_script`` wraps it in a complete
'#version 2' script whose call draws it, so a knot can be saved, opened, edited, built, previewed, rendered and
exported like any other structure. The text round-trips: ``compile_script(knot_script(knot))`` builds the same
beads, closure, radius and per-component colours back (``core.lang.v2.knot_block`` is the reader).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .knot import Knot, KnotComponent

_NAME = re.compile(r"[^0-9A-Za-z_]")
RGBA = tuple[float, float, float, float]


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


def _rgba(component: KnotComponent) -> RGBA | None:
    """The component's own colour, clamped to 0..1 (None: it takes the state's colour)."""
    if component.rgba is None:
        return None
    rgba = tuple(component.rgba) + (1.0,) * (4 - len(component.rgba))
    red, green, blue, alpha = (min(1.0, max(0.0, float(c))) for c in rgba[:4])
    return red, green, blue, alpha


def _colour(rgba: RGBA) -> str:
    """'color #1a80e6 alpha 0.5' — the component-line attributes that write a colour back."""
    red, green, blue, alpha = rgba
    hexed = f"#{round(red * 255):02x}{round(green * 255):02x}{round(blue * 255):02x}"
    return f"color {hexed}" + (f" alpha {_number(alpha)}" if alpha < 1.0 else "")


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
        attrs = [f"closed {closed}", f"radius {_number(component.radius)}"]
        rgba = _rgba(component)
        if rgba is not None:
            attrs.append(_colour(rgba))
        lines.append(f"  component {' '.join(attrs)}")
        lines.extend(f"  bead {_number(x)} {_number(y)} {_number(z)}" for x, y, z in component.beads)
    lines.append("}")
    return "\n".join(lines)


def knot_param(name: str, default: float, low: float, high: float, label: str) -> str:
    """A '#param' line for a knot's slider (Phase 4: knot-specific parameters).

    Args:
        name: The parameter's script name (used by the call's transformation, e.g. 'knot_scale').
        default: The slider's starting value.
        low: The range's lower bound.
        high: The range's upper bound.
        label: The slider's label in the Parameters panel.

    Returns:
        The '#param NAME float = DEFAULT range LOW..HIGH "LABEL"' line.
    """
    return f'#param {name} float = {_number(default)} range {_number(low)}..{_number(high)} "{label}"'


def knot_script(knot: Knot, *, tag: str = "", params: Sequence[str] = (), transform: str = "") -> str:
    """A complete script that draws a knot: the block and one call that draws it.

    A component's colour lives on its 'component' line, so the call needs no '{ color … }' prefix and the knot
    keeps obeying any colour the surrounding script gives it when its components have none.

    Args:
        knot: The knot to save as a structure.
        tag: A material tag for the call ('knot[NAME]::TAG'), e.g. a 'material' block the script declares.
        params: '#param' lines to declare at the top (``knot_param`` writes them).
        transform: Transformations to put before the call ('s ( knot_scale )'), so the parameters move the knot.

    Returns:
        The '#version 2' script text (ends with a newline).
    """
    if not knot.components:
        raise ValueError(f"knot {knot.name!r} has no components")
    name = knot_name(knot.name)
    heading = f"// {knot.name} — {knot.doc}" if knot.doc else f"// {knot.name}"
    prefix = f"{transform} " if transform else ""
    call = f"{prefix}knot[{name}]" + (f"::{tag}" if tag else "")
    preamble = "".join(f"{line}\n" for line in params)
    return f"#version 2\n{preamble}{heading}\n\n{knot_block(knot)}\n\n{call}\n"
