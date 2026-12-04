# Knots Tube and Smoothing Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for
> tracking.

**Status:** Implemented, 2026-12-03. Branch `Knotty`, base `7053e86 phase 4 completed`. All eight tasks are
done; the verification summary below matches the final runs. One extra fix was needed and is recorded in
[§5 Task 5a](#task-5a-fix-the-knot-aabb-in-the-packer): a knot's world AABB used the unit cube, so beads
authored around the origin were clipped by the SDF's frame. The renderer and packer now derive the frame from
the beads plus the tube radius.

**Goal:** Make every knot render as **one continuous, capped tube** that follows a **smoothed** bead curve, in
the preview, exports and the precision renderer — so the catalogue reads as knots instead of a pile of
disconnected sticks.

**Architecture:** Smooth the authored bead polyline once at compile time (two Chaikin corner-cutting passes,
capped by `MAX_BEADS`, with a clearance guard) and store the result in the knot payload. Replace the
one-capped-cylinder-per-span tessellator with a single swept tube per component: one ring per bead, rings
shared between spans, parallel-transport frames with the closed loop's twist distributed around the loop, and
hemispherical caps only at open ends. Build the sweep in object space and apply the instance affine to the
positions and normals, so the tube radius scales with the knot. The precision renderer already reads the same
payload, so it sees the same smoothed beads.

**Tech Stack:** Python 3.12+, `uv`, NumPy, `pytest`, PySide6. Relevant packages:
`src/structura/core/scene/`, `src/structura/core/geometry/`, `src/structura/core/lang/compile/`,
`src/structura/render/kernels/`, `src/structura/ui/panels/`.

**Supersedes:** `planning/KNOTS_CLOSEOUT_PLAN.md` §9 item 3 (geometry fidelity) and its optional extension A
(Catmull-Rom smoothing). The close-out plan's other items are unaffected.

---

## 1. What is actually wrong (evidence)

The bead data is not the problem. Every catalogue component is a closed polyline; consecutive bead distances
are uniform; a 2D projection of all 58 catalogue polylines shows the trefoil, figure-eight, torus knots and
links. The visual failure is in the tube geometry and the tessellation:

1. **One capped cylinder per bead span.** `core/geometry/v2_shapes.py::knot_tube` loops over
   `(bead[i], bead[i + 1])` and calls `instanced(unit_cylinder(...))` for each span. Each cylinder has flat
   end caps. Two adjacent spans share an endpoint, but their end caps are perpendicular to different axes, so
   at every bend there is a wedge-shaped gap on the outside of the bend and two flat discs meeting on the
   inside. With the catalogue's radius (about 0.32 × the bead spacing) the gaps are large enough that the
   result looks like separate sticks, not a knot.
2. **The precision renderer disagrees with the preview.** `render/kernels/solids.py::hit_knot` sphere-traces
   the union of capsules along the same beads, which is continuous. The preview and the OBJ export use the
   tessellated per-span cylinders. So the same scene looks broken in the viewport and connected in the final
   render.
3. **The lattice samples are boxy.** The KnotPlot BFacf samples are integer lattice walks: correct knots, but
   with square corners. Even a continuous tube would look like a rectangular frame. The knots need smoothing
   to read as knots.
4. **The tube radius does not scale with the instance.** `knot_tube` transforms bead positions by
   `scene.xform` but keeps `radius` in world units. The panel's Scale slider emits `{ s (knot_scale) }`, so the
   bead spacing grows but the tube thickness does not; the SDF scales both. This is a second preview/render
   mismatch.
5. **Open ends have flat caps; a single-bead open component renders nothing in the SDF.** The mesh caps are
   flat (or absent), while the SDF's capsule ends are round. `hit_knot` skips the only segment of an open
   one-bead component, so the precision renderer shows nothing.

### Why not just add a sphere at every bead?

A sphere at every bead would close the gaps, but it doubles the geometry, leaves a bumpy "beaded" surface, and
does nothing for the boxy shape or the radius-scaling bug. The correct fix is a swept tube with shared rings.

### Why smooth at compile time, not only in the tessellator?

The precision renderer reads `scene.aux_k` directly. Smoothing only in `knot_tube` would make the preview and
export smooth but the final render boxy. The payload is the single representation all consumers read, so the
smoothing belongs there.

### Why Chaikin rather than Catmull-Rom?

Chaikin corner cutting stays inside the convex hull of the control polyline, so it does not overshoot into a
new crossing at a sharp corner. Catmull-Rom passes through the original points and can overshoot. Chaikin is
also simpler and cheaper. The catalogue's clearances are generous; the guard in §3 covers tight user knots.

---

## 2. Decisions to confirm

These are the recommended defaults. The tasks below assume them; if an answer changes, adjust the task before
starting.

1. **Smoothing strength** — two Chaikin passes at compile time (recommended). One pass is faster but visibly
   faceted; three passes are rounder but slower and shrink the curve more.
2. **Smoothing location** — compile time in `_knot_payloads` (recommended), so the preview, export and
   precision renderer all read the same smoothed payload. The `knot NAME { … }` block keeps the authored
   beads; the payload is the rendered representation.
3. **Caps** — hemispherical caps on open components (recommended). Closed loops need no caps because the
   sweep shares the first and last ring.
4. **Scale** — build the tube in object space and apply the instance affine to positions and normals
   (recommended), so the tube radius scales with `{ s … }` like the SDF does.
5. **Topology guard** — fall back to fewer smoothing passes when the smoothed curve's non-adjacent bead
   clearance is below `2 × radius` (recommended). This is a cheap geometric guard, not a formal invariant
   proof.
6. **Scope** — no crossing metadata, no invariants, no bulk catalogue import. Those remain in
   `planning/KNOTS_CLOSEOUT_PLAN.md` as optional extensions.

---

## 3. Global constraints

- **Additive only:** the Structure Synth 1.5 golden corpus must stay at **943 passed**. No v1 semantics and no
  ordinary v2 structure behaviour changes.
- **Size limits:** 400 code lines/module, 300/class, 50/function, nesting depth 4
  (`tools/check_sizes.py`).
- **Gates:** `ruff check`, `ruff format --check` on changed files, `mypy --strict` on changed modules,
  `lint-imports` (2 contracts), `tools/check_sizes.py` (0), `tools/gen_reference.py --check`,
  `tools/update_translations.py --check`.
- **Do not commit** `uv.lock` or the generated `src/structura/resources/i18n/structura_de.qm`.
- **No new runtime dependency.**
- **Branch:** `Knotty` from `7053e86 phase 4 completed`.

---

## 4. File map

| Action | File | Purpose |
|--------|------|---------|
| Modify | `planning/KNOTS_CLOSEOUT_PLAN.md` | Record the earlier questions and point item 3 at this plan |
| Create | `src/structura/core/scene/knot_smooth.py` | Chaikin, adaptive passes, clearance guard |
| Create | `src/structura/core/geometry/knot_sweep.py` | Frames, continuous tube, caps, object-space mesh |
| Modify | `src/structura/core/lang/compile/program.py` | Smooth each component before `payload()` |
| Modify | `src/structura/core/geometry/v2_shapes.py` | `knot_tube` delegates to `knot_sweep.tube_mesh` |
| Modify | `src/structura/render/kernels/solids.py` | A one-bead open knot is a sphere |
| Modify | `src/structura/ui/panels/knot_gallery.py` | Bump thumbnail `STYLE` from 2 to 3 |
| Create | `tests/unit/core/test_knot_smooth.py` | Smoothing, capacity, guard, colour preservation |
| Create | `tests/unit/core/test_knot_sweep.py` | Watertightness, Euler characteristic, caps, frames, volume |
| Modify | `tests/unit/core/test_knot_script.py` | Payload holds smoothed beads; block keeps authored beads |
| Modify | `tests/render/test_v2_solids.py` | One-bead sphere; silhouette still matches |
| Modify | `planning/KNOTS_TAB_PLAN.md` | §9 item 3 resolved; change log entry |
| Modify | `docs/14-ui-ux.md` | Knots limitations paragraph |

---

## 5. Tasks

### Task 1: Record the earlier questions

**Files:**
- Modify: `planning/KNOTS_CLOSEOUT_PLAN.md`

**Interfaces:**
- Consumes: nothing.
- Produces: the recorded questions and the pointer from the close-out plan to this plan.

- [ ] **Step 1: Append the recorded questions**

Append this section at the end of `planning/KNOTS_CLOSEOUT_PLAN.md`:

```markdown
---

## Recorded questions (2026-12-03)

These are the questions from the plan review, recorded for later. The recommended answer is in parentheses.

1. **Scope** — close-out only, or also smoothing/crossings/bulk import? (close-out only; smoothing moved to
   `planning/KNOTS_TUBE_PLAN.md`)
2. **ASCII** — confirm no 4D importer; document and verify the format? (yes, verifier only)
3. **Geometry** — keep linear bead spans, add opt-in Catmull-Rom smoothing, or make smoothing the default?
   (superseded: the knots now use two Chaikin passes and a continuous swept tube — see
   `planning/KNOTS_TUBE_PLAN.md`)
4. **Crossings** — leave derived from the embedding, or store crossing data / over-under rendering? (leave
   derived)
5. **Scale** — keep the curated 58 knots + benchmark, expand to all 202 `*_coords.txt`, or target 3,000+?
   (keep 58 + benchmark)
6. **Examples** — Open Example (full script in a new tab), or merge the example's material/camera blocks? (Open
   Example)
7. **Branch** — `Knotty` from `7053e86`, or a fresh branch? (`Knotty`)
```

- [ ] **Step 2: Point the geometry item at this plan**

In the same file, under the "Decisions to confirm" item 2 ("Geometry"), change the last sentence to:

```markdown
Geometry is now handled by `planning/KNOTS_TUBE_PLAN.md`: two Chaikin passes at compile time and a continuous
swept tube. The "keep linear bead spans" recommendation below is superseded.
```

- [ ] **Step 3: Commit**

```bash
git add planning/KNOTS_CLOSEOUT_PLAN.md
git commit -m "knots: record the open questions"
```

---

### Task 2: Add the smoothing module

**Files:**
- Create: `src/structura/core/scene/knot_smooth.py`
- Create: `tests/unit/core/test_knot_smooth.py`

**Interfaces:**
- Produces: `SMOOTH_ITERATIONS`, `smooth_beads(beads, closed, radius, *, iterations=2) -> tuple[Vec3, ...]`,
  `smooth_component(component: KnotComponent) -> KnotComponent`.
- Consumes: `MAX_BEADS`, `KnotComponent`, `Vec3` from `core/scene/knot.py`.

- [ ] **Step 1: Write the failing test**

Create `tests/unit/core/test_knot_smooth.py`:

```python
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
    assert np.allclose(smoothed[0], (0.25, 0.0, 0.0), atol=1e-12)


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
```

- [ ] **Step 2: Run it to verify it fails**

```bash
uv run pytest tests/unit/core/test_knot_smooth.py -q
```

Expected: `ModuleNotFoundError: No module named 'structura.core.scene.knot_smooth'`.

- [ ] **Step 3: Implement the module**

Create `src/structura/core/scene/knot_smooth.py`:

```python
"""Smooth a knot's bead polyline before it is packed for rendering (KNOTS_TUBE_PLAN).

The catalogue's beads are lattice walks: correct knots, but with square corners. Rendering them as a tube
directly gives a boxy, faceted knot. Two Chaikin corner-cutting passes round the corners while staying inside
the original polyline's convex hull. The result is the *rendered* representation; the block text keeps the
authored beads.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from .knot import MAX_BEADS, KnotComponent, Vec3

__all__ = ["SMOOTH_ITERATIONS", "smooth_beads", "smooth_component"]

SMOOTH_ITERATIONS = 2
CLEARANCE_FACTOR = 2.0  # the tube must not touch a non-adjacent span


def _chaikin(points: np.ndarray, closed: bool, iterations: int) -> np.ndarray:
    """Chaikin corner cutting: a closed loop stays closed, an open curve keeps its endpoints."""
    p = points.astype(np.float64, copy=False)
    for _ in range(iterations):
        if closed:
            nxt = np.roll(p, -1, axis=0)
            q = np.empty((2 * len(p), 3), np.float64)
            q[0::2] = 0.75 * p + 0.25 * nxt
            q[1::2] = 0.25 * p + 0.75 * nxt
            p = q
        else:
            q = [p[0]]
            for a, b in zip(p[:-1], p[1:], strict=True):
                q.extend((0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b))
            q.append(p[-1])
            p = np.asarray(q, np.float64)
    return p


def _iterations_for(count: int, limit: int) -> int:
    """The largest number of doublings that keeps a component within the payload's bead capacity."""
    iterations = 0
    while iterations < limit and count * 2 <= MAX_BEADS:
        count *= 2
        iterations += 1
    return iterations


def _clearance(points: np.ndarray, closed: bool, radius: float) -> bool:
    """True when no two non-adjacent beads are closer than the tube's diameter."""
    n = len(points)
    if n < 4:
        return True
    gaps = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)
    index = np.arange(n)
    adjacent = np.abs(index[:, None] - index[None, :]) <= 1
    if closed:
        adjacent |= np.abs(index[:, None] - index[None, :]) == n - 1
    gaps[adjacent] = np.inf
    return bool(gaps.min() >= CLEARANCE_FACTOR * radius)


@lru_cache(maxsize=256)
def _smooth_cached(beads: tuple[Vec3, ...], closed: bool, radius: float, limit: int) -> tuple[Vec3, ...]:
    points = np.asarray(beads, np.float64)
    if len(points) < 3:
        return beads
    for candidate in range(_iterations_for(len(points), limit), -1, -1):
        smoothed = _chaikin(points, closed, candidate)
        if _clearance(smoothed, closed, radius):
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
```

- [ ] **Step 4: Run the test to verify it passes**

```bash
uv run pytest tests/unit/core/test_knot_smooth.py -q
```

Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/structura/core/scene/knot_smooth.py tests/unit/core/test_knot_smooth.py
git commit -m "knots: smooth the bead polyline before rendering"
```

---

### Task 3: Smooth the payload at compile time

**Files:**
- Modify: `src/structura/core/lang/compile/program.py`
- Modify: `tests/unit/core/test_knot_script.py`

**Interfaces:**
- Consumes: `smooth_component` from Task 2.
- Produces: `knot[NAME]` payload rows hold the smoothed beads; the `knot` block text keeps the authored beads.

- [ ] **Step 1: Write the failing test**

In `tests/unit/core/test_knot_script.py`, import `smooth_beads`:

```python
from structura.core.scene.knot_smooth import smooth_beads
```

Add this test after `test_a_knot_block_builds_a_knot_scene`:

```python
def test_a_knot_block_builds_a_smoothed_payload_but_keeps_the_authored_block() -> None:
    scene = _build(TREFOIL)
    payload = scene.aux_k[0]
    authored = ((0.53, 0.0, 0.0), (0.5, 0.1, 0.02), (0.4, 0.2, 0.03))
    assert int(payload[0]) == len(smooth_beads(authored, True, 0.06))
    _assert_beads(payload, smooth_beads(authored, True, 0.06))
    assert knot_block(knots()["3_1"]).count("\n  bead ") == len(knots()["3_1"].components[0].beads)
```

Then change the existing exact-bead assertions to use the smoothed beads:

- In `test_a_knot_block_builds_a_knot_scene`, replace the `_assert_beads(payload, ...)` line with:

```python
    _assert_beads(payload, smooth_beads(((0.53, 0.0, 0.0), (0.5, 0.1, 0.02), (0.4, 0.2, 0.03)), True, 0.06))
```

- In `test_the_emitter_round_trips_every_curated_knot`, replace:

```python
        _assert_beads(row, component.beads)
```

with:

```python
        _assert_beads(row, smooth_beads(component.beads, component.closed, component.radius))
```

- [ ] **Step 2: Run it to verify it fails**

```bash
uv run pytest tests/unit/core/test_knot_script.py -q
```

Expected: the new test and the updated round-trip test fail because the payload still holds the authored
beads (for the trefoil, 3 instead of 12).

- [ ] **Step 3: Wire the smoothing into the compiler**

In `src/structura/core/lang/compile/program.py`, add the import:

```python
from ...scene.knot_smooth import smooth_component
```

In `_knot_payloads`, replace:

```python
    return [payload(c) for c in knot.components], [colour_row(c) for c in knot.components]
```

with:

```python
    return [payload(smooth_component(c)) for c in knot.components], [colour_row(c) for c in knot.components]
```

- [ ] **Step 4: Run the knot tests**

```bash
uv run pytest tests/unit/core/test_knot_script.py tests/unit/core/test_knot_smooth.py -q
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/structura/core/lang/compile/program.py tests/unit/core/test_knot_script.py
git commit -m "knots: pack the smoothed beads"
```

---

### Task 4: Add the continuous swept-tube mesh

**Files:**
- Create: `src/structura/core/geometry/knot_sweep.py`
- Create: `tests/unit/core/test_knot_sweep.py`

**Interfaces:**
- Produces: `CAP_RINGS`, `frames(points, closed) -> (tangents, normals)`,
  `sweep_tube(beads, closed, radius, segments) -> (positions, normals, indices)` in object space, and
  `tube_mesh(scene, row, segments) -> TriMesh` in world space.
- Consumes: `TriMesh`, `cofactor`, `normalise` from `core/geometry/trimesh.py`; `unit_sphere` from
  `core/geometry/unit_shapes.py`.

- [ ] **Step 1: Write the failing test**

Create `tests/unit/core/test_knot_sweep.py`:

```python
"""Continuous swept-tube geometry for knots (KNOTS_TUBE_PLAN Task 4)."""

from __future__ import annotations

import numpy as np
import pytest

from structura.core.geometry.knot_sweep import CAP_RINGS, frames, sweep_tube
from structura.core.scene.knot import KNOT_AUX_STRIDE, PrimitiveKind, SceneIR
from structura.core.geometry.knot_sweep import tube_mesh

SQUARE = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
OPEN = np.array([[0.0, 0.0, 0.0], [0.5, 0.3, 0.0], [1.0, 0.0, 0.0]])


def _edges(indices: np.ndarray) -> np.ndarray:
    return np.sort(np.concatenate([indices[:, [0, 1]], indices[:, [1, 2]], indices[:, [2, 0]]]), axis=1)


def _boundary_edges(indices: np.ndarray) -> int:
    _, counts = np.unique(_edges(indices), axis=0, return_counts=True)
    return int((counts != 2).sum())


def _components(indices: np.ndarray, vertices: int) -> int:
    parent = list(range(vertices))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in np.unique(_edges(indices), axis=0):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[ra] = rb
    used = np.unique(indices)
    return len({find(int(v)) for v in used})


def _euler(positions: np.ndarray, indices: np.ndarray) -> int:
    return len(positions) - len(np.unique(_edges(indices), axis=0)) + len(indices)


def test_a_closed_tube_is_one_watertight_torus() -> None:
    positions, normals, indices = sweep_tube(SQUARE, True, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _components(indices, len(positions)) == 1
    assert _euler(positions, indices) == 0  # a torus: V - E + F = 0
    assert np.allclose(np.linalg.norm(normals, axis=1), 1.0, atol=1e-5)


def test_an_open_tube_has_round_caps() -> None:
    positions, normals, indices = sweep_tube(OPEN, False, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _components(indices, len(positions)) == 1
    assert _euler(positions, indices) == 2  # a capped tube is a sphere
    tangent = OPEN[-1] - OPEN[-2]
    tangent /= np.linalg.norm(tangent)
    assert positions @ tangent > OPEN[-1] @ tangent + 0.09  # the cap reaches one radius past the last bead


def test_a_single_bead_is_a_sphere() -> None:
    positions, _, indices = sweep_tube(np.array([[0.5, 0.5, 0.5]]), False, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _euler(positions, indices) == 2
    assert np.allclose(positions.min(axis=0), [0.4, 0.4, 0.4], atol=1e-5)
    assert np.allclose(positions.max(axis=0), [0.6, 0.6, 0.6], atol=1e-5)


def test_a_closed_loop_distributes_its_closure_twist() -> None:
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.3], [0.0, 1.0, 0.0]])
    _, normals = frames(points, True)
    transported = normals[-1] - np.dot(normals[-1], (points[1] - points[0]) / np.linalg.norm(points[1] - points[0])) * (
        points[1] - points[0]
    ) / np.linalg.norm(points[1] - points[0])
    transported /= np.linalg.norm(transported)
    tangent = (points[1] - points[0]) / np.linalg.norm(points[1] - points[0])
    residual = np.degrees(np.arctan2(np.dot(np.cross(transported, normals[0]), tangent), np.dot(transported, normals[0])))
    assert abs(residual) < 2.0  # the raw transport is ~88 degrees; the correction spreads it out


def _knot_scene(scale: float) -> SceneIR:
    beads = SQUARE
    payload = np.zeros(KNOT_AUX_STRIDE, np.float32)
    payload[0] = len(beads)
    for i, (x, y, z) in enumerate(beads):
        payload[1 + 3 * i], payload[2 + 3 * i], payload[3 + 3 * i] = x, y, z
    payload[3 * len(beads) + 1], payload[3 * len(beads) + 2] = 1.0, 0.1
    xform = np.eye(3, 4, dtype=np.float32)[None].copy()
    xform[0, :, :3] *= scale
    return SceneIR(
        kind=np.array([PrimitiveKind.KNOT], np.uint8),
        xform=xform,
        rgba=np.array([[0.8, 0.2, 0.2, 1.0]], np.float32),
        tag=np.zeros(1, np.int32),
        source=np.zeros(1, np.int32),
        generation=np.zeros(1, np.int32),
        aux=np.array([0], np.int32),
        aux_data=np.zeros((1, 13), np.float32),
        aux_k=payload[None, :].copy(),
        tags=("",),
    )


def _signed_volume(mesh: object) -> float:
    positions = mesh.positions[mesh.indices]  # type: ignore[attr-defined]
    return float(np.einsum("ij,ij->i", positions[:, 0], np.cross(positions[:, 1], positions[:, 2])).sum() / 6.0)


def test_the_tube_radius_scales_with_the_instance() -> None:
    one = tube_mesh(_knot_scene(1.0), 0, 16)
    two = tube_mesh(_knot_scene(2.0), 0, 16)
    assert _signed_volume(two) == pytest.approx(8.0 * _signed_volume(one), rel=0.02)
```

- [ ] **Step 2: Run it to verify it fails**

```bash
uv run pytest tests/unit/core/test_knot_sweep.py -q
```

Expected: `ModuleNotFoundError: No module named 'structura.core.geometry.knot_sweep'`.

- [ ] **Step 3: Implement the sweep**

Create `src/structura/core/geometry/knot_sweep.py`:

```python
"""Continuous swept-tube meshes for knots (KNOTS_TUBE_PLAN).

A knot component is a bead polyline. The old tessellator drew one capped cylinder per span, so every bend had
two flat caps and a wedge-shaped gap. This module sweeps one ring per bead, shares the rings between adjacent
spans, and adds a hemispherical cap only at an open end. The frames are parallel-transported and the closure
twist of a closed loop is distributed around the loop, so the seam is invisible.
"""

from __future__ import annotations

import numpy as np

from .trimesh import TriMesh, cofactor, normalise
from .unit_shapes import unit_sphere

__all__ = ["CAP_RINGS", "frames", "sweep_tube", "tube_mesh"]

CAP_RINGS = 4


def frames(points: np.ndarray, closed: bool) -> tuple[np.ndarray, np.ndarray]:
    """(tangents, normals) at each bead: parallel transport, with a closed loop's twist spread around it."""
    n = len(points)
    if closed and n >= 3:
        tangents = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    else:
        tangents = np.empty_like(points)
        tangents[0] = points[1] - points[0]
        tangents[-1] = points[-1] - points[-2]
        tangents[1:-1] = points[2:] - points[:-2]
    tangents = normalise(tangents)
    reference = np.array([0.0, 0.0, 1.0]) if abs(tangents[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    normals = np.empty_like(points)
    normals[0] = normalise(reference - np.dot(reference, tangents[0]) * tangents[0])
    for i in range(1, n):
        normal = normals[i - 1] - np.dot(normals[i - 1], tangents[i]) * tangents[i]
        if np.linalg.norm(normal) < 1e-8:
            reference = np.array([0.0, 0.0, 1.0]) if abs(tangents[i, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
            normal = reference - np.dot(reference, tangents[i]) * tangents[i]
        normals[i] = normalise(normal)
    if closed and n >= 3:
        transported = normalise(normals[-1] - np.dot(normals[-1], tangents[0]) * tangents[0])
        angle = np.arctan2(np.dot(np.cross(transported, normals[0]), tangents[0]), np.dot(transported, normals[0]))
        for i in range(n):
            turn = angle * i / n
            normals[i] = normals[i] * np.cos(turn) + np.cross(tangents[i], normals[i]) * np.sin(turn)
    return tangents, normalise(normals)


def _rings(points: np.ndarray, tangents: np.ndarray, normals: np.ndarray, radius: float, segments: int) -> tuple:
    """The tube's rings and their radial normals at every bead."""
    binormals = np.cross(tangents, normals)
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    radial = np.cos(angles)[None, :, None] * normals[:, None, :] + np.sin(angles)[None, :, None] * binormals[:, None, :]
    return points[:, None, :] + radius * radial, radial


def _side_triangles(n: int, segments: int, closed: bool) -> np.ndarray:
    """Two triangles per span, sharing the rings at both ends."""
    count = n if closed else n - 1
    i = np.arange(count)[:, None]
    k = np.arange(segments)[None, :]
    j = (i + 1) % n
    k2 = (k + 1) % segments
    a, b = i * segments + k, i * segments + k2
    c, d = j * segments + k2, j * segments + k
    return np.concatenate([np.stack([a, b, c], -1), np.stack([a, c, d], -1)]).reshape(-1, 3)


def _cap_ring(centre: np.ndarray, radius: float, normal: np.ndarray, binormal: np.ndarray, segments: int) -> tuple:
    """One hemisphere latitude ring and its sphere normals."""
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    radial = np.cos(angles)[:, None] * normal + np.sin(angles)[:, None] * binormal
    return centre + radius * radial, radial


def _cap(points: np.ndarray, tangents: np.ndarray, normals: np.ndarray, radius: float, segments: int, end: int,
         offset: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:  # fmt: skip
    """A hemispherical cap at ``end`` (0 or -1): positions, normals and triangles."""
    bead = points[end]
    tangent = -tangents[end] if end == 0 else tangents[end]
    normal, binormal = normals[end], np.cross(tangents[end], normals[end])
    previous = 0 if end == 0 else (len(points) - 1) * segments
    cursor = offset
    positions, out_normals, triangles = [], [], []
    for ring in range(1, CAP_RINGS + 1):
        phi = 0.5 * np.pi * ring / CAP_RINGS
        centre = bead + tangent * radius * np.sin(phi)
        ring_radius = radius * np.cos(phi)
        if ring == CAP_RINGS:
            pole = cursor
            positions.append((bead + tangent * radius)[None, :])
            out_normals.append(tangent[None, :])
            k = np.arange(segments)
            k2 = (k + 1) % segments
            if end == 0:
                triangles.append(np.stack([previous + k, previous + k2, np.full(segments, pole)], -1))
            else:
                triangles.append(np.stack([previous + k, np.full(segments, pole), previous + k2], -1))
            break
        ring_positions, _ = _cap_ring(centre, ring_radius, normal, binormal, segments)
        positions.append(ring_positions)
        out_normals.append(normalise(ring_positions - bead))
        k = np.arange(segments)
        k2 = (k + 1) % segments
        a, b = previous + k, previous + k2
        c, d = cursor + k2, cursor + k
        if end == 0:
            triangles.append(np.stack([a, c, b], -1))
            triangles.append(np.stack([a, d, c], -1))
        else:
            triangles.append(np.stack([a, b, c], -1))
            triangles.append(np.stack([a, c, d], -1))
        previous = cursor
        cursor += segments
    return np.vstack(positions), np.vstack(out_normals), np.concatenate(triangles)


def sweep_tube(beads: np.ndarray, closed: bool, radius: float, segments: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Object-space tube: positions, normals and triangle indices (caps only at open ends)."""
    points = np.asarray(beads, np.float64)
    if len(points) == 1:
        mesh = unit_sphere(max(8, segments // 2), segments)
        positions = mesh.positions.astype(np.float64) * (2.0 * radius) + (points[0] - radius)
        return positions, mesh.normals.astype(np.float64), mesh.indices.astype(np.int64)
    closed = bool(closed) and len(points) >= 3
    tangents, normals = frames(points, closed)
    ring_positions, ring_normals = _rings(points, tangents, normals, radius, segments)
    positions = [ring_positions.reshape(-1, 3)]
    out_normals = [ring_normals.reshape(-1, 3)]
    triangles = [_side_triangles(len(points), segments, closed)]
    if not closed:
        offset = len(points) * segments
        for end in (0, -1):
            cap_positions, cap_normals, cap_triangles = _cap(points, tangents, normals, radius, segments, end, offset)
            positions.append(cap_positions)
            out_normals.append(cap_normals)
            triangles.append(cap_triangles)
            offset += len(cap_positions)
    vertices = np.vstack(positions)
    vertex_normals = np.vstack(out_normals)
    indices = np.concatenate(triangles)
    face = np.cross(vertices[indices[:, 1]] - vertices[indices[:, 0]], vertices[indices[:, 2]] - vertices[indices[:, 0]])
    flip = np.einsum("ij,ij->i", face, vertex_normals[indices].sum(axis=1)) < 0
    indices[flip] = indices[flip][:, ::-1]
    return vertices, vertex_normals, indices


def tube_mesh(scene: object, row: int, segments: int) -> TriMesh:
    """The world-space tube of one knot row (object-space sweep + the row's instance affine)."""
    payload = scene.aux_k[int(scene.aux[row])]  # type: ignore[attr-defined]
    n = int(payload[0])
    beads = np.array([[payload[1 + 3 * i], payload[2 + 3 * i], payload[3 + 3 * i]] for i in range(n)], np.float64)
    closed = bool(int(payload[3 * n + 1]))
    radius = float(payload[3 * n + 2])
    positions, normals, indices = sweep_tube(beads, closed, radius, segments)
    x = scene.xform[row]  # type: ignore[attr-defined]
    linear, offset = x[:, :3].astype(np.float64), x[:, 3].astype(np.float64)
    positions = positions @ linear.T + offset
    normals = normalise(normals @ cofactor(linear[None, :, :])[0].T)
    if np.linalg.det(linear) < 0:
        indices = indices[:, ::-1]
    colors = np.broadcast_to(scene.rgba[row], (len(positions), 4)).astype(np.float32)  # type: ignore[attr-defined]
    owners = np.full(len(indices), row, np.int64)
    return TriMesh(positions.astype(np.float32), normals.astype(np.float32), colors, indices.astype(np.uint32), owners)
```

- [ ] **Step 4: Run the test to verify it passes**

```bash
uv run pytest tests/unit/core/test_knot_sweep.py -q
```

Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/structura/core/geometry/knot_sweep.py tests/unit/core/test_knot_sweep.py
git commit -m "knots: sweep one continuous tube per component"
```

---

### Task 5: Use the sweep in tessellation and the preview

**Files:**
- Modify: `src/structura/core/geometry/v2_shapes.py`
- Modify: `tests/unit/core/test_knot_script.py`
- Modify: `tests/render/test_v2_solids.py`

**Interfaces:**
- Consumes: `tube_mesh` from Task 4.
- Produces: `knot_tube(scene, rows, segments)` returns a continuous, capped, world-space `TriMesh`; the preview
  and OBJ export use it automatically.

- [ ] **Step 1: Add the failing tessellation assertions**

In `tests/unit/core/test_knot_script.py`, extend `test_a_script_knot_tessellates_and_previews`:

```python
def test_a_script_knot_tessellates_and_previews() -> None:
    scene = _build(TREFOIL)
    mesh = tessellate(scene, TessOptions(lod="ultra"))
    assert mesh.triangles > 100 and np.allclose(np.linalg.norm(mesh.normals, axis=1), 1.0, atol=1e-4)
    assert len(preview_scene(scene).triangles) > 100
    edges = np.sort(np.concatenate([mesh.indices[:, [0, 1]], mesh.indices[:, [1, 2]], mesh.indices[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    assert (counts != 2).sum() == 0  # one watertight tube, not separate per-span cylinders
```

- [ ] **Step 2: Run it to verify it fails**

```bash
uv run pytest tests/unit/core/test_knot_script.py::test_a_script_knot_tessellates_and_previews -q
```

Expected: fail on the boundary-edge assertion, because the old tessellator emits one closed cylinder per span
(each span is watertight, but the spans do not share vertices; the union is not one tube).

- [ ] **Step 3: Replace the old `knot_tube` body**

In `src/structura/core/geometry/v2_shapes.py`:

- Replace the import line `from .trimesh import TriMesh, beams, instanced, normalise` with:

```python
from .trimesh import TriMesh, beams, instanced
```

- Add `from .knot_sweep import tube_mesh` after the `unit_shapes` import.
- Delete `_round_beam` and the old `knot_tube` body. Replace them with:

```python
def knot_tube(scene: SceneIR, rows: np.ndarray, segments: int) -> TriMesh:
    """Continuous round tubes for the knot rows of a chunk (KNOTS_TUBE_PLAN: one swept tube per component)."""
    return TriMesh.concat([tube_mesh(scene, int(row), segments) for row in rows])
```

- [ ] **Step 4: Run the knot and solid tests**

```bash
uv run pytest tests/unit/core/test_knot_script.py tests/unit/core/test_knot_sweep.py tests/render/test_v2_solids.py -q
```

Expected: all pass. The silhouette test still compares the SDF's capsule union with the new swept tube; the
caps are hemispherical, so the coverage difference stays below the 0.01 threshold.

- [ ] **Step 5: Commit**

```bash
git add src/structura/core/geometry/v2_shapes.py tests/unit/core/test_knot_script.py
git commit -m "knots: tessellate with the continuous sweep"
```

---

### Task 5a: Fix the knot AABB in the packer

**Files:**
- Modify: `src/structura/render/pack.py`
- Modify: `src/structura/render/kernels/shapes.py`
- Modify: `src/structura/render/kernels/solids.py`
- Modify: `tests/render/test_v2_solids.py`

**Why:** the visual check found that catalogue knots (authored around the origin, e.g. `-0.5 … 0.5`) were
clipped to the quarter of the knot inside the unit cube. `_knots` packed the unit cube's world AABB, and
`hit_knot` clipped its ray with `unit_box_span`, but a knot's beads are not in `[0,1]³`. The mesh path already
used the beads, so preview triangles and the SDF disagreed.

- [x] **Step 1: Write the failing test**

`test_a_knot_authored_around_the_origin_is_not_clipped_by_the_unit_cube` compares the coverage of the same ring
authored at the origin and shifted into `[0,1]³`; it failed before the fix (the centred ring lost its
negative-coordinate part).

- [x] **Step 2: Derive the frame from the beads**

`_knot_bounds` transforms the payload's beads by the instance affine, pads by `radius × ‖linear‖` (an upper
bound for the transformed sphere) and returns the world AABB. `_knots` uses it instead of `box_bounds`.

- [x] **Step 3: Generalise the SDF's span**

`shapes.box_span(o, inv, lo, hi)` holds the slab test; `unit_box_span` delegates to it. `hit_knot` computes the
beads' object-space AABB (plus the radius) and calls `box_span`, so the trace starts at the tube, not at the
unit cube. A zero-bead payload misses immediately.

- [x] **Step 4: Run the tests**

```bash
uv run pytest tests/render/test_v2_solids.py -q
```

Expected: 13 passed, including the new centred-vs-shifted coverage test.

- [x] **Step 5: Commit**

```bash
git add src/structura/render/pack.py src/structura/render/kernels/shapes.py src/structura/render/kernels/solids.py tests/render/test_v2_solids.py
git commit -m "knots: frame and trace the beads, not the unit cube"
```

---

### Task 6: Fix the one-bead open knot in the precision renderer

**Files:**
- Modify: `src/structura/render/kernels/solids.py`
- Modify: `tests/render/test_v2_solids.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `hit_knot` treats an open one-bead component as a sphere, matching the mesh.

- [ ] **Step 1: Write the failing test**

Append to `tests/render/test_v2_solids.py`:

```python
def test_an_open_one_bead_knot_is_a_sphere() -> None:
    scene = _knot_scene([(0.5, 0.5, 0.5)], False, radius=0.1)
    assert _coverage(scene, scene).mean() > 0.01
```

- [ ] **Step 2: Run it to verify it fails**

```bash
uv run pytest tests/render/test_v2_solids.py::test_an_open_one_bead_knot_is_a_sphere -q
```

Expected: fail because `hit_knot` skips the only segment when the component is open, so the coverage is zero.

- [ ] **Step 3: Treat a one-bead open component as a point**

In `src/structura/render/kernels/solids.py::hit_knot`, change:

```python
        for i in range(count):
            j = i + 1
            if j >= count:
                if not closed:
                    continue
                j = 0
```

to:

```python
        for i in range(count):
            j = i + 1
            if j >= count:
                if not closed and count > 1:
                    continue
                j = 0  # a closed loop wraps; an open one-bead component is a sphere
```

- [ ] **Step 4: Run the solid tests**

```bash
uv run pytest tests/render/test_v2_solids.py -q
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add src/structura/render/kernels/solids.py tests/render/test_v2_solids.py
git commit -m "knots: render a one-bead open knot as a sphere"
```

---

### Task 7: Invalidate the cached thumbnails and update the docs

**Files:**
- Modify: `src/structura/ui/panels/knot_gallery.py`
- Modify: `planning/KNOTS_TAB_PLAN.md`
- Modify: `docs/14-ui-ux.md`

**Interfaces:**
- Consumes: nothing.
- Produces: fresh thumbnails for the new tube geometry; documented geometry decisions.

- [ ] **Step 1: Bump the thumbnail style**

In `src/structura/ui/panels/knot_gallery.py`, change:

```python
STYLE = 2  # thumbnail rendering version (2: framed knots and example script views)
```

to:

```python
STYLE = 3  # thumbnail rendering version (3: smoothed, continuous knot tubes)
```

- [ ] **Step 2: Update the plan's geometry item**

In `planning/KNOTS_TAB_PLAN.md` §9 item 3, replace the body with:

```markdown
3. **Knot geometry fidelity:** resolved by `planning/KNOTS_TUBE_PLAN.md`. The rendered beads are smoothed with
   two Chaikin passes at compile time, then swept as one continuous tube per component; the tube radius is in
   object units and scales with the instance. Catmull-Rom smoothing, KnotPlot's `nseg`/`ncurve`/`twfix` display
   settings and per-component width are not imported.
```

- [ ] **Step 3: Add the UI limitations paragraph**

After the Panels table in `docs/14-ui-ux.md`, add:

```markdown
**Knot limitations.** Knot components are smoothed bead polylines rendered as continuous tubes: two Chaikin
passes at compile time round the catalogue's lattice corners, and open ends get hemispherical caps. The tube
radius is in object units, so it scales with the knot's `{ s … }` transform. Over/under crossings are derived
from the 3D embedding; KnotPlot display settings (`nseg`, `ncurve`, `twfix`) and crossing/invariant data are not
imported. The panel edits the block text only; it does not run relaxation or topology-changing operations.
```

- [ ] **Step 4: Run the documentation gates**

```bash
uv run python tools/gen_reference.py --check
uv run python tools/update_translations.py --check
```

Expected: both exit 0.

- [ ] **Step 5: Commit**

```bash
git add src/structura/ui/panels/knot_gallery.py planning/KNOTS_TAB_PLAN.md docs/14-ui-ux.md
git commit -m "knots: document and refresh the smoothed tubes"
```

---

### Task 8: Final gates and visual check

**Files:**
- Modify: `planning/KNOTS_TAB_PLAN.md` (change log)

- [ ] **Step 1: Run the focused tests**

```bash
uv run pytest tests/unit/core/test_knot_smooth.py tests/unit/core/test_knot_sweep.py tests/unit/core/test_knot_script.py tests/unit/core/test_knot_library.py tests/render/test_v2_solids.py -q
```

Expected: all pass.

- [ ] **Step 2: Run the non-UI suite and the golden corpus**

```bash
uv run pytest tests/unit tests/export tests/preview tests/render tests/services tests/parity -q
uv run pytest tests/golden -q
```

Expected: the non-UI suite passes; the golden corpus is `943 passed`.

- [ ] **Step 3: Run the repository gates**

```bash
uv run ruff check .
uv run ruff format --check src/structura/core/scene/knot_smooth.py src/structura/core/geometry/knot_sweep.py \
  src/structura/core/lang/compile/program.py src/structura/core/geometry/v2_shapes.py \
  src/structura/render/kernels/solids.py src/structura/ui/panels/knot_gallery.py \
  tests/unit/core/test_knot_smooth.py tests/unit/core/test_knot_sweep.py \
  tests/unit/core/test_knot_script.py tests/render/test_v2_solids.py
uv run mypy src/structura/core/scene/knot_smooth.py src/structura/core/geometry/knot_sweep.py
uv run lint-imports
uv run python tools/check_sizes.py
uv run python tools/gen_reference.py --check
uv run python tools/update_translations.py --check
```

Expected: every command exits 0. `mypy` may report the same pre-existing UI errors outside the changed modules;
the two new modules must be clean.

- [ ] **Step 4: Visually check the catalogue**

Launch the app from the repository root:

```bash
.venv/bin/structura-gui
```

Open the **Knots** panel and check `3_1`, `4_1`, `8_19`, `rgs_1`, `hopf`, and the **Golden Loop** example:

- each component is one continuous tube with no gaps at the bends;
- the closed loops have no visible seam;
- open components (if any) have round ends;
- the Scale slider changes both the knot's size and its tube thickness;
- the preview matches the precision render (Render tab) at a low sample count.

- [ ] **Step 5: Add the change-log entry**

Append to `planning/KNOTS_TAB_PLAN.md` §14:

```markdown
- **2026-12-03** — **Tube and smoothing fix** — the knot tessellator no longer draws one capped cylinder per
  bead span. The compile-time payload is smoothed with two Chaikin passes (adaptive to `MAX_BEADS`, with a
  non-adjacent clearance guard), and `core/geometry/knot_sweep.py` sweeps one continuous tube per component:
  shared rings, parallel-transport frames, a distributed closure twist and hemispherical caps at open ends. The
  tube is built in object space and transformed by the instance affine, so the radius scales with `{ s … }`.
  The precision renderer reads the same smoothed payload; a one-bead open component is now a sphere. Thumbnail
  `STYLE` is 3. Additive: the 1.5 golden corpus is unchanged (943).
```

- [ ] **Step 6: Commit**

```bash
git add planning/KNOTS_TAB_PLAN.md
git commit -m "knots: close out the tube and smoothing fix"
```

---

## 6. Verification summary

| Check | Expected |
|-------|----------|
| `tests/unit/core/test_knot_smooth.py` | 5 passed |
| `tests/unit/core/test_knot_sweep.py` | 5 passed |
| `tests/unit/core/test_knot_script.py` | all pass, payload is smoothed, block keeps authored beads |
| `tests/render/test_v2_solids.py` | silhouette match + one-bead sphere |
| Golden corpus | 943 passed |
| `ruff check .` | 0 |
| `ruff format --check` (changed files) | 0 |
| `mypy` (new modules) | 0 |
| `lint-imports` | 2 contracts kept |
| `tools/check_sizes.py` | 0 violations |
| `gen_reference --check`, `update_translations --check` | 0 |

---

## 7. Risks and fallbacks

- **Self-intersection at a tight bend.** The clearance guard falls back to fewer Chaikin passes when the
  smoothed curve's non-adjacent beads are closer than the tube diameter. It is a geometric guard, not a
  formal knot-invariant proof; the catalogue's clearances are large, and the panel has no relaxation or
  topology-changing operation.
- **Performance.** Two passes quadruple the bead count for small knots and double it for large ones (the
  largest catalogue knot goes from 230 to 920 beads, under the 1024 payload limit). The sweep vectorises the
  side triangles; the frames are one Python loop over beads. If a future catalogue is much larger, use
  `tools/knot_benchmark.py` (from the close-out plan) before committing the data.
- **Silhouette tolerance.** If the new swept tube and the SDF's capsule union differ at a sharp joint by more
  than the existing 0.01 coverage threshold, prefer increasing the bead density (one more Chaikin pass for
  that knot) over loosening the test.
- **Smoothing changes the rendered payload.** The `knot NAME { … }` block keeps the authored beads; the
  payload is the rendered representation. Tests that compared the payload to the authored beads now compare it
  to `smooth_beads(...)`; the block-text round trip is tested separately.

---

## 8. Optional follow-ups (not in this plan)

- **Relaxation / energy minimisation** for rounder knots than Chaikin can produce. This would be a new
  operation with a topology guard and an explicit opt-in; do not mix it into this fix.
- **Crossing metadata and over/under shading.** Still derived from the embedding; see the close-out plan's
  optional extension B.
- **Bulk catalogue (202 or 3,000+ knots).** See the close-out plan's optional extension C; measure with the
  benchmark first.
- **Per-component width / KnotPlot display settings.** `nseg`, `ncurve`, `twfix` and per-component width remain
  unimported.
