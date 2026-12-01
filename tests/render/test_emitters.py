"""Emissive geometry as lights (docs/10 §4): next-event estimation + MIS is unbiased (matches the analytic
irradiance) and does not count emission twice."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from structura.compute.cpu import CpuBackend
from structura.core.build.api import build_scene
from structura.core.lang.api import compile_script
from structura.core.scene.ir import KNOT_AUX_STRIDE, PrimitiveKind, SceneIR
from structura.core.scene.material import Material
from structura.render.api import prepare, render, script_settings
from structura.render.config import scene_frame
from structura.render.emitters import NO_EMITTER
from structura.render.kernels.layout import E_AREA, E_GEO, E_KIND

WHITE_DIFFUSE = Material(base=(1.0, 1.0, 1.0), roughness=1.0, specular=0.0)
HEADER = "#version 2\nenvironment { type color color #000000 }\nmaterial lamp { emission #ffffff 4 }\n"
FLOOR = "{ s 20 0.1 20 } box\n"  # top face at y = 0.55 ('s' scales about the unit-cube centre)


def _centre(script: str, samples: int = 128) -> float:
    scene = build_scene(compile_script(HEADER + script + FLOOR).program).scene
    settings = replace(script_settings(scene), width=24, height=24, samples=samples, samples_per_pass=samples,
                       integrator="path", max_bounces=4, sun_irradiance=(0.0, 0.0, 0.0), clamp=1e6)  # fmt: skip
    image = render(prepare(scene, declared={"": WHITE_DIFFUSE}), settings, CpuBackend()).image
    return float(image[10:14, 10:14].mean())


def test_an_emissive_sphere_lights_the_floor_as_predicted() -> None:
    camera = "camera { position [3.5 4 3.5] target [0.5 0.55 0.5] fov 12 }\n"
    value = _centre(camera + "{ y 3 } sphere::lamp\n")  # centre (0.5, 3.5, 0.5), radius 0.5
    r, h = 0.5, 3.5 - 0.55
    assert value == pytest.approx(4.0 * (r / h) ** 2, rel=0.06)


def test_an_emissive_box_lights_the_floor_as_predicted() -> None:
    camera = "camera { position [3.5 4 3.5] target [0.5 0.55 0.5] fov 12 }\n"
    value = _centre(camera + "{ y 2.5 x 0 s 1 0.02 1 } box::lamp\n")  # a thin 1×1 slab, bottom at y ≈ 2.99
    h, half = 2.99 - 0.55, 0.5
    # Radiance of a white diffuse point under the centre of a Lambertian square (side 2a, height h, radiance L):
    # L · F with the point-to-square form factor F = (4/π) · a/√(a²+h²) · atan(a/√(a²+h²)).
    k = half / np.hypot(half, h)
    assert value == pytest.approx(4.0 * (4 / np.pi) * k * np.arctan(k), rel=0.08)


def test_emitters_are_packed_by_power() -> None:
    script = HEADER + "{ y 3 } sphere::lamp\n{ x 3 s 2 } sphere::lamp\n" + FLOOR
    prepared = prepare(build_scene(compile_script(script).program).scene, declared={"": WHITE_DIFFUSE})
    emitters = prepared.emitters
    assert len(emitters) == 2 and emitters.emit_cdf[-1] == pytest.approx(1.0)
    small, large = sorted(emitters.emit_f[:, 6])
    assert large == pytest.approx(4 * small, rel=1e-4)  # power ∝ area: the radius-1 sphere has 4× the area
    assert (emitters.prim_emit != NO_EMITTER).sum() == 2


def test_triangles_emit_too() -> None:
    glow = Material(base=(1.0, 1.0, 1.0), emission=(1.0, 0.9, 0.8), emission_strength=3.0)
    scene = build_scene(compile_script("triangle[0,0,0;1,0,0;0,1,0]\n{ y -1 s 4 0.1 4 } box\n").program).scene
    prepared = prepare(scene, declared={"": glow})
    kinds = sorted(prepared.emitters.emit_f[:, 0].tolist())
    assert kinds == [1.0, 2.0]  # the box and the triangle
    settings = replace(script_settings(scene), width=16, height=12, samples=4, samples_per_pass=4, frame=True)
    assert np.isfinite(render(prepared, settings, CpuBackend()).image).all()


KNOT_BEADS, KNOT_RADIUS = 16, 0.1
GLOW = Material(base=(1.0, 1.0, 1.0), emission=(1.0, 1.0, 1.0), emission_strength=20.0)
DARK = Material(base=(1.0, 1.0, 1.0), emission=(1.0, 1.0, 1.0), emission_strength=0.0)
KNOT_DECLARED = {"glow": GLOW, "floor": WHITE_DIFFUSE}


def _ring(beads: int = KNOT_BEADS) -> list[tuple[float, float, float]]:
    """A closed bead ring in the knot's own unit-cube frame (the tube's radius is KNOT_RADIUS)."""
    return [
        (0.5 + 0.25 * np.cos(2 * np.pi * i / beads), 0.5 + 0.25 * np.sin(2 * np.pi * i / beads), 0.5)
        for i in range(beads)
    ]


def _knot_above_floor() -> SceneIR:
    """One knot (a bead ring) and the white floor box under it, one tag each."""
    beads = _ring()
    payload = np.zeros(KNOT_AUX_STRIDE, np.float32)
    payload[0] = len(beads)
    for i, (x, y, z) in enumerate(beads):
        payload[1 + 3 * i], payload[2 + 3 * i], payload[3 + 3 * i] = x, y, z
    payload[3 * len(beads) + 1], payload[3 * len(beads) + 2] = 1.0, KNOT_RADIUS  # closed, tube radius
    xform = np.zeros((2, 3, 4), np.float32)
    xform[0] = np.eye(3, 4, dtype=np.float32)
    xform[1] = np.array([[20, 0, 0, -9.5], [0, 0.1, 0, -0.6], [0, 0, 20, -9.5]], np.float32)  # top face at -0.5
    return SceneIR(
        kind=np.array([PrimitiveKind.KNOT, PrimitiveKind.BOX], np.uint8),
        xform=xform,
        rgba=np.ones((2, 4), np.float32),
        tag=np.array([0, 1], np.int32),  # glow, floor
        source=np.zeros(2, np.int32),
        generation=np.zeros(2, np.int32),
        aux=np.array([0, -1], np.int32),
        aux_data=np.zeros((1, 13), np.float32),
        aux_k=payload[None, :].copy(),
        tags=("glow", "floor"),
    )


def _knot_tube_area() -> float:
    """The tube's lateral area 2πr·L (L: the bead ring's polyline length) — what the emitter declares."""
    beads = np.array(_ring(), np.float32)
    spans = np.diff(np.vstack([beads, beads[:1]]), axis=0)
    return float(2 * np.pi * KNOT_RADIUS * np.linalg.norm(spans, axis=1).sum())


def test_a_knot_is_packed_as_a_tube_light() -> None:
    prepared = prepare(_knot_above_floor(), declared=KNOT_DECLARED)
    emit = prepared.emitters.emit_f
    assert len(prepared.emitters) == 1
    assert emit[0, E_KIND] == 3.0  # the knot kind
    assert emit[0, E_GEO] == 0.0 and emit[0, E_GEO + 1] == pytest.approx(KNOT_RADIUS)  # payload row, radius
    assert emit[0, E_AREA] == pytest.approx(_knot_tube_area(), rel=1e-5)


def test_an_emissive_knot_lights_the_floor() -> None:
    scene = _knot_above_floor()
    settings = replace(script_settings(scene), width=16, height=16, samples=32, samples_per_pass=32,
                       integrator="path", max_bounces=2, sun_irradiance=(0.0, 0.0, 0.0))  # fmt: skip
    means = []
    for lamp in (GLOW, DARK):
        prepared = prepare(scene, declared={"glow": lamp, "floor": WHITE_DIFFUSE})
        frame = scene_frame(prepared.scene_settings, settings, prepared.lo, prepared.hi, None)
        image = render(prepared, settings, CpuBackend(), frame).image
        means.append(float(image[6:10, 6:10].mean()))
    lit, unlit = means
    assert lit > 10 * unlit, f"the emissive knot does not light the floor ({lit} vs {unlit})"
