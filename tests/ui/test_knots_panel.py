"""The Knots dock panel (KNOTS_TAB_PLAN Phases 3 and 4): gallery, block editor, live rebuild, knot parameters,
camera framing and the save-as-script flow.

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
from structura.core.scene.knot_library import categories, knots
from structura.core.scene.knot_smooth import smooth_beads
from structura.render.api import script_settings
from structura.render.post import look_named
from structura.ui.app_window import MainWindow
from structura.ui.panels.knot_gallery import examples

TINY = "#version 2\n\nknot tiny {\n  component closed false radius 0.05\n  bead 0 0 0\n  bead 1 0 0\n}\n\nknot[tiny]\n"


def test_the_knots_panel_is_a_side_panel_with_a_command(window: MainWindow) -> None:
    assert window.docks["Knots"].widget() is not None
    action = window.registry.action("view.panel.knots")
    assert action.isCheckable() and action.text() == "Knots"
    assert [b.defaultAction().objectName() for b in window.rail.buttons()].count("view.panel.knots") == 1


def test_the_panel_starts_with_the_first_curated_knot(window: MainWindow) -> None:
    panel = window.knots
    assert panel.gallery.names() == list(knots()) + panel.gallery.example_names()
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
    smoothed = smooth_beads(((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)), True, 0.1)
    assert int(payload[0]) == len(smoothed)
    assert beads_of(payload)[1] == pytest.approx(smoothed[1])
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


def test_the_material_preset_reaches_the_built_scene(window: MainWindow) -> None:
    """The block names the preset and leaves its fields to it, so the knot really is glass (not the default)."""
    panel = window.knots
    panel.load_knot("trefoil")
    panel.material.setCurrentText("glass")
    assert panel.scene is not None and panel.scene.declarations is not None
    material = panel.scene.declarations.materials["knot_material"]
    assert material.transmission == pytest.approx(1.0)
    assert material.roughness == pytest.approx(0.0)
    assert material.ior == pytest.approx(1.5)
    assert tuple(material.base) == pytest.approx((1.0, 1.0, 1.0))


def test_the_look_reaches_the_built_post(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.look.setCurrentText("Neon")
    assert panel.scene is not None
    assert script_settings(panel.scene).post == look_named("Neon")


def test_the_light_rig_reaches_the_built_scene(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.rig.setCurrentText("Studio softbox")
    assert panel.scene is not None and panel.scene.declarations is not None
    assert [light.name for light in panel.scene.declarations.lights] == ["rig_key", "rig_fill", "rig_rim"]
    assert panel.scene.declarations.environment


def test_the_panel_preview_path_traces_the_script(window: MainWindow) -> None:
    """The live preview must use the script's integrator, lights, material and look, not the neutral quick preview."""
    panel = window.knots
    panel.load_knot("trefoil")
    panel.look.setCurrentText("Neon")
    preview = panel.preview
    assert preview.rendered
    preview.scene = panel.scene
    settings = preview._settings(fast=False)
    assert settings.integrator == "path"
    assert settings.samples == preview.idle_samples
    assert settings.post == look_named("Neon")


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


def test_the_gallery_lists_every_category(window: MainWindow) -> None:
    gallery = window.knots.gallery
    labels = [gallery.category.itemText(i) for i in range(gallery.category.count())]
    assert labels == ["All", *categories(), "Examples"]


def test_the_gallery_includes_the_bundled_examples(window: MainWindow) -> None:
    """Phase 4: the gallery is populated from the curated library *and* the example scripts."""
    gallery = window.knots.gallery
    assert [example.name for example in examples()] == ["Eight Nineteen", "Golden Loop", "Linked Rings"]
    assert gallery.example_names() == [example.name for example in examples()]
    for example in examples():
        scene = build_scene(compile_script(example.text).program).scene
        assert [K(k) for k in scene.kind] == [K.KNOT] * len(example.knot.components)


def test_the_examples_category_filters_and_loads_an_example(window: MainWindow) -> None:
    panel = window.knots
    gallery = panel.gallery
    gallery.category.setCurrentText("Examples")
    assert gallery.visible_names() == gallery.example_names()
    gallery.list.itemDoubleClicked.emit(gallery.items["Linked Rings"])
    assert panel.current is not None and panel.current.name == "hopf"
    assert panel.loaded() == "Linked Rings"
    assert "component" in panel.body.toPlainText()


def test_the_category_filter_narrows_the_gallery(window: MainWindow) -> None:
    gallery = window.knots.gallery
    gallery.category.setCurrentText("Torus")
    assert gallery.visible_names()
    assert all(knots()[name].category == "Torus" for name in gallery.visible_names())
    gallery.category.setCurrentText("Links")
    assert gallery.visible_names() == ["hopf"]
    gallery.category.setCurrentText("All")
    assert set(gallery.visible_names()) == set(knots()) | set(gallery.example_names())


def test_search_ranks_the_matches(window: MainWindow) -> None:
    gallery = window.knots.gallery
    gallery.search.setText("9")
    visible = gallery.visible_names()
    assert visible and visible[0] == "9_1"  # a name that starts with the query outranks later hits
    assert all("9" in name for name in visible)
    gallery.search.setText("zzz")
    assert gallery.visible_names() == []


def test_scale_and_turn_are_written_as_knot_parameters(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.scale.setValue(2.0)
    panel.turn.setValue(90.0)
    text = panel.script_text()
    assert '#param knot_scale float = 2.0 range 0.25..4.0 "Knot scale"' in text
    assert '#param knot_turn float = 90.0 range 0.0..360.0 "Turn"' in text
    assert "{ s (knot_scale) ry (knot_turn) } knot[trefoil]" in text
    scene = build_scene(compile_script(text).program).scene
    assert np.linalg.norm(scene.xform[0][:3, 0]) == pytest.approx(2.0)  # the scale parameter reached the knot
    assert abs(scene.xform[0][0, 0]) < 1e-5  # and the 90° turn did too


def test_the_radius_control_rewrites_every_component(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("hopf")
    panel.radius.setValue(0.075)
    knot = panel.knot()
    assert knot is not None and len(knot.components) == 2
    assert all(component.radius == pytest.approx(0.075) for component in knot.components)
    assert panel.current is not None
    assert all(component.radius == pytest.approx(0.075) for component in panel.current.components)


def test_the_saved_script_has_a_framed_camera(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.frame()
    assert panel.camera is not None
    text = panel.script_text()
    assert "camera {" in text and "position" in text and "target" in text
    scene = build_scene(compile_script(text).program).scene
    assert scene.declarations is not None and scene.declarations.camera
    assert panel.camera.distance > 0.0 and np.all(np.isfinite(panel.camera.eye))


def test_load_text_restores_the_knot_parameters(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    panel.scale.setValue(1.5)
    panel.turn.setValue(45.0)
    assert panel.load_text(panel.script_text())
    assert panel.scale.value() == pytest.approx(1.5)
    assert panel.turn.value() == pytest.approx(45.0)


def test_random_does_not_pick_the_loaded_entry_again(window: MainWindow) -> None:
    panel = window.knots
    panel.load_knot("trefoil")
    previous = panel.loaded()
    for _ in range(10):
        panel.random_knot()
        assert panel.loaded() is not None and panel.loaded() != previous
        previous = panel.loaded()
