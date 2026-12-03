"""The Knots panel's gallery (KNOTS_TAB_PLAN Phase 3): the curated knots as a searchable thumbnail grid.

Thumbnails are the script-view renders of ``render/thumbnail.py`` (one short compute-lane job at a time, cached
on disk by the knot's script text), the same pattern as the Examples panel. With STRUCTURA_PREVIEW=off or
STRUCTURA_THUMBNAILS=off (tests, headless use) no thumbnails are made.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import numpy as np
import platformdirs
from PIL import Image
from PySide6.QtCore import QObject, QSize, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ... import __version__
from ...core.scene.knot_library import knots
from ...core.scene.knot_script import knot_script
from ...render.thumbnail import script_thumbnail
from ...services.jobs import FunctionJob, JobContext, JobRunner, Lane
from ..i18n import tr

TILE = (104, 78)  # two columns fit the side bar
STYLE = 1  # thumbnail rendering version: new tiles when it changes
CACHE = Path(platformdirs.user_cache_dir("structura")) / "knot-thumbnails"


def cache_file(text: str) -> Path:
    """Returns where a knot's thumbnail is cached (keyed by its script text, version, tile size and STYLE).

    Args:
        text: The knot's script text.
    """
    digest = hashlib.sha1(f"{text}|{__version__}|{TILE}|{STYLE}".encode()).hexdigest()
    return CACHE / f"{digest}.png"


def _qimage(rgb: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(rgb)
    height, width, _ = rgb.shape
    return QImage(rgb.data, width, height, 3 * width, QImage.Format.Format_RGB888).copy()


def _load_cached(entries: list[tuple[str, str]]) -> Any:
    def run(ctx: JobContext) -> tuple[dict[str, np.ndarray], list[tuple[str, str]]]:
        cached, missing = {}, []
        for name, text in entries:
            file = cache_file(text)
            if file.exists():
                cached[name] = np.asarray(Image.open(file).convert("RGB"))
            else:
                missing.append((name, text))
        return cached, missing

    return run


def _render(name: str, text: str) -> Any:
    """The compute-lane job that renders one knot tile and caches it (a blank tile when the knot fails)."""

    def run(ctx: JobContext) -> tuple[str, np.ndarray]:
        """Renders the knot with its own camera and look."""
        try:
            rgb, _ = script_thumbnail(text, TILE, script_view=True)
        except Exception:  # a knot that does not build still gets a (blank) tile
            rgb = np.zeros((TILE[1], TILE[0], 3), np.uint8)
        CACHE.mkdir(parents=True, exist_ok=True)
        Image.fromarray(rgb).save(cache_file(text))
        return name, rgb

    return run


class KnotThumbnails(QObject):
    """Loads cached knot thumbnails, then renders the missing ones one job at a time."""

    ready = Signal(str, object)  # knot name, QImage

    def __init__(self, runner: JobRunner, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.runner = runner
        self.missing: list[tuple[str, str]] = []
        self.started = False

    def start(self, entries: list[tuple[str, str]]) -> None:
        off = os.environ.get("STRUCTURA_PREVIEW", "auto").lower() == "off"
        if self.started or off or os.environ.get("STRUCTURA_THUMBNAILS", "on").lower() == "off":
            return
        self.started = True
        job = FunctionJob("knot thumbnails (cached)", Lane.IO, _load_cached(entries))
        self.runner.submit(job).finished.connect(self._cached)

    @Slot(object)
    def _cached(self, result: tuple[dict[str, np.ndarray], list[tuple[str, str]]]) -> None:
        cached, self.missing = result
        for name, rgb in cached.items():
            self.ready.emit(name, _qimage(rgb))
        self._next()

    def _next(self) -> None:
        if self.missing:
            name, text = self.missing.pop(0)
            job = FunctionJob(f"knot thumbnail {name}", Lane.COMPUTE, _render(name, text))
            self.runner.submit(job).finished.connect(self._rendered)

    @Slot(object)
    def _rendered(self, result: tuple[str, np.ndarray]) -> None:
        name, rgb = result
        self.ready.emit(name, _qimage(rgb))
        self._next()


class KnotGallery(QWidget):
    """Search, a thumbnail grid of the curated knots, and a signal for the knot the user picks."""

    chosen = Signal(str)

    def __init__(self, runner: JobRunner | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.search = QLineEdit()
        self.search.setAccessibleName(tr("Search knots"))
        self.search.setPlaceholderText(tr("Search knots"))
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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search)
        layout.addWidget(self.list)
        self.items: dict[str, QListWidgetItem] = {}
        self._fill()
        self.search.textChanged.connect(self._filter)
        self.list.itemActivated.connect(self._activate)
        self.list.itemDoubleClicked.connect(self._activate)
        self.thumbnails = KnotThumbnails(runner, self) if runner is not None else None
        if self.thumbnails is not None:
            self.thumbnails.ready.connect(self._thumbnail)

    def _fill(self) -> None:
        placeholder = QPixmap(*TILE)
        placeholder.fill(QColor(128, 128, 128, 60))
        for name, knot in knots().items():
            item = QListWidgetItem(QIcon(placeholder), name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(f"{name}\n{knot.doc}")
            self.list.addItem(item)
            self.items[name] = item

    def start(self) -> None:
        """Loads or renders the tiles (once; a no-op with previews or thumbnails off)."""
        if self.thumbnails is not None:
            self.thumbnails.start([(name, knot_script(knot)) for name, knot in knots().items()])

    def names(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def visible_names(self) -> list[str]:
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
        needle = self.search.text().lower()
        for item in self.items.values():
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _activate(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.ItemDataRole.UserRole)
        if name:
            self.chosen.emit(str(name))
