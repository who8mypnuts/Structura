"""Regenerate the curated knot catalogue from KnotPlot's BFacf bead coordinates (KNOTS_TAB_PLAN Phase 4).

The KnotPlot sample tree ships one plain-text ``*_coords.txt`` per knot: a closed polyline of integer lattice
beads, one ``x y z`` per line. This tool centres and scales each chosen knot to a unit box, derives a tube radius
from the bead spacing, gives it a deterministic colour and writes it as a ``[[knot]]`` entry of
``src/structura/core/scene/knot_library.toml``.

The hand-written entries (trefoil, unknot, Hopf link) above the generated marker are kept as they are; run this
tool after adding a knot to one of the lists below:

    python tools/convert_knots.py          # rewrite the generated section
    python tools/convert_knots.py --check  # exit 1 when the section is stale
"""

from __future__ import annotations

import argparse
import colorsys
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "planning" / "knotplot" / "demos" / "bfacf" / "initial"
TARGET = ROOT / "src" / "structura" / "core" / "scene" / "knot_library.toml"
MARKER = "# --- generated from planning/knotplot/demos/bfacf/initial by tools/convert_knots.py ---"

PRIME = (
    ["3_1", "4_1", "5_1", "5_2"]
    + [f"6_{i}" for i in range(1, 4)]
    + [f"7_{i}" for i in range(1, 8)]
    + [f"8_{i}" for i in range(1, 22)]
    + [f"9_{i}" for i in range(1, 11)]
)
TORUS = {"3_1", "5_1", "7_1", "8_19", "9_1"}
COMPOSITE = ["3_1#3_1", "3_1#4_1", "3_1#5_1", "4_1#4_1", "3_1#3_1#3_1"]
CABLE = ["6c_1", "7c_1", "8c_1"]
LARGE = ["31_1", "rgs_1"]

DOCS = {
    "3_1": "Rolfsen 3_1: the trefoil, the (2, 3) torus knot.",
    "4_1": "Rolfsen 4_1: the figure-eight knot.",
    "5_1": "Rolfsen 5_1: the (2, 5) torus knot.",
    "5_2": "Rolfsen 5_2: the (3, 2) twist knot.",
    "7_1": "Rolfsen 7_1: the (2, 7) torus knot.",
    "8_19": "Rolfsen 8_19: the (3, 4) torus knot.",
    "9_1": "Rolfsen 9_1: the (2, 9) torus knot.",
}


def _category(name: str) -> str:
    if name in TORUS:
        return "Torus"
    if "#" in name:
        return "Composite"
    if name in CABLE:
        return "Cable"
    if name in LARGE:
        return "Large"
    return "Prime"


def _doc(name: str) -> str:
    if name in DOCS:
        return DOCS[name]
    if "#" in name:
        return f"The connected sum {name.replace('#', ' # ')}."
    if name in CABLE:
        return f"The cable knot {name}."
    if name in LARGE:
        return f"A large knot ({name}) from the KnotPlot sample set."
    return f"Rolfsen {name}."


def _colour(index: int) -> tuple[float, float, float]:
    """A deterministic, well-spaced colour per catalogue entry (golden-angle hue)."""
    red, green, blue = colorsys.hsv_to_rgb((index * 0.61803398875) % 1.0, 0.55, 0.9)
    return round(red, 3), round(green, 3), round(blue, 3)


def _beads(name: str) -> np.ndarray:
    path = SOURCE / f"{name}_coords.txt"
    points = [
        tuple(float(v) for v in line.split()) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    return np.array(points, np.float64)


def _normalise(points: np.ndarray) -> tuple[np.ndarray, float]:
    """Centres the polyline and scales it to a unit box; returns the beads and a tube radius from the spacing."""
    centre = (points.min(axis=0) + points.max(axis=0)) / 2
    points = points - centre
    extent = float(np.ptp(points, axis=0).max()) or 1.0
    points = points * (1.0 / extent)
    loop = np.vstack([points, points[:1]])
    step = float(np.linalg.norm(np.diff(loop, axis=0), axis=1).mean()) or 0.05
    return points, min(0.08, max(0.02, 0.32 * step))


def _entry(name: str, index: int) -> str:
    points, radius = _normalise(_beads(name))
    red, green, blue = _colour(index)
    lines = [
        "[[knot]]",
        f'name = "{name}"',
        f'doc = "{_doc(name)}"',
        f'category = "{_category(name)}"',
        "",
        "[[knot.components]]",
        "closed = true",
        f"radius = {radius:.4f}",
        f"rgba = [{red}, {green}, {blue}, 1.0]",
        "beads = [",
    ]
    lines += [f"  [{x:.6f}, {y:.6f}, {z:.6f}]," for x, y, z in points]
    lines += ["]", ""]
    return "\n".join(lines)


def generated() -> str:
    """The generated section: every chosen knot, grouped by category, in a stable order."""
    names = [*PRIME, *COMPOSITE, *CABLE, *LARGE]
    blocks = [_entry(name, index) for index, name in enumerate(names)]
    return MARKER + "\n\n" + "\n".join(blocks).rstrip() + "\n"


def head() -> str:
    """The hand-written part of the catalogue (everything before the generated marker)."""
    text = TARGET.read_text(encoding="utf-8")
    return text.split(MARKER)[0].rstrip() + "\n\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    text = head() + generated()
    if parser.parse_args().check:
        if TARGET.read_text(encoding="utf-8") != text:
            print(f"{TARGET} is stale; run python tools/convert_knots.py")
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8")
    print(f"wrote {len(PRIME) + len(COMPOSITE) + len(CABLE) + len(LARGE)} knots to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
