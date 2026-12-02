"""Parse a v2 'knot NAME { … }' block (KNOTS_TAB_PLAN Phase 2) into a ``core.scene.knot.Knot``.

The body is line-oriented, so a long bead list stays readable and diffable:

    knot trefoil {
      component closed true radius 0.06
      bead 0.53 0 0
      bead 0.517 0.103 0.017
      …
    }

'component' starts a component (a link has several); 'closed', 'radius', 'color' and 'alpha' set the current
component's closure, tube radius and colour, and every 'bead x y z' appends a bead to it. The first component
starts implicitly, so a knot with one component needs no 'component' line. A component without 'color' takes the
state's colour, so a knot still obeys '{ color … }' and rule colours like any other primitive.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from ...color import rgb_of
from ...scene.knot import MAX_BEADS, Knot, KnotComponent, Vec3
from ..diagnostics import Diagnostic, Severity
from ..source import Span

COMMENT = re.compile(r"//|(?<!\S)#(?![0-9A-Fa-f]{3})")
KEYS = ("component", "closed", "radius", "color", "alpha", "bead")
DEFAULT_RADIUS = 0.02  # a tube radius in scene units (the v2 'tube' default diameter is 0.1)
DEFAULT_CLOSED = True


@dataclass
class _Component:
    closed: bool = DEFAULT_CLOSED
    radius: float = DEFAULT_RADIUS
    beads: list[Vec3] = field(default_factory=list)
    declared: bool = False  # an explicit 'component' line started it (the first one is implicit)
    rgb: tuple[float, float, float] | None = None  # 'color' (sRGB 0..1); None: the state's colour
    alpha: float = 1.0  # 'alpha': the opacity of 'color'
    alpha_at: Span | None = None  # where 'alpha' was written (E017 when the component has no 'color')


def _problem(code: str, message: str, span: Span) -> Diagnostic:
    severity = Severity.WARNING if code.startswith("W") else Severity.ERROR
    return Diagnostic(code, severity, message, span)


def _value(key: str, tokens: list[str], span: Span, out: list[Diagnostic]) -> str | None:
    """The value after an attribute key (None when the line ends there: E017)."""
    if tokens:
        return tokens[0]
    out.append(_problem("E017", f"knot {key}: expected a value", span))
    return None


def _set_closed(value: str, span: Span, current: _Component, out: list[Diagnostic]) -> None:
    """'closed true|false': whether the component's beads close into a loop."""
    if value.lower() not in ("true", "false"):
        out.append(_problem("E017", f"knot closed: expected true or false, got '{value}'", span))
    else:
        current.closed = value.lower() == "true"


def _set_radius(value: str, span: Span, current: _Component, out: list[Diagnostic]) -> None:
    """'radius r': the component's tube radius in scene units."""
    try:
        radius = float(value)
    except ValueError:
        out.append(_problem("E017", f"knot radius: expected a number, got '{value}'", span))
        return
    if radius <= 0.0:
        out.append(_problem("E017", f"knot radius: {value} is not a positive length", span))
    else:
        current.radius = radius


def _set_color(value: str, span: Span, current: _Component, out: list[Diagnostic]) -> None:
    """'color #rrggbb': the component's own sRGB colour."""
    rgb = rgb_of(value)
    if rgb is None:
        out.append(_problem("E017", f"knot color: expected a colour, got '{value}'", span))
    else:
        current.rgb = (float(rgb[0]), float(rgb[1]), float(rgb[2]))


def _set_alpha(value: str, span: Span, current: _Component, out: list[Diagnostic]) -> None:
    """'alpha a': the opacity of the component's 'color' (clamped to 0..1)."""
    try:
        alpha = float(value)
    except ValueError:
        out.append(_problem("E017", f"knot alpha: expected a number, got '{value}'", span))
        return
    if not 0.0 <= alpha <= 1.0:
        out.append(_problem("W117", f"knot alpha: {value} is outside 0..1; it is clamped", span))
    current.alpha, current.alpha_at = min(1.0, max(0.0, alpha)), span


Setter = Callable[[str, Span, _Component, list[Diagnostic]], None]
SETTERS: dict[str, Setter] = {"closed": _set_closed, "radius": _set_radius, "color": _set_color, "alpha": _set_alpha}


def _attributes(tokens: list[str], span: Span, current: _Component, out: list[Diagnostic]) -> None:
    """'closed true radius 0.06 color #d94033 …' — attribute pairs on a component line (or on their own line)."""
    while tokens:
        key, tokens = tokens[0].lower(), tokens[1:]
        setter = SETTERS.get(key)
        if setter is None:
            close = next((k for k in KEYS if k.startswith(key)), None)
            hint = f" (did you mean '{close}'?)" if close else ""
            out.append(_problem("W115", f"'{key}' is not a key of knot blocks{hint}", span))
            return
        value = _value(key, tokens, span, out)
        if value is None:
            return
        tokens = tokens[1:]
        setter(value, span, current, out)


def _bead(tokens: list[str], span: Span, current: _Component, out: list[Diagnostic]) -> None:
    written = " ".join(tokens)
    try:
        x, y, z = (float(t) for t in tokens[:3])
    except ValueError:
        out.append(_problem("E017", f"knot bead: expected three numbers 'x y z', got '{written}'", span))
        return
    if len(tokens) != 3:
        out.append(_problem("E017", f"knot bead: expected three numbers 'x y z', got '{written}'", span))
        return
    if len(current.beads) >= MAX_BEADS:
        out.append(_problem("E017", f"knot: a component holds at most {MAX_BEADS} beads; the rest are ignored", span))
        return
    current.beads.append((x, y, z))


def parse_knot(name: str, body: str, offset: int) -> tuple[Knot | None, list[Diagnostic]]:
    """Parses the body of a 'knot NAME { … }' block.

    Args:
        name: The block's name as written.
        body: The text between the braces.
        offset: Where ``body`` starts in the script (for the diagnostics' spans).

    Returns:
        The knot (None when no component kept a bead) and the block's diagnostics: W115 for an unknown key, E017
        for a malformed value, a bad bead or a component without beads.
    """
    diagnostics: list[Diagnostic] = []
    components: list[_Component] = [_Component()]
    block = Span(offset, offset + len(body))
    line_start = offset
    for raw in body.splitlines():
        at, line_start = line_start, line_start + len(raw) + 1
        span = Span(at, at + len(raw))
        line = COMMENT.split(raw)[0].strip()
        if not line:
            continue
        tokens = line.split()
        key = tokens[0].lower()
        if key == "component":
            if components[-1].beads or components[-1].declared:
                components.append(_Component())
            components[-1].declared = True
            _attributes(tokens[1:], span, components[-1], diagnostics)
        elif key == "bead":
            _bead(tokens[1:], span, components[-1], diagnostics)
        elif key in ("closed", "radius", "color", "alpha"):
            _attributes(tokens, span, components[-1], diagnostics)
        else:
            diagnostics.append(_problem("W115", f"'{key}' is not a key of knot blocks", span))
    kept = []
    for index, component in enumerate(components):
        if not component.beads:
            diagnostics.append(_problem("E017", f"knot {name}: component {index + 1} has no beads", block))
            continue
        if component.alpha_at is not None and component.rgb is None:
            diagnostics.append(_problem("E017", "knot alpha: give the component a color too",
                                        component.alpha_at))  # fmt: skip
        rgba = (*component.rgb, component.alpha) if component.rgb is not None else None
        kept.append(KnotComponent(tuple(component.beads), component.closed, component.radius, rgba))
    if not kept:
        return None, diagnostics
    return Knot(name=name.lower(), doc="", components=tuple(kept)), diagnostics
