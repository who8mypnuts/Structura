"""Knots dock panel (KNOTS_TAB_PLAN Phase 3): gallery, block editor, live preview and a save-as-script flow.

The panel is the single knot surface: pick a curated knot (or a knot block from a script), edit its components
and beads as text, see the built knot in a small compute viewport, and write it out as an ordinary
'#version 2' EisenScript tab or file. Materials, looks and lighting rigs are the existing v2 blocks, so the
saved structure renders and exports like any other script (``core.scene.knot_script`` is the emitter).

The preview is a second ``ComputeViewport`` with its own render document, so it never replaces the main
viewport's image. With STRUCTURA_PREVIEW=off (tests, headless use) the scene is still built and exposed for
assertions; only the render request is skipped.
"""

from __future__ import annotations

import math
import random
import re
from pathlib import Path

import numpy as np
from PySide6.QtCore import QTimer, Signal, Slot
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.build.api import build_scene
from ...core.lang.api import compile_script
from ...core.lang.diagnostics import Diagnostic
from ...core.lang.v2.knot_block import parse_knot
from ...core.scene.camera import framed
from ...core.scene.ir import SceneIR
from ...core.scene.knot import Knot, KnotComponent
from ...core.scene.knot_library import knots
from ...core.scene.knot_script import knot_block, knot_name, knot_script
from ...core.scene.light_rigs import apply_rig, rigs
from ...core.scene.material import Material, presets
from ...core.scene.material_script import material_text
from ...core.scene.script_blocks import put_block
from ...preview.instances import preview_scene
from ...render.post import LOOKS
from ...services.jobs import JobRunner
from ...services.render import RenderService
from ..fonts import use_code_font
from ..i18n import tr
from ..viewport.compute_viewport import ComputeViewport
from ..viewport.host import preferred_backend
from .knot_gallery import KnotGallery

NONE = "—"
KNOT_DOC = "viewport-knots"
DEBOUNCE_MS = 150
PREVIEW_HEIGHT = 180
MATERIAL = "knot_material"
KNOT_BLOCK = re.compile(r"(?ms)^[ \t]*knot[ \t]+([A-Za-z_]\w*)[ \t]*\{(.*?)^[ \t]*\}")


def starter_knot() -> Knot:
    """A small closed loop of beads for New: something to edit and preview at once."""
    beads = tuple(
        (0.5 * math.cos(t), 0.5 * math.sin(t), 0.12 * math.sin(3 * t))
        for t in (2 * math.pi * i / 24 for i in range(24))
    )
    component = KnotComponent(beads, True, 0.05, (0.82, 0.36, 0.22, 1.0))
    return Knot("new_knot", "A new knot: edit the beads below.", (component,))


def knot_body(knot: Knot) -> str:
    """The lines between the braces of a knot's block (what the panel's editor shows)."""
    return "\n".join(knot_block(knot).splitlines()[1:-1])


def knot_bounds(knot: Knot) -> tuple[np.ndarray, np.ndarray]:
    """The bounding box of a knot's beads, padded by its largest tube radius (light rigs are sized from it)."""
    points = np.array([bead for component in knot.components for bead in component.beads], np.float64)
    radius = max(component.radius for component in knot.components)
    return points.min(axis=0) - radius, points.max(axis=0) + radius


class KnotsPanel(QWidget):
    """Gallery + block editor + live preview + materials/lights/looks, and the save-as-script actions."""

    open_editor_requested = Signal(str, str)  # script text, suggested file name
    saved = Signal(object)  # Path written by Save as Script…
    message = Signal(str)

    def __init__(self, renders: RenderService, runner: JobRunner, parent: QWidget | None = None) -> None:
        """Builds the panel and loads the first curated knot.

        Args:
            renders: The render service (the preview viewport renders through it).
            runner: The job runner (gallery thumbnails).
            parent: The parent widget.
        """
        super().__init__(parent)
        self.current: Knot | None = None
        self.scene: SceneIR | None = None
        self._diagnostics: tuple[Diagnostic, ...] = ()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self.rebuild)
        self.gallery = KnotGallery(runner, self)
        self.name = QLineEdit()
        self.name.setAccessibleName(tr("Knot name"))
        self.body = QPlainTextEdit()
        self.body.setAccessibleName(tr("Knot block"))
        self.body.setMinimumHeight(170)
        use_code_font(self.body, 10)
        self.diagnostics = QLabel()
        self.diagnostics.setWordWrap(True)
        self.diagnostics.setObjectName("KnotDiagnostics")
        self.stats = QLabel()
        self.material = QComboBox()
        self.material.setAccessibleName(tr("Material preset"))
        self.look = QComboBox()
        self.look.setAccessibleName(tr("Look"))
        self.rig = QComboBox()
        self.rig.setAccessibleName(tr("Light rig"))
        self.preview = ComputeViewport(renders, self, doc=KNOT_DOC)
        self.preview.enabled = preferred_backend() != "off"
        self.preview.setFixedHeight(PREVIEW_HEIGHT)
        self.preview.setAccessibleName(tr("Knot preview"))
        self._buttons()
        self._layout()
        self._controls()
        self.gallery.chosen.connect(self.load_knot)
        self.name.textChanged.connect(self._timer.start)
        self.body.textChanged.connect(self._timer.start)
        self.material.currentTextChanged.connect(self.rebuild)
        self.look.currentTextChanged.connect(self.rebuild)
        self.rig.currentTextChanged.connect(self.rebuild)
        self.new_knot()

    # -- construction --------------------------------------------------------------------------------------
    def _buttons(self) -> None:
        self.new_button = QPushButton(tr("New"))
        self.random_button = QPushButton(tr("Random"))
        self.load_button = QPushButton(tr("Load…"))
        self.save_button = QPushButton(tr("Save as Script…"))
        self.editor_button = QPushButton(tr("Open in Editor"))
        self.new_button.clicked.connect(self.new_knot)
        self.random_button.clicked.connect(self.random_knot)
        self.load_button.clicked.connect(self.load_dialog)
        self.save_button.clicked.connect(self.save_dialog)
        self.editor_button.clicked.connect(self.open_editor)

    def _layout(self) -> None:
        actions = QHBoxLayout()
        actions.addWidget(self.new_button)
        actions.addWidget(self.random_button)
        actions.addWidget(self.load_button)
        output = QHBoxLayout()
        output.addWidget(self.save_button)
        output.addWidget(self.editor_button)
        name = QFormLayout()
        name.addRow(tr("Name"), self.name)
        controls = QFormLayout()
        controls.addRow(tr("Material"), self.material)
        controls.addRow(tr("Look"), self.look)
        controls.addRow(tr("Lights"), self.rig)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addLayout(actions)
        layout.addWidget(self.gallery)
        layout.addLayout(name)
        layout.addWidget(QLabel(tr("Components and beads (one 'component' and 'bead x y z' per line)")))
        layout.addWidget(self.body)
        layout.addWidget(self.diagnostics)
        layout.addWidget(self.preview)
        layout.addWidget(self.stats)
        layout.addLayout(controls)
        layout.addLayout(output)

    def _controls(self) -> None:
        self.material.addItems([NONE, *sorted(presets())])
        self.look.addItems([NONE, *LOOKS])
        self.rig.addItems([NONE, *rigs()])

    # -- editing -------------------------------------------------------------------------------------------
    def load_knot(self, name: str) -> None:
        """Loads a curated knot into the editor and rebuilds it."""
        knot = knots().get(name)
        if knot is None:
            return
        self.name.setText(knot.name)
        self.body.setPlainText(knot_body(knot))
        self.gallery.select(name)
        self.rebuild()

    def load_text(self, text: str) -> bool:
        """Loads the first 'knot NAME { … }' block of a script; False when there is none."""
        match = KNOT_BLOCK.search(text)
        if match is None:
            self.message.emit(tr("No knot block found in the script"))
            return False
        self.name.setText(match.group(1))
        self.body.setPlainText(match.group(2).strip("\n"))
        self.rebuild()
        return True

    def new_knot(self) -> None:
        """New: a small editable loop."""
        knot = starter_knot()
        self.name.setText(knot.name)
        self.body.setPlainText(knot_body(knot))
        self.rebuild()

    def random_knot(self) -> None:
        """Random: a curated knot, so the gallery stays the source of known knots."""
        self.load_knot(random.choice(list(knots())))

    def set_name(self, name: str) -> None:
        self._timer.stop()
        self.name.setText(name)

    def set_body(self, body: str) -> None:
        self._timer.stop()
        self.body.setPlainText(body)

    def knot(self) -> Knot | None:
        """The knot the editor currently describes (None when the block has no usable component)."""
        return parse_knot(self.name.text().strip() or "knot", self.body.toPlainText(), 0)[0]

    def diagnostics_for(self) -> tuple[Diagnostic, ...]:
        return self._diagnostics

    @Slot()
    def rebuild(self) -> None:
        """Parses the editor, builds the knot and shows it in the preview (diagnostics on failure)."""
        self._timer.stop()
        knot, diagnostics = parse_knot(self.name.text().strip() or "knot", self.body.toPlainText(), 0)
        self._diagnostics = tuple(diagnostics)
        self._show_diagnostics()
        if knot is None:
            return
        self.current = knot
        try:
            self.scene = build_scene(compile_script(self._script(knot)).program).scene
        except Exception as exc:  # a malformed extra block (material, render, rig) is still an editor error
            self.stats.setText(tr("Build failed: {error}").format(error=exc))
            return
        components = len(knot.components)
        self.stats.setText(
            tr("{components} component(s) · {rows} object(s)").format(components=components, rows=len(self.scene))
        )
        self._show_scene(self.scene)

    # -- script --------------------------------------------------------------------------------------------
    def _script(self, knot: Knot) -> str:
        preset = self.material.currentText()
        tag = MATERIAL if preset != NONE else ""
        text = knot_script(knot, tag=tag)
        if tag:
            text = put_block(text, "material", tag, material_text(Material(tag), preset))
        look = self.look.currentText()
        if look != NONE:
            text = put_block(text, "render", "", f"render {{ look {look.lower()} }}")
        rig = self.rig.currentText()
        if rig != NONE:
            low, high = knot_bounds(knot)
            text = apply_rig(text, rigs()[rig], low, high)
        return text

    def script_text(self) -> str:
        """The composed '#version 2' script for the editor's knot (raises ValueError when it has errors)."""
        knot = self.knot()
        if knot is None:
            raise ValueError(tr("Fix the knot block before saving"))
        return self._script(knot)

    def save_to(self, path: Path) -> bool:
        """Writes the composed script to ``path`` (no dialog; the Save as Script… flow's writing half)."""
        try:
            text = self.script_text()
        except ValueError as exc:
            self.message.emit(str(exc))
            return False
        path.write_text(text, encoding="utf-8")
        self.message.emit(tr("Saved {name}").format(name=path.name))
        self.saved.emit(path)
        return True

    def save_dialog(self) -> None:
        """Save as Script…: asks where, then writes the composed script and opens it."""
        start = str(Path.home() / f"{knot_name(self.name.text() or 'knot')}.es")
        name, _ = QFileDialog.getSaveFileName(self, tr("Save Knot Script"), start, tr("EisenScript (*.es)"))
        if name:
            self.save_to(Path(name))

    def open_editor(self) -> None:
        """Open in Editor: the composed script as a new unsaved tab."""
        try:
            text = self.script_text()
        except ValueError as exc:
            self.message.emit(str(exc))
            return
        self.open_editor_requested.emit(text, f"{knot_name(self.name.text() or 'knot')}.es")

    def load_dialog(self) -> None:
        """Load…: reads a script and loads its first knot block."""
        name, _ = QFileDialog.getOpenFileName(self, tr("Load a Knot Script"), "", tr("EisenScript (*.es)"))
        if name:
            self.load_text(Path(name).read_text(encoding="utf-8", errors="replace"))

    # -- preview -------------------------------------------------------------------------------------------
    def _show_scene(self, scene: SceneIR) -> None:
        if not self.preview.enabled or not self.isVisible():
            return
        bounds = preview_scene(scene)
        aspect = self.preview.width() / max(1, self.preview.height())
        camera = framed(self.preview.camera(), bounds.lo, bounds.hi, aspect)
        self.preview.set_scene(scene, camera)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        self.gallery.start()
        if self.scene is not None:
            self._show_scene(self.scene)

    def _show_diagnostics(self) -> None:
        if not self._diagnostics:
            self.diagnostics.setText("")
            self.diagnostics.setToolTip("")
            return
        lines = [f"{item.code}: {item.message}" for item in self._diagnostics]
        self.diagnostics.setText("\n".join(lines[:4]))
        self.diagnostics.setToolTip("\n".join(lines))
