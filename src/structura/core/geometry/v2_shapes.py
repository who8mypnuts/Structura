"""Tessellation of the EisenScript v2 primitives (docs/05 §9.6): cylinder, cone[r], torus[r], ellipsoid and
tube[r]. Shapes with a bracket parameter are grouped by its value, so each distinct shape is built once."""

from __future__ import annotations

import numpy as np

from ..scene.ir import PrimitiveKind as K
from ..scene.ir import SceneIR
from .trimesh import TriMesh, beams, instanced, normalise
from .unit_shapes import Mesh, unit_cylinder, unit_sphere, unit_torus

V2_KINDS = (K.CYLINDER, K.CONE, K.TORUS, K.ELLIPSOID, K.TUBE)


def tube_ends(xform: np.ndarray, params: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(a, b, world radius) of tubes: the line from (0,.5,.5) to (1,.5,.5), radius r/2 in object units."""
    linear, t = xform[:, :, :3], xform[:, :, 3]
    a = t + 0.5 * (linear[:, :, 1] + linear[:, :, 2])
    scale = 0.5 * (np.linalg.norm(linear[:, :, 1], axis=1) + np.linalg.norm(linear[:, :, 2], axis=1))
    return a, a + linear[:, :, 0], (0.5 * params * scale).astype(np.float32)


def unit_shape(kind: K, param: float, segments: int) -> Mesh:
    """The unit-cube mesh of a v2 kind (cone and torus shaped by their parameter)."""
    if kind == K.CONE:
        return unit_cylinder(segments, max(0.0, param))
    if kind == K.TORUS:
        return unit_torus(min(max(param, 1e-3), 1.0) / 2, max(8, segments // 2), segments)
    if kind == K.ELLIPSOID:
        return unit_sphere(max(8, segments // 2), segments)
    return unit_cylinder(segments)


def _tubes(x: np.ndarray, params: np.ndarray, rgba: np.ndarray, rows: np.ndarray, segments: int) -> TriMesh:
    """A cylinder between the ends plus a sphere at each end (the renderer's capsule)."""
    a, b, radius = tube_ends(x, params)
    linear, offset = beams(a, b, radius)
    ball = np.eye(3, dtype=np.float32)[None] * (2 * radius)[:, None, None]
    sphere = unit_sphere(max(8, segments // 2), segments)
    ends = [instanced(sphere, ball, p - radius[:, None], rgba, rows) for p in (a, b)]
    return TriMesh.concat([instanced(unit_cylinder(segments), linear, offset, rgba, rows), *ends])


def _round_beam(a: np.ndarray, b: np.ndarray, radius: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(linear, offset) of a round beam from a to b with half-width radius (the round cross-section of a knot
    tube; mirrors ``beams`` but with a circular section)."""
    axis = b - a
    length = np.linalg.norm(axis, axis=1, keepdims=True)
    d = axis / np.maximum(length, 1e-30)
    helper = np.where(np.abs(d[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
    u = normalise(np.cross(d, helper))
    w = np.cross(d, u)
    r = radius[:, None]
    linear = np.stack([axis, 2 * r * u, 2 * r * w], axis=2).astype(np.float32)
    return linear, (a - r * u - r * w).astype(np.float32)


def knot_tube(scene: SceneIR, rows: np.ndarray, segments: int) -> TriMesh:
    """Smooth round tubes for the knot rows of a chunk: beads → tube (Phase 1 kind KNOT; the bead spacing
    defines the segment lengths and the knot's radius the tube half-width)."""
    parts: list[TriMesh] = []
    for row in rows:
        r = int(row)
        comp = int(scene.aux[r])
        if comp < 0:
            continue
        payload = scene.aux_k[comp]
        n = int(payload[0])
        beads = np.array(
            [[float(payload[1 + 3 * i]), float(payload[2 + 3 * i]), float(payload[3 + 3 * i])] for i in range(n)],
            np.float32,
        )
        closed = bool(int(payload[3 * n + 1]))
        radius = float(payload[3 * n + 2])
        x = scene.xform[r]
        beads = (beads @ x[:, :3].T + x[:, 3][None, :]).astype(np.float32)
        count = len(beads)
        spans = (
            [(i, (i + 1) % count) for i in range(count)] if closed else [(i, i + 1) for i in range(max(count - 1, 0))]
        )  # fmt: skip
        rgba = scene.rgba[r : r + 1]
        batch = np.array([r], np.int64)
        for i, j in spans:
            linear, offset = _round_beam(beads[i : i + 1], beads[j : j + 1], np.array([radius], np.float32))
            parts.append(instanced(unit_cylinder(segments), linear, offset, rgba, batch))
        if not closed and count > 1:
            sphere = unit_sphere(max(8, segments // 2), segments)
            ball = np.eye(3, dtype=np.float32)[None] * (2 * radius)
            cap = radius * np.ones((1, 3), np.float32)  # the sphere mesh spans 0..2r: shift its centre onto the bead
            parts.append(instanced(sphere, ball, beads[:1] - cap, rgba, batch))
            parts.append(instanced(sphere, ball, beads[-1:] - cap, rgba, batch))
    return TriMesh.concat(parts)


def v2_kind_mesh(scene: SceneIR, kind: K, rows: np.ndarray, segments: int) -> TriMesh:
    x = scene.xform[rows].astype(np.float32)
    params, rgba = scene.params(rows), scene.rgba[rows]
    if kind == K.TUBE:
        return _tubes(x, params, rgba, rows, segments)
    groups = np.unique(params) if kind in (K.CONE, K.TORUS) else np.zeros(1, np.float32)
    parts = []
    for value in groups:
        take = params == value if kind in (K.CONE, K.TORUS) else np.ones(len(rows), bool)
        mesh = unit_shape(kind, float(value), segments)
        parts.append(instanced(mesh, x[take, :, :3], x[take, :, 3], rgba[take], rows[take]))
    return TriMesh.concat(parts)
