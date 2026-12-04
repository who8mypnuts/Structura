# Knots Open-Items Close-Out Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the six open items left in `planning/KNOTS_TAB_PLAN.md` §9 with explicit decisions, one missing example-fidelity action, and a repeatable knot-build benchmark.

**Architecture:** Decisions first: record what is supported and what is deliberately out of scope, then add a small verifier for KnotPlot's `.ascii` files (they are 4D regular-cell dumps, not knot coordinates), an “Open Example” action that preserves a bundled example's full script, and a benchmark tool that makes the scale risk measurable. No v1/v2 semantics or golden corpus changes.

**Tech Stack:** Python 3.12+, `uv`, `pytest`, PySide6, NumPy. The Knots work lives in `src/structura/core/scene/knot*`, `src/structura/core/lang/v2/knot_block.py`, and `src/structura/ui/panels/knot*.py`.

## Global Constraints

- Additive only: the Structure Synth 1.5 golden corpus must stay at **943 passed**.
- Do not change v1/v2 language semantics for ordinary structures.
- Keep the repository gates green: `ruff check`, `ruff format --check` on changed files, `mypy --strict` on changed modules, `lint-imports` (2 contracts), `tools/check_sizes.py` (0 violations), `tools/gen_reference.py --check`, `tools/update_translations.py --check`.
- Size limits: 400 code lines/module, 300/class, 50/function, nesting depth 4.
- Work from `7053e86 phase 4 completed` on branch `Knotty`.
- Do not commit `uv.lock` or the generated `src/structura/resources/i18n/structura_de.qm`.
- No new runtime dependency.

---

## Decisions to confirm

These are the recommended defaults. The tasks below assume them; if a question changes an answer, adjust the task before starting.

1. **ASCII (`.ascii`)** — the files are 4D regular-cell dumps: `N`, `N` rows of `x y z w`, `E`, `E` edge pairs, and an optional face section (`F`, then `F` rows of `k i0 …`). `108cell.ascii`/`109cell.ascii` have no face section. They are **not** knot coordinates. Close the item with a verifier and documentation; do not wire a 4D importer into the Knots panel.
2. **Geometry** — Geometry is now handled by `planning/KNOTS_TUBE_PLAN.md`: two Chaikin passes at compile time and a continuous swept tube. The "keep linear bead spans" recommendation below is superseded. KnotPlot display settings (`nseg`, `ncurve`, `twfix`, `cheapo`/`luxo`) are still not imported.
3. **Topology safety** — the panel edits text only. It has no relaxation, cut/join, or other topology-changing operation, so there is no silent topology change path. Any future operation must be opt-in and preserve bead order.
4. **Crossings** — over/under is derived from the 3D embedding; no crossing pairs are stored. No crossing-aware shading or crossing editor is in scope.
5. **Scale** — keep the curated 58-knot catalogue. Add a benchmark so a future 202- or 3,000-knot catalogue can be measured; bulk import is a separate effort.
6. **Invariants/measurements** — remain a non-goal (Gauss/Dowker/Alexander/etc. stay in KnotPlot, not in the panel).
7. **Examples** — an example tile loads its first knot block into the panel (current behaviour), and a new **Open Example** action opens the example's full script (materials, camera, look) as an unsaved editor tab.

---

## File Structure

- Modify: `planning/KNOTS_TAB_PLAN.md` — add §15 with the decisions above; point §9 at it.
- Modify: `docs/14-ui-ux.md` — add the Knots limitations paragraph.
- Create: `tools/knotplot_ascii.py` — read-only verifier for the demo `.ascii` regular-cell files.
- Create: `tests/unit/core/test_knotplot_ascii.py` — proves the format from `5cell.ascii` and `108cell.ascii`.
- Modify: `src/structura/ui/panels/knots.py` — `Open Example` button, `example_text()`, `open_example()`.
- Modify: `tests/ui/test_knots_panel.py` — full-script example coverage.
- Create: `tools/knot_benchmark.py` — build-time benchmark over the curated catalogue.
- Create: `tests/unit/core/test_knot_benchmark.py` — verifies the benchmark reports each requested knot.

---

## Task 1: Record the open-item decisions

**Files:**
- Modify: `planning/KNOTS_TAB_PLAN.md` (append a new §15; update the §9 lead-in)
- Modify: `docs/14-ui-ux.md` (Knots limitations paragraph)

**Interfaces:**
- Consumes: nothing.
- Produces: the written decisions that Tasks 2–4 implement.

- [ ] **Step 1: Append §15 to `planning/KNOTS_TAB_PLAN.md`**

Append after the Phase 4 change-log entry:

```markdown
---

## 15. Open-item decisions (2026-12-03)

The six items in §9 are closed as follows; none of them changes the shipped v1/v2 language or the golden
corpus.

1. **KnotPlot `.ascii` files** — `planning/knotplot/demos/*.ascii` are 4D regular-cell dumps, not knot
   coordinates: a vertex count, that many `x y z w` rows, an edge count, that many vertex-index pairs, and an
   optional face section (a face count, then one row per face starting with its vertex count).
   `108cell.ascii`/`109cell.ascii` stop after the edge list. The knot catalogue continues to use
   `demos/bfacf/initial/*_coords.txt`; a 4D importer is not in scope. `tools/knotplot_ascii.py` verifies the
   format.
2. **Geometry** — knot components remain linear bead polylines. The tube radius is in scene units and comes from
   the catalogue/block. KnotPlot's display settings (`nseg`, `ncurve`, `twfix`, `cheapo`/`luxo`) are not
   imported. Catmull-Rom smoothing is a future opt-in, not part of this close-out.
3. **Topology safety** — the panel edits text only. It has no relaxation, cut/join, or other topology-changing
   operation, so no edit can silently change the knot type. Any future operation must be opt-in and preserve
   bead order.
4. **Crossings** — over/under is derived from the 3D embedding; no crossing pairs are stored. Crossing-aware
   shading and a crossing editor are out of scope.
5. **Scale** — the curated catalogue stays at 58 knots. `tools/knot_benchmark.py` measures build time per knot;
   bulk import of the remaining KnotPlot samples (or the claimed 3,000+ catalogue) is a separate effort.
6. **Invariants/measurements** — Gauss, Dowker, Alexander, HOMFLY and related measurements remain a non-goal
   (KnotPlot owns them).
```

Then change the §9 heading lead-in from “Risks and open questions” to “Risks and open questions (resolved in §15)” so the two sections stay linked.

- [ ] **Step 2: Add the limitations paragraph to `docs/14-ui-ux.md`**

After the Panels table, add:

```markdown
**Knot limitations.** Knot components are bead polylines: tube spans are straight, the radius is in scene
units, and over/under crossings are derived from the embedding. KnotPlot display settings (`nseg`, `ncurve`,
`twfix`) and crossing/invariant data are not imported. The panel edits the block text only; it does not run
relaxation or topology-changing operations. Bundled examples load their first `knot` block into the panel;
**Open Example** opens the example's full script (materials, camera and look included).
```

- [ ] **Step 3: Run the documentation gates**

Run:
```bash
uv run python tools/gen_reference.py --check
uv run python tools/update_translations.py --check
```
Expected: both exit 0.

- [ ] **Step 4: Commit**

```bash
git add planning/KNOTS_TAB_PLAN.md docs/14-ui-ux.md
git commit -m "knots: record open-item decisions"
```

---

## Task 2: Verify the KnotPlot `.ascii` regular-cell format

**Files:**
- Create: `tools/knotplot_ascii.py`
- Create: `tests/unit/core/test_knotplot_ascii.py`

**Interfaces:**
- Produces: `Cell` (frozen dataclass with `vertices`, `edges`, `faces`) and `read_cell(path: Path) -> Cell`.
- Consumes: only `planning/knotplot/demos/*.ascii`; no production import.

- [ ] **Step 1: Write the failing test**

Create `tests/unit/core/test_knotplot_ascii.py`:

```python
"""KnotPlot's demo `.ascii` files are 4D regular-cell dumps (KNOTS_TAB_PLAN §15)."""

from __future__ import annotations

from tools.knotplot_ascii import DEMOS, read_cell


def test_5cell_has_vertices_edges_and_faces() -> None:
    cell = read_cell(DEMOS / "5cell.ascii")
    assert len(cell.vertices) == 5
    assert len(cell.edges) == 10
    assert len(cell.faces) == 10
    assert cell.vertices[0] == (0.0, 0.0, 0.0, 2.0)


def test_108cell_stops_after_the_edge_list() -> None:
    cell = read_cell(DEMOS / "108cell.ascii")
    assert len(cell.vertices) == 4284
    assert len(cell.edges) == 4046
    assert cell.faces == ()
```

- [ ] **Step 2: Run it to verify it fails**

Run:
```bash
uv run pytest tests/unit/core/test_knotplot_ascii.py -q
```
Expected: FAIL with `ModuleNotFoundError: No module named 'tools.knotplot_ascii'`.

- [ ] **Step 3: Implement the verifier**

Create `tools/knotplot_ascii.py`:

```python
"""Read KnotPlot's demo `.ascii` regular-cell files (KNOTS_TAB_PLAN §15).

The format is a 4D polytope dump, not a knot coordinate list:

    N
    x y z w          (N lines)
    E
    a b              (E lines)
    F                (optional; absent in 108cell/109cell)
    k i0 i1 …        (F lines)

`read_cell` is a read-only verifier used by the tests; nothing in the app imports it.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ROOT / "planning" / "knotplot" / "demos"


@dataclass(frozen=True)
class Cell:
    """One KnotPlot ASCII regular cell."""

    vertices: tuple[tuple[float, float, float, float], ...]
    edges: tuple[tuple[int, int], ...]
    faces: tuple[tuple[int, ...], ...] = ()


def read_cell(path: Path) -> Cell:
    """Reads one `.ascii` cell; the face section is optional.

    Args:
        path: The `.ascii` file.

    Returns:
        The vertices, edges and (possibly empty) faces.
    """
    rows = [line.split() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cursor = 0

    def take() -> list[str]:
        nonlocal cursor
        row = rows[cursor]
        cursor += 1
        return row

    count = int(take()[0])
    vertices = tuple(tuple(float(value) for value in take()) for _ in range(count))
    edge_count = int(take()[0])
    edges = tuple((int(pair[0]), int(pair[1])) for pair in (take() for _ in range(edge_count)))
    faces: tuple[tuple[int, ...], ...] = ()
    if cursor < len(rows):
        face_count = int(take()[0])
        faces = tuple(tuple(int(value) for value in take()[1:]) for _ in range(face_count))
    return Cell(vertices, edges, faces)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    cell = read_cell(args.path)
    print(f"{args.path.name}: {len(cell.vertices)} vertices, {len(cell.edges)} edges, {len(cell.faces)} faces")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run:
```bash
uv run pytest tests/unit/core/test_knotplot_ascii.py -q
```
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add tools/knotplot_ascii.py tests/unit/core/test_knotplot_ascii.py
git commit -m "knots: verify knotplot ascii cell format"
```

---

## Task 3: Open a bundled example's full script

**Files:**
- Modify: `src/structura/ui/panels/knots.py` (buttons, `example_text`, `open_example`)
- Modify: `tests/ui/test_knots_panel.py` (full-script coverage)

**Interfaces:**
- Consumes: `KnotGallery.example_script(name) -> str | None` and the existing `open_editor_requested(str, str)` signal.
- Produces: `KnotsPanel.example_text() -> str | None` and `KnotsPanel.open_example() -> None`; `KnotsPanel.example_button: QPushButton`.

- [ ] **Step 1: Write the failing test**

Append to `tests/ui/test_knots_panel.py`:

```python
def test_open_example_opens_the_full_script(window: MainWindow) -> None:
    panel = window.knots
    panel.load_example("Linked Rings")
    text = panel.example_text()
    assert text is not None
    assert "camera {" in text and "knot hopf {" in text
    assert panel.example_button.isEnabled()
    before = window.tabs.count()
    panel.open_example()
    assert window.tabs.count() == before + 1
    tab = window.tabs.current()
    assert tab is not None and tab.path is None
    assert "knot hopf {" in tab.text()
    panel.load_knot("trefoil")
    assert panel.example_text() is None
    assert not panel.example_button.isEnabled()
```

- [ ] **Step 2: Run it to verify it fails**

Run:
```bash
QT_QPA_PLATFORM=offscreen uv run pytest tests/ui/test_knots_panel.py::test_open_example_opens_the_full_script -q
```
Expected: FAIL with `AttributeError: 'KnotsPanel' object has no attribute 'example_text'`.

- [ ] **Step 3: Add the button and methods**

In `_buttons()` add:

```python
        self.example_button = QPushButton(tr("Open Example"))
        self.example_button.setEnabled(False)
        self.example_button.clicked.connect(self.open_example)
```

In `_layout()`, add it to the actions row:

```python
        actions.addWidget(self.example_button)
```

In `load_knot()`, `new_knot()`, and `load_text()`, disable it when the source changes:

```python
        self.example_button.setEnabled(False)
```

In `load_example()`, enable it after a successful load:

```python
        if text is not None and self.load_text(text):
            self._example = name
            self.gallery.select(name)
            self.example_button.setEnabled(True)
```

Add these methods next to `loaded()`:

```python
    def example_text(self) -> str | None:
        """The full script of the loaded bundled example (None for a curated or edited knot)."""
        return self.gallery.example_script(self._example) if self._example else None

    def open_example(self) -> None:
        """Open Example: the full bundled example script (materials, camera and look included)."""
        text = self.example_text()
        if text is None:
            self.message.emit(tr("Load an example first"))
            return
        self.open_editor_requested.emit(text, f"{knot_name(self._example or 'example')}.es")
```

- [ ] **Step 4: Run the UI test file**

Run:
```bash
QT_QPA_PLATFORM=offscreen uv run pytest tests/ui/test_knots_panel.py -q
```
Expected: `21 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/structura/ui/panels/knots.py tests/ui/test_knots_panel.py
git commit -m "knots: open the full example script"
```

---

## Task 4: Add a repeatable knot build benchmark

**Files:**
- Create: `tools/knot_benchmark.py`
- Create: `tests/unit/core/test_knot_benchmark.py`

**Interfaces:**
- Produces: `Timing(name: str, rows: int, milliseconds: float)` and `measure(names: Sequence[str] | None = None, repeat: int = 3) -> list[Timing]`.
- Consumes: `knots()`, `knot_script()`, `compile_script()`, `build_scene()`.

- [ ] **Step 1: Write the failing test**

Create `tests/unit/core/test_knot_benchmark.py`:

```python
"""The knot benchmark reports the build cost of the requested catalogue entries (KNOTS_TAB_PLAN §15)."""

from __future__ import annotations

from tools.knot_benchmark import measure


def test_measure_reports_each_requested_knot() -> None:
    timings = measure(["trefoil", "hopf"], repeat=1)
    assert [timing.name for timing in timings] == ["trefoil", "hopf"]
    assert all(timing.rows > 0 and timing.milliseconds >= 0.0 for timing in timings)


def test_measure_defaults_to_the_whole_catalogue() -> None:
    timings = measure(repeat=1)
    assert len(timings) == len({timing.name for timing in timings})
    assert "trefoil" in {timing.name for timing in timings}
```

- [ ] **Step 2: Run it to verify it fails**

Run:
```bash
uv run pytest tests/unit/core/test_knot_benchmark.py -q
```
Expected: FAIL with `ModuleNotFoundError: No module named 'tools.knot_benchmark'`.

- [ ] **Step 3: Implement the benchmark**

Create `tools/knot_benchmark.py`:

```python
"""Measure the build cost of the curated knots (KNOTS_TAB_PLAN §15: the scale risk).

This is a developer tool, not part of the app:

    python tools/knot_benchmark.py                 # every curated knot, best of 3
    python tools/knot_benchmark.py trefoil hopf    # selected knots
    python tools/knot_benchmark.py --repeat 5      # more runs per knot
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass

from structura.core.build.api import build_scene
from structura.core.lang.api import compile_script
from structura.core.scene.knot_library import knots
from structura.core.scene.knot_script import knot_script


@dataclass(frozen=True)
class Timing:
    """One knot's best build time and object count."""

    name: str
    rows: int
    milliseconds: float


def measure(names: Sequence[str] | None = None, repeat: int = 3) -> list[Timing]:
    """Builds each knot ``repeat`` times and keeps the fastest run.

    Args:
        names: Catalogue names; None means every curated knot.
        repeat: Runs per knot (at least 1).

    Returns:
        One ``Timing`` per name, in the requested order.
    """
    chosen = list(knots()) if names is None else list(names)
    runs = max(1, repeat)
    timings = []
    for name in chosen:
        text = knot_script(knots()[name])
        best = float("inf")
        rows = 0
        for _ in range(runs):
            start = time.perf_counter()
            scene = build_scene(compile_script(text).program).scene
            best = min(best, (time.perf_counter() - start) * 1000.0)
            rows = len(scene)
        timings.append(Timing(name, rows, best))
    return timings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    for timing in measure(args.names or None, args.repeat):
        print(f"{timing.name:20s} {timing.rows:4d} rows {timing.milliseconds:8.2f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the benchmark tests and the tool**

Run:
```bash
uv run pytest tests/unit/core/test_knot_benchmark.py -q
uv run python tools/knot_benchmark.py trefoil hopf --repeat 1
```
Expected: `2 passed`; two lines like `trefoil 1 rows … ms` and `hopf 2 rows … ms`.

- [ ] **Step 5: Commit**

```bash
git add tools/knot_benchmark.py tests/unit/core/test_knot_benchmark.py
git commit -m "knots: add build benchmark"
```

---

## Task 5: Final gates and close-out

**Files:**
- Modify: `planning/KNOTS_TAB_PLAN.md` (change log: record the close-out commit)
- No source changes beyond Tasks 1–4.

- [ ] **Step 1: Run the focused tests**

```bash
QT_QPA_PLATFORM=offscreen uv run pytest tests/ui/test_knots_panel.py tests/unit/core/test_knotplot_ascii.py tests/unit/core/test_knot_benchmark.py -q
```
Expected: all pass (21 UI + 2 ASCII + 2 benchmark).

- [ ] **Step 2: Run the non-UI suite and the golden corpus**

```bash
uv run pytest tests/unit tests/export tests/preview tests/render tests/services tests/parity -q
uv run pytest tests/golden -q
```
Expected: non-UI suite passes; golden corpus `943 passed`.

- [ ] **Step 3: Run the repository gates**

```bash
uv run ruff check .
uv run ruff format --check src/structura/ui/panels/knots.py tools/knotplot_ascii.py tools/knot_benchmark.py tests/ui/test_knots_panel.py tests/unit/core/test_knotplot_ascii.py tests/unit/core/test_knot_benchmark.py
uv run mypy src/structura/ui/panels/knots.py
uv run lint-imports
uv run python tools/check_sizes.py
uv run python tools/gen_reference.py --check
uv run python tools/update_translations.py --check
```
Expected: every command exits 0.

- [ ] **Step 4: Add the change-log entry**

Append to `planning/KNOTS_TAB_PLAN.md` §14:

```markdown
- **2026-12-03** — **Open items closed** — the six §9 items are recorded as decisions in §15. Added
  `tools/knotplot_ascii.py` (verifies the 4D regular-cell `.ascii` format), `tools/knot_benchmark.py` (build
  timing per curated knot) and the panel's **Open Example** action (opens a bundled example's full script).
  Geometry stays linear, crossings stay embedding-derived, and the catalogue stays curated at 58. Additive: the
  1.5 golden corpus is unchanged (943).
```

- [ ] **Step 5: Commit**

```bash
git add planning/KNOTS_TAB_PLAN.md
git commit -m "knots: close out open items"
```

---

## Optional extensions (only if the answers below change)

These are deliberately **not** tasks in the recommended scope. Turn one into a task only after the user confirms it.

### A. Opt-in Catmull-Rom smoothing

Touch `src/structura/core/scene/knot.py` (add `smooth: bool = False` to `KnotComponent`), `payload()` (append a
flag), `core/build/*` (pack it), `core/geometry/v2_shapes.py::knot_tube` (subdivide with Catmull-Rom before the
round beams), `render/kernels/solids.py` (ray cast the smoothed polyline, or keep the linear fallback and
document the preview/render difference), `core/lang/v2/knot_block.py` (`smooth true|false`), and the panel
(checkbox + `knot` block emission). Tests: bead-order preservation, closed/open smoothing, and a preview/render
silhouette comparison. This is a new plan, not a close-out task.

### B. Crossing metadata and over/under shading

Touch `core/scene/knot.py` (`crossings`), the TOML loader, `knot_block.py`, the renderer/preview shaders, and the
panel. Tests: catalogue round trip, crossing index bounds, and a known trefoil crossing count. This needs a
product decision about whether crossings are authored or derived.

### C. Bulk catalogue (202 or 3,000+ knots)

Extend `tools/convert_knots.py` with an `--all` selection (202 `*_coords.txt` files are present), add a
`--limit`/category policy, and use `tools/knot_benchmark.py` to record build and thumbnail times. Decide whether
the gallery should lazy-load thumbnails for a large catalogue before committing the data.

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
