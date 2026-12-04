"""The v2 solids in the precision engine agree with their tessellated meshes (docs/05 §9.6)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from structura.compute.cpu import CpuBackend
from structura.core.build.api import build_scene
from structura.core.geometry.tessellate import TessOptions, tessellate
from structura.core.lang.api import compile_script
from structura.core.scene.ir import KNOT_AUX_STRIDE, PrimitiveKind, SceneIR
from structura.render.api import prepare, render
from structura.render.config import Frame
from structura.render.kernels.scene import RK_KNOT
from structura.render.pack import pack_scene
from structura.render.settings import RenderSettings

SETTINGS = RenderSettings(width=64, height=48, samples=4, samples_per_pass=4, integrator="preview", aovs=True)


def _scene(call: str) -> SceneIR:
    return build_scene(compile_script(f"#version 2\n{{ rx 35 ry 25 }} {call}\n").program).scene


def _as_triangles(scene: SceneIR) -> SceneIR:
    """The same shape as a soup of triangle[…] primitives (the tessellation at the finest level)."""
    mesh = tessellate(scene, TessOptions(lod="ultra"))
    corners = mesh.positions[mesh.indices].reshape(-1, 9)
    n = len(corners)
    xform = np.broadcast_to(np.eye(3, 4, dtype=np.float32), (n, 3, 4)).copy()
    aux = np.zeros((n, 13), np.float32)
    aux[:, :9] = corners
    return SceneIR(np.full(n, PrimitiveKind.TRIANGLE, np.uint8), xform, np.ones((n, 4), np.float32),
                   np.zeros(n, np.int32), np.zeros(n, np.int32), np.zeros(n, np.int32),
                   np.arange(n, dtype=np.int32), aux, np.zeros((0, KNOT_AUX_STRIDE), np.float32), ("",))  # fmt: skip


def _knot_beads(closed: bool) -> list[tuple[float, float, float]]:
    """The bead polyline of a knot: a closed loop or an open curve, authored in the knot's own frame."""
    if closed:
        return [
            (0.5 + 0.25 * math.cos(2 * math.pi * i / 16), 0.5 + 0.25 * math.sin(2 * math.pi * i / 16), 0.5)
            for i in range(16)
        ]
    return [(0.2, 0.2, 0.5), (0.5, 0.35, 0.5), (0.8, 0.2, 0.5)]  # fmt: skip


def _knot_scene(beads: list[tuple[float, float, float]], closed: bool, radius: float = 0.1) -> SceneIR:
    """One knot primitive: a bead polyline (closed or open) with a tube radius and colour."""
    n = len(beads)
    payload = np.zeros(KNOT_AUX_STRIDE, np.float32)
    payload[0] = n
    for i, (x, y, z) in enumerate(beads):
        payload[1 + 3 * i], payload[2 + 3 * i], payload[3 + 3 * i] = x, y, z
    payload[3 * n + 1], payload[3 * n + 2] = float(closed), radius
    return SceneIR(
        kind=np.array([PrimitiveKind.KNOT], np.uint8),
        xform=np.broadcast_to(np.eye(3, 4, dtype=np.float32), (1, 3, 4)).copy(),
        rgba=np.array([[0.8, 0.2, 0.2, 1.0]], np.float32),
        tag=np.zeros(1, np.int32),
        source=np.zeros(1, np.int32),
        generation=np.zeros(1, np.int32),
        aux=np.array([0], np.int32),
        aux_data=np.zeros((1, 13), np.float32),
        aux_k=payload[None, :].copy(),
        tags=("",),
    )


def _coverage(scene: SceneIR, frame_from: SceneIR) -> np.ndarray:
    fit = prepare(frame_from)
    prepared = prepare(scene)
    from structura.render.config import scene_frame  # noqa: PLC0415

    frame: Frame = scene_frame(fit.scene_settings, SETTINGS, fit.lo, fit.hi, None)
    aovs = render(prepared, SETTINGS, CpuBackend(), frame).aovs
    assert aovs is not None
    return aovs.alpha


@pytest.mark.parametrize("call", ["cylinder", "cone[0.4]", "torus[0.3]", "ellipsoid", "tube[0.3]"])
def test_analytic_silhouettes_match_the_tessellated_mesh(call: str) -> None:
    scene = _scene(call)
    analytic, meshed = _coverage(scene, scene), _coverage(_as_triangles(scene), scene)
    assert analytic.mean() > 0.02
    assert np.abs(analytic - meshed).mean() < 0.01, f"{call}: silhouettes differ"


def test_a_uniform_ellipsoid_is_a_sphere() -> None:
    sphere = build_scene(compile_script("#version 2\nsphere\n").program).scene
    ellipsoid = _scene("ellipsoid")
    assert np.abs(_coverage(sphere, sphere) - _coverage(build_scene(
        compile_script("#version 2\nellipsoid\n").program).scene, sphere)).mean() < 0.005  # fmt: skip
    assert len(ellipsoid) == 1


def test_a_knot_packs_into_the_knot_primitive() -> None:
    scene = _knot_scene(_knot_beads(True), True)
    packed = pack_scene(scene)
    assert len(packed) == 1
    assert packed.prim_u[0, 0] == RK_KNOT
    payload = packed.knot_f[0]
    n = int(payload[0])
    assert n == 16  # the closed loop's bead count
    assert float(payload[3 * n + 1]) == 1.0  # closed
    assert float(payload[3 * n + 2]) == pytest.approx(0.1)  # the tube radius
    assert np.allclose(packed.lo[0], [0.15, 0.15, 0.4], atol=1e-6)  # the beads' frame, not the unit cube
    assert np.allclose(packed.hi[0], [0.85, 0.85, 0.6], atol=1e-6)


def test_a_knot_tessellates_into_a_smooth_tube() -> None:
    mesh = tessellate(_knot_scene(_knot_beads(True), True), TessOptions(lod="ultra"))
    assert mesh.triangles > 0
    assert mesh.positions.shape[0] > 0


@pytest.mark.parametrize("closed", [False, True])
def test_a_knot_silhouette_matches_the_tessellated_tube(closed: bool) -> None:
    """Phase 1: the precision ray cast along a knot's beads and its smooth-tube tessellation agree."""
    scene = _knot_scene(_knot_beads(closed), closed)
    analytic, meshed = _coverage(scene, scene), _coverage(_as_triangles(scene), scene)
    assert analytic.mean() > 0.02
    assert np.abs(analytic - meshed).mean() < 0.01, f"knot closed={closed}: silhouettes differ"


def test_a_knot_authored_around_the_origin_is_not_clipped_by_the_unit_cube() -> None:
    """The catalogue's beads are centred on the origin, not in [0,1]³: the frame and the SDF must use them."""
    ring = [(0.25 * math.cos(2 * math.pi * i / 16), 0.25 * math.sin(2 * math.pi * i / 16), 0.0) for i in range(16)]
    centred = _knot_scene(ring, True)
    shifted = _knot_scene([(x + 0.5, y + 0.5, z + 0.5) for x, y, z in ring], True)
    assert abs(_coverage(centred, centred).mean() - _coverage(shifted, shifted).mean()) < 0.01


def test_an_open_one_bead_knot_is_a_sphere() -> None:
    scene = _knot_scene([(0.5, 0.5, 0.5)], False, radius=0.2)
    assert _coverage(scene, scene).mean() > 0.01


def test_a_knot_subset_reindexes_its_own_payload_table() -> None:
    """A knot's aux indexes the knot payload table, not the classic aux table (the two counters are separate)."""
    knot = _knot_scene(_knot_beads(True), True)
    rows = np.array([PrimitiveKind.TRIANGLE, PrimitiveKind.KNOT], np.uint8)
    both = SceneIR(
        kind=rows,
        xform=np.broadcast_to(np.eye(3, 4, dtype=np.float32), (2, 3, 4)).copy(),
        rgba=np.ones((2, 4), np.float32),
        tag=np.zeros(2, np.int32),
        source=np.zeros(2, np.int32),
        generation=np.zeros(2, np.int32),
        aux=np.array([0, 0], np.int32),  # the triangle's classic aux row, the knot's payload row
        aux_data=np.zeros((1, 13), np.float32),
        aux_k=knot.aux_k.copy(),
        tags=("",),
    )
    only = both.subset(np.array([1]))  # the knot alone
    assert only.aux.tolist() == [0] and only.aux_k.shape == (1, KNOT_AUX_STRIDE)
    assert np.array_equal(only.aux_k[0], both.aux_k[0]) and len(only.aux_data) == 0
    assert both.subset(np.arange(2)).aux_k.shape[0] == 1  # one payload row per knot, not per aux row
