"""Knots dock panel (KNOTS_TAB_PLAN Phases 3 and 4): gallery, block editor, live preview, parameters and the
save-as-script flow.

The panel is the single knot surface: pick a curated knot (or a knot block from a script), edit its components
and beads as text, see the built knot in a small compute viewport, and write it out as an ordinary
'#version 2' EisenScript tab or file. Materials, looks and lighting rigs are the existing v2 blocks, so the
saved structure renders and exports like any other script (``core.scene.knot_script`` is the emitter). Phase 4
adds the categorised catalogue, ranked search, knot-specific '#param' scale/turn sliders and a framed camera.

The preview is a second ``ComputeViewport`` with its own render document, so it never replaces the main
viewport's image. It path traces the composed script, so the chosen material, look and light rig are what the
user sees. With STRUCTURA_PREVIEW=off (tests, headless use) the scene is still built and exposed for
assertions; only the render request is skipped.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import QTimer, Signal, Slot
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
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
from ...core.scene.camera import Camera, standard_view
from ...core.scene.camera_script import camera_text
from ...core.scene.ir import SceneIR
from ...core.scene.knot import Knot, KnotComponent
from ...core.scene.knot_library import knots
from ...core.scene.knot_script import knot_block, knot_name, knot_param, knot_script
from ...core.scene.light_rigs import apply_rig, rigs
from ...core.scene.material import presets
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
PREVIEW_SAMPLES = 32  # path-traced preview: materials, lights and looks need the real integrator
MATERIAL = "knot_material"
SCALE_PARAM = "knot_scale"
TURN_PARAM = "knot_turn"
KNOT_BLOCK = re.compile(r"(?ms)^[ \t]*knot[ \t]+([A-Za-z_]\w*)[ \t]*\{(.*?)^[ \t]*\}")
PARAM = re.compile(r"(?m)^[ \t]*#param[ \t]+([A-Za-z_]\w*)[ \t]+float[ \t]*=[ \t]*([-\d.]+)")
RADIUS = re.compile(r"(?m)(\bradius[ \t]+)[-\d.]+")


def param_value(text: str, name: str, default: float) -> float:
    """A numeric '#param' default from a script (``default`` when it is not declared)."""
    return next((float(m.group(2)) for m in PARAM.finditer(text) if m.group(1) == name), default)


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
        self.camera: Camera | None = None
        self._example: str | None = None  # the loaded bundled example's display name
        self._diagnostics: tuple[Diagnostic, ...] = ()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self.rebuild)
        self._widgets(renders, runner)
        self._buttons()
        self._layout()
        self._controls()
        self.gallery.chosen.connect(self.load_knot)
        self.gallery.example_chosen.connect(self.load_example)
        self.name.textChanged.connect(self._timer.start)
        self.body.textChanged.connect(self._timer.start)
        self.material.currentTextChanged.connect(self.rebuild)
        self.look.currentTextChanged.connect(self.rebuild)
        self.rig.currentTextChanged.connect(self.rebuild)
        self.scale.valueChanged.connect(self._timer.start)
        self.turn.valueChanged.connect(self._timer.start)
        self.radius.valueChanged.connect(self._set_radius_in_block)
        self.new_knot()

    # -- construction --------------------------------------------------------------------------------------
    def _widgets(self, renders: RenderService, runner: JobRunner) -> None:
        """Creates the gallery, editor, preview and control widgets."""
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
        self.scale = QDoubleSpinBox()
        self.scale.setAccessibleName(tr("Knot scale"))
        self.turn = QDoubleSpinBox()
        self.turn.setAccessibleName(tr("Turn"))
        self.radius = QDoubleSpinBox()
        self.radius.setAccessibleName(tr("Tube radius"))
        self.preview = ComputeViewport(renders, self, doc=KNOT_DOC)
        self.preview.enabled = preferred_backend() != "off"
        self.preview.rendered = True  # the script's material, light rig and look, not the neutral quick preview
        self.preview.idle_samples = PREVIEW_SAMPLES
        self.preview.setFixedHeight(PREVIEW_HEIGHT)
        self.preview.setAccessibleName(tr("Knot preview"))

    def _buttons(self) -> None:
        self.new_button = QPushButton(tr("New"))
        self.random_button = QPushButton(tr("Random"))
        self.load_button = QPushButton(tr("Load…"))
        self.save_button = QPushButton(tr("Save as Script…"))
        self.editor_button = QPushButton(tr("Open in Editor"))
        self.frame_button = QPushButton(tr("Frame"))
        self.new_button.clicked.connect(self.new_knot)
        self.random_button.clicked.connect(self.random_knot)
        self.load_button.clicked.connect(self.load_dialog)
        self.save_button.clicked.connect(self.save_dialog)
        self.editor_button.clicked.connect(self.open_editor)
        self.frame_button.clicked.connect(self.frame)

    def _layout(self) -> None:
        actions = QHBoxLayout()
        actions.addWidget(self.new_button)
        actions.addWidget(self.random_button)
        actions.addWidget(self.load_button)
        output = QHBoxLayout()
        output.addWidget(self.save_button)
        output.addWidget(self.editor_button)
        output.addWidget(self.frame_button)
        name = QFormLayout()
        name.addRow(tr("Name"), self.name)
        controls = QFormLayout()
        controls.addRow(tr("Scale"), self.scale)
        controls.addRow(tr("Turn"), self.turn)
        controls.addRow(tr("Radius"), self.radius)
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
        self.scale.setRange(0.25, 4.0)
        self.scale.setSingleStep(0.05)
        self.scale.setDecimals(2)
        self.turn.setRange(0.0, 360.0)
        self.turn.setSingleStep(5.0)
        self.turn.setDecimals(0)
        self.radius.setRange(0.005, 0.2)
        self.radius.setSingleStep(0.005)
        self.radius.setDecimals(3)
        self._set_params(1.0, 0.0)

    def _set_params(self, scale: float, turn: float) -> None:
        """Sets the knot's '#param' defaults without starting a rebuild (the caller rebuilds)."""
        for spin, value in ((self.scale, scale), (self.turn, turn)):
            blocked = spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(blocked)

    def _set_radius(self, radius: float) -> None:
        """Sets the tube-radius control without rewriting the block (the block is already the source)."""
        blocked = self.radius.blockSignals(True)
        self.radius.setValue(radius)
        self.radius.blockSignals(blocked)

    def _set_radius_in_block(self) -> None:
        """Radius: rewrites every component's 'radius' line, then rebuilds the knot."""
        value = f"{self.radius.value():.3f}"
        text = RADIUS.sub(lambda match: f"{match.group(1)}{value}", self.body.toPlainText())
        if text != self.body.toPlainText():
            self.body.setPlainText(text)  # starts the debounce timer
        self.rebuild()

    # -- editing -------------------------------------------------------------------------------------------
    def load_knot(self, name: str) -> None:
        """Loads a curated knot into the editor and rebuilds it."""
        knot = knots().get(name)
        if knot is None:
            return
        self._example = None
        self.name.setText(knot.name)
        self.body.setPlainText(knot_body(knot))
        self.gallery.select(name)
        self._set_params(1.0, 0.0)
        self._set_radius(max(component.radius for component in knot.components))
        self.rebuild()

    def load_example(self, name: str) -> None:
        """Loads the first knot block of a bundled example script (the gallery's Examples group)."""
        text = self.gallery.example_script(name)
        if text is not None and self.load_text(text):
            self._example = name
            self.gallery.select(name)

    def load_text(self, text: str) -> bool:
        """Loads the first 'knot NAME { … }' block of a script; False when there is none."""
        match = KNOT_BLOCK.search(text)
        if match is None:
            self.message.emit(tr("No knot block found in the script"))
            return False
        self._example = None
        self.name.setText(match.group(1))
        self.body.setPlainText(match.group(2).strip("\n"))
        self._set_params(param_value(text, SCALE_PARAM, 1.0), param_value(text, TURN_PARAM, 0.0))
        knot = self.knot()
        if knot is not None:
            self._set_radius(max(component.radius for component in knot.components))
        self.rebuild()
        return True

    def new_knot(self) -> None:
        """New: a small editable loop."""
        self._example = None
        knot = starter_knot()
        self.name.setText(knot.name)
        self.body.setPlainText(knot_body(knot))
        self._set_params(1.0, 0.0)
        self._set_radius(max(component.radius for component in knot.components))
        self.rebuild()

    def loaded(self) -> str | None:
        """The loaded gallery entry's key: an example's display name or a curated knot's name."""
        return self._example or (self.current.name if self.current is not None else None)

    def random_knot(self) -> None:
        """Random: a curated knot or bundled example other than the one already loaded."""
        loaded = self.loaded()
        choices = [("knot", name) for name in knots() if name != loaded]
        choices += [("example", name) for name in self.gallery.example_names() if name != loaded]
        kind, name = random.choice(choices)
        if kind == "knot":
            self.load_knot(name)
        else:
            self.load_example(name)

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
        self._set_radius(max(component.radius for component in knot.components))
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
        params = (
            knot_param(SCALE_PARAM, self.scale.value(), 0.25, 4.0, tr("Knot scale")),
            knot_param(TURN_PARAM, self.turn.value(), 0.0, 360.0, tr("Turn")),
        )
        transform = f"{{ s ({SCALE_PARAM}) ry ({TURN_PARAM}) }}"
        text = knot_script(knot, tag=tag, params=params, transform=transform)
        if tag:
            # The block starts from the preset; writing the default material would override the preset's fields.
            material = replace(presets()[preset], name=tag)
            text = put_block(text, "material", tag, material_text(material, preset))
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
        text = self._script(knot)
        camera = self.camera or self._frame_camera(knot)
        return put_block(text, "camera", "", camera_text(camera, v2=True))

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
    def _frame_camera(self, knot: Knot) -> Camera:
        """A three-quarter camera that frames the knot (also written into the saved script)."""
        low, high = knot_bounds(knot)
        aspect = self.preview.width() / max(1, self.preview.height())
        return standard_view("iso", np.asarray(low), np.asarray(high), aspect)

    def _show_scene(self, scene: SceneIR) -> None:
        """Frames the built scene (also when the preview is off, so the saved camera is ready)."""
        bounds = preview_scene(scene)
        aspect = self.preview.width() / max(1, self.preview.height())
        self.camera = standard_view("iso", bounds.lo, bounds.hi, aspect)
        if self.preview.enabled and self.isVisible():
            self.preview.set_scene(scene, self.camera)

    def frame(self) -> None:
        """Frame: re-centre and fit the knot in the preview (and in the saved script's camera)."""
        if self.scene is not None:
            self._show_scene(self.scene)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.scene is not None:
            self._show_scene(self.scene)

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
