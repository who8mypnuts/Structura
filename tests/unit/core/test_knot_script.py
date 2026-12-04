"""Knot as EisenScript text (KNOTS_TAB_PLAN Phase 2): the 'knot NAME { … }' block, 'knot[NAME]', the payload the
builder stores, the diagnostics and the emitter that saves a knot as a structure."""

from __future__ import annotations

import numpy as np
import pytest

from structura.core.build.api import build_scene
from structura.core.errors import BuildError
from structura.core.geometry.tessellate import TessOptions, tessellate
from structura.core.lang.analysis import analyze
from structura.core.lang.api import compile_script
from structura.core.lang.assist import complete
from structura.core.lang.estimate import Estimator
from structura.core.lang.legacy.parser import parse_legacy
from structura.core.lang.legacy.preprocessor import LegacyPreprocessor
from structura.core.lang.to_legacy import legacy_copy
from structura.core.lang.v2.front import front
from structura.core.scene.ir import PrimitiveKind as K
from structura.core.scene.ir import SceneIR
from structura.core.scene.knot import beads_of, closed_of, radius_of
from structura.core.scene.knot_library import knots
from structura.core.scene.knot_script import knot_block, knot_name, knot_param, knot_script
from structura.core.scene.knot_smooth import smooth_beads
from structura.preview.instances import preview_scene

TREFOIL = """#version 2

knot trefoil {
  component closed true radius 0.06
  bead 0.53 0 0
  bead 0.5 0.1 0.02
  bead 0.4 0.2 0.03
}

{ s 3 } knot[trefoil]
"""

SMOOTHABLE = """#version 2

knot loop {
  component closed true radius 0.02
  bead 0 0 0
  bead 1 0 0
  bead 1 1 0
  bead 0 1 0
}

knot[loop]
"""


def _build(text: str) -> SceneIR:
    return build_scene(compile_script(text).program).scene


def _assert_beads(row: np.ndarray, beads: tuple[tuple[float, float, float], ...]) -> None:
    """Asserts that a payload row holds ``beads`` (float32 rounds the last digits)."""
    got = beads_of(row)
    assert len(got) == len(beads)
    assert all(actual == pytest.approx(expected) for actual, expected in zip(got, beads, strict=True))


def test_a_knot_block_builds_a_knot_scene() -> None:
    scene = _build(TREFOIL)
    assert [K(k) for k in scene.kind] == [K.KNOT]
    payload = scene.aux_k[0]
    authored = ((0.53, 0.0, 0.0), (0.5, 0.1, 0.02), (0.4, 0.2, 0.03))
    assert int(payload[0]) == len(smooth_beads(authored, True, 0.06))
    _assert_beads(payload, smooth_beads(authored, True, 0.06))
    assert closed_of(payload) and radius_of(payload) == pytest.approx(0.06)
    assert np.allclose(scene.xform[0][:, 0], [3.0, 0.0, 0.0])  # '{ s 3 }' reaches the knot like any primitive


def test_a_knot_block_builds_a_smoothed_payload_but_keeps_the_authored_block() -> None:
    scene = _build(SMOOTHABLE)
    payload = scene.aux_k[0]
    authored = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0))
    smoothed = smooth_beads(authored, True, 0.02)
    assert len(smoothed) == 16  # two Chaikin passes
    assert int(payload[0]) == len(smoothed)
    _assert_beads(payload, smoothed)
    assert beads_of(payload)[0] != pytest.approx(authored[0])  # the payload is the rendered representation
    assert SMOOTHABLE.count("  bead ") == len(authored)  # the block text still holds the authored beads


def test_a_link_builds_one_row_per_component() -> None:
    text = (
        "#version 2\n"
        "knot link {\n"
        "  component radius 0.04\n"
        "  bead 0 0 0\n  bead 0.3 0 0\n"
        "  component closed false radius 0.03\n"
        "  bead 0.1 0.1 0.1\n  bead 0.4 0.4 0.4\n"
        "}\n"
        "knot[link]\n"
    )
    scene = _build(text)
    assert [K(k) for k in scene.kind] == [K.KNOT, K.KNOT] and scene.aux.tolist() == [0, 1]
    assert scene.aux_k.shape[0] == 2
    first, second = scene.aux_k
    assert (int(first[0]), closed_of(first)) == (2, True) and radius_of(first) == pytest.approx(0.04)
    assert (int(second[0]), closed_of(second)) == (2, False) and radius_of(second) == pytest.approx(0.03)


def test_a_script_knot_tessellates_and_previews() -> None:
    scene = _build(TREFOIL)
    mesh = tessellate(scene, TessOptions(lod="ultra"))
    assert mesh.triangles > 100 and np.allclose(np.linalg.norm(mesh.normals, axis=1), 1.0, atol=1e-4)
    assert len(preview_scene(scene).triangles) > 100
    edges = np.sort(np.concatenate([mesh.indices[:, [0, 1]], mesh.indices[:, [1, 2]], mesh.indices[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    assert (counts != 2).sum() == 0  # one watertight tube, not separate per-span cylinders


@pytest.mark.parametrize("name", sorted(knots()))
def test_the_emitter_round_trips_every_curated_knot(name: str) -> None:
    knot = knots()[name]
    scene = _build(knot_script(knot))
    assert len(scene) == len(knot.components)
    for i, (row, component) in enumerate(zip(scene.aux_k, knot.components, strict=True)):
        _assert_beads(row, smooth_beads(component.beads, component.closed, component.radius))
        assert closed_of(row) is component.closed
        assert radius_of(row) == pytest.approx(component.radius)
        assert float(row[3 * int(row[0]) + 2]) == pytest.approx(component.radius)
        assert np.allclose(scene.rgba[i], component.rgba, atol=1.0 / 255.0)  # 8-bit hex rounds


def test_a_component_can_have_its_own_colour() -> None:
    text = (
        "#version 2\n"
        "knot link {\n"
        "  component color #ff0000\n"
        "  bead 0 0 0\n  bead 0.3 0 0\n"
        "  component color #0000ff alpha 0.25\n"
        "  bead 0.1 0.1 0.1\n  bead 0.4 0.4 0.4\n"
        "}\n"
        "knot[link]\n"
    )
    scene = _build(text)
    assert np.allclose(scene.rgba[0], [1.0, 0.0, 0.0, 1.0])
    assert np.allclose(scene.rgba[1], [0.0, 0.0, 1.0, 0.25])


def test_a_component_without_a_colour_takes_the_states() -> None:
    text = (
        "#version 2\n"
        "knot link {\n"
        "  component color #ff0000\n"
        "  bead 0 0 0\n  bead 0.3 0 0\n"
        "  component\n"
        "  bead 0.1 0.1 0.1\n  bead 0.4 0.4 0.4\n"
        "}\n"
        "{ color #00ff00 } knot[link]\n"
    )
    scene = _build(text)
    assert np.allclose(scene.rgba[0], [1.0, 0.0, 0.0, 1.0])
    assert np.allclose(scene.rgba[1], [0.0, 1.0, 0.0, 1.0])  # '{ color … }' still reaches the plain component


def test_a_saved_knot_is_an_ordinary_structure() -> None:
    script = knot_script(knots()["trefoil"], tag="gold")
    assert script.startswith("#version 2\n") and "knot[trefoil]::gold" in script
    assert analyze(script).ok  # no diagnostics: it compiles, lints and estimates like any script
    assert [K(k) for k in _build(script).kind] == [K.KNOT]
    assert _build(script).tags[_build(script).tag[0]] == "gold"


def test_knot_parameters_and_transform_reach_the_call() -> None:
    """Phase 4: a '#param' slider scales the knot through the call's transformation."""
    text = knot_script(
        knots()["trefoil"],
        params=(knot_param("knot_scale", 2.0, 0.25, 4.0, "Knot scale"),),
        transform="{ s (knot_scale) }",
    )
    assert '#param knot_scale float = 2.0 range 0.25..4.0 "Knot scale"' in text
    assert "{ s (knot_scale) } knot[trefoil]" in text
    scene = _build(text)
    assert np.linalg.norm(scene.xform[0][:3, 0]) == pytest.approx(2.0)


def test_the_emitter_writes_the_colour_and_a_script_safe_name() -> None:
    script = knot_script(knots()["trefoil"])
    assert "color #d94033" in knot_block(knots()["trefoil"]) and "knot trefoil {" in script
    assert "\nknot[trefoil]\n" in script and "{ color" not in script  # the colour lives on the component line
    assert knot_name("3_1") == "k3_1" and knot_name("Borromean rings") == "Borromean_rings"
    assert knot_block(knots()["trefoil"]).count("\n  bead ") == 64


def test_knot_block_diagnostics() -> None:
    text = "#version 2\nknot k {\n  clossed true\n  bead 0 0\n  bead 0 0 0 0\n  radius wide\n  bead 1 0 0\n}\nknot[k]\n"
    codes = [(d.code, d.message) for d in analyze(text).diagnostics]
    assert [code for code, _ in codes] == ["W115", "E017", "E017", "E017"]
    assert "clossed" in codes[0][1] and "radius" in codes[3][1]
    assert [K(k) for k in _build(text).kind] == [K.KNOT]  # the good beads still build


def test_knot_colour_diagnostics() -> None:
    text = (
        "#version 2\n"
        "knot k {\n"
        "  component color not-a-colour\n"
        "  bead 0 0 0\n"
        "  component alpha 0.5\n"  # alpha without a colour
        "  bead 1 0 0\n"
        "  component color #ffffff alpha 2\n"  # clamped
        "  bead 2 0 0\n"
        "}\n"
        "knot[k]\n"
    )
    codes = [(d.code, d.message) for d in analyze(text).diagnostics]
    assert [code for code, _ in codes] == ["E017", "W117", "E017"]
    assert "color" in codes[0][1] and "clamped" in codes[1][1] and "color too" in codes[2][1]
    scene = _build(text)
    assert np.allclose(scene.rgba[2], [1.0, 1.0, 1.0, 1.0])  # 2 is clamped to 1


def test_a_component_without_beads_is_reported_and_dropped() -> None:
    text = "#version 2\nknot k {\n  component\n  component\n  bead 0 0 0\n  bead 1 0 0\n}\nknot[k]\n"
    assert [d.code for d in analyze(text).diagnostics] == ["E017"]
    assert len(_build(text)) == 1


def test_a_knot_block_needs_a_name() -> None:
    text = "#version 2\nknot {\n  bead 0 0 0\n  bead 1 0 0\n}\nbox\n"
    (problem,) = analyze(text).diagnostics
    assert problem.code == "E017" and "expected a name" in problem.message


def test_a_knot_block_no_call_draws_is_a_warning() -> None:
    text = "#version 2\nknot k {\n  bead 0 0 0\n  bead 1 0 0\n}\nbox\n"
    (problem,) = analyze(text).diagnostics
    assert problem.code == "W118" and "knot 'k'" in problem.message and "knot[k]" in problem.message


def test_a_knot_call_must_name_a_block() -> None:
    with pytest.raises(BuildError) as error:
        compile_script("#version 2\nknot[nothing]\n")
    assert "no 'knot nothing {" in error.value.message
    for call, message in (
        ("knot", "needs an argument"),
        ("knot[]", "must be the name"),
        ("knot[a b]", "must be the name"),
    ):
        with pytest.raises(BuildError) as error:
            compile_script(f"#version 2\n{call}\n")
        assert message in error.value.message and error.value.code == "E014"


def test_a_knot_call_without_its_block_is_a_positioned_diagnostic() -> None:
    (problem,) = analyze("#version 2\nbox\nknot[nothing]\n").diagnostics
    assert problem.code == "E003" and problem.span is not None and problem.span.start == 15


def test_knots_need_version_2() -> None:
    (problem,) = analyze("knot[trefoil]\n").diagnostics
    assert problem.code == "E018" and "#version 2" in problem.message


def test_completion_offers_the_knot_block_and_its_keys() -> None:
    statements = [i.label for i in complete("#version 2\nbox\n", 16).items]
    assert "knot" in statements
    text = "#version 2\nknot k {\n  ra"
    assert [i.label for i in complete(text, len(text)).items] == ["radius"]
    for partial, expected in (("co", ["component", "color"]), ("al", ["alpha"])):
        text = f"#version 2\nknot k {{\n  {partial}"
        assert [i.label for i in complete(text, len(text)).items] == expected


def test_the_estimator_counts_a_knot_call() -> None:
    fr = front(TREFOIL)
    program = parse_legacy(LegacyPreprocessor(fr.v2).process(fr.text, 0).text, fr.v2)
    estimate = Estimator(program)
    assert estimate.call(program.top[0]) == (1.0, False)


def test_legacy_copy_drops_knots() -> None:
    copy = legacy_copy(TREFOIL)
    assert "knot" not in copy.text and "bead" not in copy.text
    assert any("knot" in note and "blocks were dropped" in note for note in copy.notes)
    assert any("v2 primitives" in note for note in copy.notes)
