"""The Knots panel's gallery (KNOTS_TAB_PLAN Phases 3 and 4): the curated knots and the bundled knot examples as a
searchable, categorised thumbnail grid.

The catalogue is the curated library plus the scripts of ``resources/examples/knots`` (their first ``knot NAME { … }``
block), so the gallery has an Examples group beside the library categories. Thumbnails are ``render/thumbnail.py``
renders (one short compute-lane job at a time, cached on disk): library knots are framed, examples show their own
camera and look. Search ranks the matching names with the command palette's fuzzy score, and a category combo
narrows the catalogue. With STRUCTURA_PREVIEW=off or STRUCTURA_THUMBNAILS=off (tests, headless use) no thumbnails
are made.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import platformdirs
from PIL import Image
from PySide6.QtCore import QObject, QSize, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ... import __version__
from ...core.lang.v2.blocks import extract_blocks
from ...core.scene.knot import Knot
from ...core.scene.knot_library import categories, knots
from ...core.scene.knot_script import knot_script
from ...render.thumbnail import script_thumbnail
from ...services.jobs import FunctionJob, JobContext, JobRunner, Lane
from ..i18n import tr
from ..picker import fuzzy_score

TILE = (104, 78)  # two columns fit the side bar
STYLE = 2  # thumbnail rendering version (2: framed knots and example script views)
CACHE = Path(platformdirs.user_cache_dir("structura")) / "knot-thumbnails"
RESOURCES = Path(__file__).resolve().parents[2] / "resources"
EXAMPLES = RESOURCES / "examples" / "knots"
ALL = "All"
EXAMPLES_CATEGORY = "Examples"
CATEGORY = Qt.ItemDataRole.UserRole + 1
ORDER = Qt.ItemDataRole.UserRole + 2


@dataclass(frozen=True)
class Example:
    """A bundled knot example script: its display name, path, text and first knot block."""

    name: str
    path: Path
    text: str
    knot: Knot


@cache
def examples() -> tuple[Example, ...]:
    """The bundled knot example scripts, by display name (files without a knot block are skipped)."""
    found = []
    for path in sorted(EXAMPLES.glob("*.es"), key=lambda item: item.stem.lower()):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            extracted = extract_blocks(text)
        except Exception:  # a broken example must not stop the gallery from opening
            continue
        knot = next(iter(extracted.declarations.knots.values()), None)
        if knot is not None:
            found.append(Example(path.stem, path, text, knot))
    return tuple(found)


def cache_file(text: str, script_view: bool = False) -> Path:
    """Returns where a knot's thumbnail is cached (keyed by its script text, version, tile size, STYLE and view).

    Args:
        text: The knot's or example's script text.
        script_view: True when the tile shows the script's own camera and look.
    """
    digest = hashlib.sha1(f"{text}|{__version__}|{TILE}|{STYLE}|{script_view}".encode()).hexdigest()
    return CACHE / f"{digest}.png"


def _qimage(rgb: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(rgb)
    height, width, _ = rgb.shape
    return QImage(rgb.data, width, height, 3 * width, QImage.Format.Format_RGB888).copy()


def _load_cached(entries: list[tuple[str, str, bool]]) -> Any:
    def run(ctx: JobContext) -> tuple[dict[str, np.ndarray], list[tuple[str, str, bool]]]:
        cached, missing = {}, []
        for name, text, script_view in entries:
            file = cache_file(text, script_view)
            if file.exists():
                cached[name] = np.asarray(Image.open(file).convert("RGB"))
            else:
                missing.append((name, text, script_view))
        return cached, missing

    return run


def _render(name: str, text: str, script_view: bool) -> Any:
    """The compute-lane job that renders one tile and caches it (a blank tile when the knot fails)."""

    def run(ctx: JobContext) -> tuple[str, np.ndarray]:
        """Renders a framed knot, or an example with its own camera and look."""
        try:
            rgb, _ = script_thumbnail(text, TILE, script_view=script_view)
        except Exception:  # a knot that does not build still gets a (blank) tile
            rgb = np.zeros((TILE[1], TILE[0], 3), np.uint8)
        CACHE.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb).save(cache_file(text, script_view))
        return name, rgb

    return run


class KnotThumbnails(QObject):
    """Loads cached knot thumbnails, then renders the missing ones one job at a time."""

    ready = Signal(str, object)  # knot name, QImage

    def __init__(self, runner: JobRunner, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.runner = runner
        self.missing: list[tuple[str, str, bool]] = []
        self.started = False

    def start(self, entries: list[tuple[str, str, bool]]) -> None:
        off = os.environ.get("STRUCTURA_PREVIEW", "auto").lower() == "off"
        if self.started or off or os.environ.get("STRUCTURA_THUMBNAILS", "on").lower() == "off":
            return
        self.started = True
        job = FunctionJob("knot thumbnails (cached)", Lane.IO, _load_cached(entries))
        self.runner.submit(job).finished.connect(self._cached)

    @Slot(object)
    def _cached(self, result: tuple[dict[str, np.ndarray], list[tuple[str, str, bool]]]) -> None:
        cached, self.missing = result
        for name, rgb in cached.items():
            self.ready.emit(name, _qimage(rgb))
        self._next()

    def _next(self) -> None:
        if self.missing:
            name, text, script_view = self.missing.pop(0)
            job = FunctionJob(f"knot thumbnail {name}", Lane.COMPUTE, _render(name, text, script_view))
            self.runner.submit(job).finished.connect(self._rendered)

    @Slot(object)
    def _rendered(self, result: tuple[str, np.ndarray]) -> None:
        name, rgb = result
        self.ready.emit(name, _qimage(rgb))
        self._next()


class KnotGallery(QWidget):
    """Search, a thumbnail grid of the curated knots and bundled examples, and the user's pick."""

    chosen = Signal(str)  # a curated knot's name
    example_chosen = Signal(str)  # a bundled example's display name

    def __init__(self, runner: JobRunner | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.search = QLineEdit()
        self.search.setAccessibleName(tr("Search knots"))
        self.search.setPlaceholderText(tr("Search knots"))
        self.category = QComboBox()
        self.category.setAccessibleName(tr("Knot category"))
        groups = [tr(EXAMPLES_CATEGORY)] if examples() else []
        self.category.addItems([tr(ALL), *categories(), *groups])
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Knots"))
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(*TILE))
        self.list.setGridSize(QSize(TILE[0] + 12, TILE[1] + 30))
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setWordWrap(True)
        self.list.setUniformItemSizes(True)
        self.list.setMaximumHeight(190)
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.category)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.list)
        self.items: dict[str, QListWidgetItem] = {}
        self.scripts: dict[str, str] = {}  # an example's display name → its script text
        self._fill()
        self.search.textChanged.connect(self._filter)
        self.category.currentTextChanged.connect(self._filter)
        self.list.itemActivated.connect(self._activate)
        self.list.itemDoubleClicked.connect(self._activate)
        self.thumbnails = KnotThumbnails(runner, self) if runner is not None else None
        if self.thumbnails is not None:
            self.thumbnails.ready.connect(self._thumbnail)

    def _fill(self) -> None:
        placeholder = QPixmap(*TILE)
        placeholder.fill(QColor(128, 128, 128, 60))
        for order, (name, knot) in enumerate(knots().items()):
            self._add(name, knot.category, knot.doc, order, placeholder)
        for order, example in enumerate(examples(), start=len(knots())):
            if example.name in self.items:  # a display name must not shadow a curated knot
                continue
            self._add(example.name, tr(EXAMPLES_CATEGORY), example.knot.doc, order, placeholder)
            self.scripts[example.name] = example.text

    def _add(self, name: str, category: str, doc: str, order: int, placeholder: QPixmap) -> None:
        """Adds one gallery item (a curated knot or an example) in catalogue order."""
        item = QListWidgetItem(QIcon(placeholder), name)
        item.setData(Qt.ItemDataRole.UserRole, name)
        item.setData(CATEGORY, category)
        item.setData(ORDER, order)
        item.setToolTip(f"{name}\n{doc}")
        self.list.addItem(item)
        self.items[name] = item

    def start(self) -> None:
        """Loads or renders the tiles (once; a no-op with previews or thumbnails off)."""
        if self.thumbnails is None:
            return
        entries = [(name, knot_script(knot), False) for name, knot in knots().items()]
        entries += [(name, text, True) for name, text in self.scripts.items()]
        self.thumbnails.start(entries)

    def names(self) -> list[str]:
        """Every gallery name in catalogue order (curated knots first, then examples)."""
        return list(self.items)

    def example_names(self) -> list[str]:
        """The bundled example display names, in catalogue order."""
        return list(self.scripts)

    def example_script(self, name: str) -> str | None:
        """The script text of a bundled example (None for a curated knot's name)."""
        return self.scripts.get(name)

    def visible_names(self) -> list[str]:
        """The matching knots, best first (the order the gallery shows them in)."""
        return [self.list.item(i).text() for i in range(self.list.count()) if not self.list.item(i).isHidden()]

    def select(self, name: str) -> None:
        item = self.items.get(name)
        if item is not None:
            self.list.setCurrentItem(item)

    @Slot(object, object)
    def _thumbnail(self, name: str, image: QImage) -> None:
        item = self.items.get(name)
        if item is not None:
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def _filter(self) -> None:
        """Hide what the category and the query exclude, and rank the matches (best first)."""
        needle, group = self.search.text().strip(), self.category.currentText()
        matches: list[tuple[int, int, QListWidgetItem]] = []
        for item in self.items.values():
            score = fuzzy_score(needle, item.text())
            shown = score is not None and (group == tr(ALL) or item.data(CATEGORY) == group)
            item.setHidden(not shown)
            if shown:
                matches.append((score or 0, int(item.data(ORDER)), item))
        matches.sort(key=lambda match: (-match[0], match[1]))
        for row, (_, _, item) in enumerate(matches):
            current = self.list.row(item)
            if current != row:
                self.list.insertItem(row, self.list.takeItem(current))

    def _activate(self, item: QListWidgetItem) -> None:
        name = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if name in self.scripts:
            self.example_chosen.emit(name)
        elif name:
            self.chosen.emit(name)
