"""The Knots dock panel (KNOTS_TAB_PLAN Phase 3): gallery, block editor, live rebuild and the save-as-script flow.

The window fixture sets STRUCTURA_PREVIEW=off and STRUCTURA_THUMBNAILS=off, so these tests assert the built
scene and the emitted text, not pixels.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from structura.core.build.api import build_scene
from structura.core.lang.api import compile_script
from structura.core.scene.ir import PrimitiveKind as K
from structura.core.scene.knot import beads_of, radius_of
from structura.core.scene.knot_library import knots
from structura.ui.app_window import MainWindow

TINY = "#version 2\n\nknot tiny {\n  component closed false radius 0.05\n  bead 0 0 0\n  bead 1 0 0\n}\n\nknot[tiny]\n"


def test_the_knots_panel_is_a_side_panel_with_a_command(window: MainWindow) -> None:
    assert window.docks["Knots"].widget() is not None
    action = window.registry.action("view.panel.knots")
    assert action.isCheckable() and action.text() == "Knots"
    assert [b.defaultAction().objectName() for b in window.rail.buttons()].count("view.panel.knots") == 1


def test_the_panel_starts_with_the_first_curated_knot(window: MainWindow) -> None:
    panel = window.knots
    assert panel.gallery.names() == list(knots())
    assert panel.current is not None and panel.current.name == "new_knot"
    assert panel.scene is not None and len(panel.scene) == 1
    assert not panel.diagnostics_for()
    assert not panel.preview.enabled  # STRUCTURA_PREVIEW=off in tests


def test_gallery_filters_and_double_click_loads_a_knot(window: MainWindow) -> None:
    gallery = window.knots.gallery
    gallery.search.setText("tre")
    assert gallery.visible_names() == ["trefoil"]
    gallery.search.setText("")
    gallery.list.itemDoubleClicked.emit(gallery.items["unknot"])
    assert window.knots.current is not None and window.knots.current.name == "unknot"
    assert "bead" in window.knots.body.toPlainText()


def test_editing_the_block_rebuilds_the_scene(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.set_body("component closed true radius 0.1\nbead 0 0 0\nbead 1 0 0\nbead 1 1 0")
    panel.rebuild()
    assert panel.scene is not None and [K(k) for k in panel.scene.kind] == [K.KNOT]
    payload = panel.scene.aux_k[0]
    assert int(payload[0]) == 3
    assert beads_of(payload)[1] == pytest.approx((1.0, 0.0, 0.0))
    assert radius_of(payload) == pytest.approx(0.1)
    assert not panel.diagnostics_for()


def test_a_component_colour_reaches_the_scene(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.rebuild()
    assert panel.scene is not None
    assert np.allclose(panel.scene.rgba[0], (0.85, 0.25, 0.2, 1.0), atol=0.01)  # the emitter writes 8-bit hex


def test_a_malformed_block_reports_diagnostics_and_keeps_the_last_scene(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("unknot")
    before = panel.scene
    panel.set_body("component radius -1\nbead nope")
    panel.rebuild()
    assert "E017" in [item.code for item in panel.diagnostics_for()]
    assert "E017" in panel.diagnostics.text()
    assert panel.scene is before


def test_material_look_and_light_rig_reach_the_saved_script(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.material.setCurrentText("gold")
    panel.look.setCurrentText("Neon")
    panel.rig.setCurrentText("Studio softbox")
    text = panel.script_text()
    assert "material knot_material {" in text and "preset gold" in text
    assert "render { look neon }" in text
    assert "light rig_key {" in text
    assert "knot[trefoil]::knot_material" in text
    scene = build_scene(compile_script(text).program).scene
    assert [K(k) for k in scene.kind] == [K.KNOT]
    assert "knot_material" in scene.tags


def test_save_to_writes_a_script_that_builds_and_opens(window: MainWindow, tmp_path: Path) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    path = tmp_path / "trefoil.es"
    assert panel.save_to(path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#version 2") and "knot trefoil {" in text
    scene = build_scene(compile_script(text).program).scene
    assert [K(k) for k in scene.kind] == [K.KNOT]
    assert any(tab.path is not None and tab.path.resolve() == path.resolve() for tab in window.tabs.tabs())


def test_open_in_editor_opens_the_composed_script_as_an_unsaved_tab(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("unknot")
    before = window.tabs.count()
    panel.open_editor()
    assert window.tabs.count() == before + 1
    tab = window.tabs.current()
    assert tab is not None and tab.path is None
    assert "knot unknot {" in tab.text()
    assert tab.suggested_name == "unknot.es"


def test_new_random_and_load_text(window: MainWindow) -> None:
    panel = window.knots
    panel.new_knot()
    assert panel.current is not None and panel.current.name == "new_knot"
    assert panel.scene is not None and len(panel.scene) == 1
    panel.random_knot()
    assert panel.current is not None and panel.current.name in knots()
    assert panel.load_text(TINY)
    knot = panel.knot()
    assert knot is not None and knot.name == "tiny" and len(knot.components[0].beads) == 2
    assert not panel.load_text("box")
