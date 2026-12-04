"""Continuous swept-tube meshes for knots (KNOTS_TUBE_PLAN).

A knot component is a bead polyline. The old tessellator drew one capped cylinder per span, so every bend had
two flat caps and a wedge-shaped gap. This module sweeps one ring per bead, shares the rings between adjacent
spans, and adds a hemispherical cap only at an open end. The frames are parallel-transported and the closure
twist of a closed loop is distributed around the loop, so the seam is invisible.
"""

from __future__ import annotations

import numpy as np

from ..scene.ir import SceneIR
from .trimesh import TriMesh, cofactor, normalise

__all__ = ["CAP_RINGS", "frames", "sweep_tube", "tube_mesh"]

CAP_RINGS = 4


def frames(points: np.ndarray, closed: bool) -> tuple[np.ndarray, np.ndarray]:
    """(tangents, normals) at each bead: parallel transport, with a closed loop's twist spread around it."""
    n = len(points)
    if closed and n >= 3:
        tangents = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    else:
        tangents = np.empty_like(points)
        tangents[0] = points[1] - points[0]
        tangents[-1] = points[-1] - points[-2]
        tangents[1:-1] = points[2:] - points[:-2]
    tangents = _unit(tangents)
    reference = np.array([0.0, 0.0, 1.0]) if abs(tangents[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    normals = np.empty_like(points)
    normals[0] = _unit(reference - np.dot(reference, tangents[0]) * tangents[0])
    for i in range(1, n):
        normal = normals[i - 1] - np.dot(normals[i - 1], tangents[i]) * tangents[i]
        if np.linalg.norm(normal) < 1e-8:
            reference = np.array([0.0, 0.0, 1.0]) if abs(tangents[i, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
            normal = reference - np.dot(reference, tangents[i]) * tangents[i]
        normals[i] = _unit(normal)
    if closed and n >= 3:
        transported = _unit(normals[-1] - np.dot(normals[-1], tangents[0]) * tangents[0])
        angle = np.arctan2(np.dot(np.cross(transported, normals[0]), tangents[0]), np.dot(transported, normals[0]))
        for i in range(n):
            turn = angle * i / n
            normals[i] = normals[i] * np.cos(turn) + np.cross(tangents[i], normals[i]) * np.sin(turn)
    return tangents, _unit(normals)


def _unit(v: np.ndarray) -> np.ndarray:
    """Normalise rows, leaving a safe axis for a zero-length row."""
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.where(n > 1e-30, v / np.maximum(n, 1e-30), np.array([0.0, 0.0, 1.0]))


def _rings(
    points: np.ndarray, tangents: np.ndarray, normals: np.ndarray, radius: float, segments: int
) -> tuple[np.ndarray, np.ndarray]:
    """The tube's ring positions and their outward radial normals at every bead."""
    binormals = np.cross(tangents, normals)
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    radial = np.cos(angles)[None, :, None] * normals[:, None, :] + np.sin(angles)[None, :, None] * binormals[:, None, :]
    return points[:, None, :] + radius * radial, radial


def _side_triangles(n: int, segments: int, closed: bool) -> np.ndarray:
    """Two triangles per span, sharing the rings at both ends."""
    count = n if closed else n - 1
    i = np.arange(count)[:, None]
    k = np.arange(segments)[None, :]
    j = (i + 1) % n
    k2 = (k + 1) % segments
    a, b = i * segments + k, i * segments + k2
    c, d = j * segments + k2, j * segments + k
    return np.concatenate([np.stack([a, b, c], -1), np.stack([a, c, d], -1)]).reshape(-1, 3)


def _cap(
    points: np.ndarray, tangents: np.ndarray, normals: np.ndarray, radius: float, segments: int, end: int, offset: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A hemispherical cap at ``end`` (0 or -1): positions, normals and triangles."""
    bead = points[end]
    tangent = -tangents[end] if end == 0 else tangents[end]
    normal, binormal = normals[end], np.cross(tangents[end], normals[end])
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    previous = 0 if end == 0 else (len(points) - 1) * segments
    cursor = offset
    positions, out_normals, triangles = [], [], []
    for ring in range(1, CAP_RINGS + 1):
        phi = 0.5 * np.pi * ring / CAP_RINGS
        centre = bead + tangent * radius * np.sin(phi)
        k = np.arange(segments)
        k2 = (k + 1) % segments
        if ring == CAP_RINGS:
            pole = cursor
            positions.append((bead + tangent * radius)[None, :])
            out_normals.append(tangent[None, :])
            if end == 0:
                triangles.append(np.stack([previous + k, previous + k2, np.full(segments, pole)], -1))
            else:
                triangles.append(np.stack([previous + k, np.full(segments, pole), previous + k2], -1))
            break
        radial = np.cos(angles)[:, None] * normal + np.sin(angles)[:, None] * binormal
        ring_positions = centre + radius * np.cos(phi) * radial
        positions.append(ring_positions)
        out_normals.append(_unit(ring_positions - bead))
        a, b = previous + k, previous + k2
        c, d = cursor + k2, cursor + k
        if end == 0:
            triangles.append(np.stack([a, c, b], -1))
            triangles.append(np.stack([a, d, c], -1))
        else:
            triangles.append(np.stack([a, b, c], -1))
            triangles.append(np.stack([a, c, d], -1))
        previous = cursor
        cursor += segments
    return np.vstack(positions), np.vstack(out_normals), np.concatenate(triangles)


def _sphere(centre: np.ndarray, radius: float, segments: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A watertight UV sphere with one shared vertex at each pole (a one-bead component)."""
    rings = max(4, segments // 2)
    theta = np.linspace(0.0, np.pi, rings + 1)
    phi = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    directions = [np.array([[0.0, 1.0, 0.0]])]
    for t in theta[1:-1]:
        ring = np.stack([np.sin(t) * np.cos(phi), np.full(segments, np.cos(t)), np.sin(t) * np.sin(phi)], -1)
        directions.append(ring)
    directions.append(np.array([[0.0, -1.0, 0.0]]))
    unit = np.vstack(directions)
    k = np.arange(segments)
    k2 = (k + 1) % segments
    triangles = [np.stack([np.zeros(segments, int), 1 + k, 1 + k2], -1)]
    last = rings - 2  # the last interior ring's 0-based row
    for row in range(last):
        a, b = 1 + row * segments, 1 + (row + 1) * segments
        triangles.append(np.stack([a + k, a + k2, b + k2], -1))
        triangles.append(np.stack([a + k, b + k2, b + k], -1))
    start = 1 + last * segments
    triangles.append(np.stack([start + k, np.full(segments, len(unit) - 1), start + k2], -1))
    indices = np.concatenate(triangles)
    positions = centre + radius * unit
    return positions, unit, indices


def _orient(positions: np.ndarray, normals: np.ndarray, indices: np.ndarray) -> np.ndarray:
    """Flip triangles whose winding opposes their vertex normals."""
    a = positions[indices[:, 1]] - positions[indices[:, 0]]
    b = positions[indices[:, 2]] - positions[indices[:, 0]]
    face = np.cross(a, b)
    flip = np.einsum("ij,ij->i", face, normals[indices].sum(axis=1)) < 0
    indices[flip] = indices[flip][:, ::-1]
    return indices


def sweep_tube(
    beads: np.ndarray, closed: bool, radius: float, segments: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Object-space tube: positions, normals and triangle indices (caps only at open ends)."""
    points = np.asarray(beads, np.float64)
    segments = max(3, int(segments))
    if len(points) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    if len(points) == 1:
        sphere_positions, sphere_normals, sphere_indices = _sphere(points[0], radius, segments)
        return sphere_positions, sphere_normals, _orient(sphere_positions, sphere_normals, sphere_indices)
    closed = bool(closed) and len(points) >= 3
    tangents, normals = frames(points, closed)
    ring_positions, ring_normals = _rings(points, tangents, normals, radius, segments)
    positions: list[np.ndarray] = [ring_positions.reshape(-1, 3)]
    out_normals: list[np.ndarray] = [ring_normals.reshape(-1, 3)]
    triangles: list[np.ndarray] = [_side_triangles(len(points), segments, closed)]
    if not closed:
        offset = len(points) * segments
        for end in (0, -1):
            cap_positions, cap_normals, cap_triangles = _cap(points, tangents, normals, radius, segments, end, offset)
            positions.append(cap_positions)
            out_normals.append(cap_normals)
            triangles.append(cap_triangles)
            offset += len(cap_positions)
    vertices = np.vstack(positions)
    vertex_normals = np.vstack(out_normals)
    indices = _orient(vertices, vertex_normals, np.concatenate(triangles))
    return vertices, vertex_normals, indices


def tube_mesh(scene: SceneIR, row: int, segments: int) -> TriMesh:
    """The world-space tube of one knot row (object-space sweep + the row's instance affine)."""
    index = int(scene.aux[row])
    if index < 0:
        return TriMesh.empty()
    payload = scene.aux_k[index]
    n = int(payload[0])
    if n <= 0:
        return TriMesh.empty()
    beads = np.empty((n, 3), np.float64)
    beads[:, 0] = payload[1 : 1 + 3 * n : 3]
    beads[:, 1] = payload[2 : 2 + 3 * n : 3]
    beads[:, 2] = payload[3 : 3 + 3 * n : 3]
    closed = bool(int(payload[3 * n + 1]))
    radius = float(payload[3 * n + 2])
    positions, normals, indices = sweep_tube(beads, closed, radius, segments)
    x = scene.xform[row].astype(np.float64)
    linear, offset = x[:, :3], x[:, 3]
    positions = positions @ linear.T + offset
    normals = normalise(normals @ cofactor(linear[None, :, :])[0].T)
    if np.linalg.det(linear) < 0:
        indices = indices[:, ::-1]
    colors = np.broadcast_to(scene.rgba[row], (len(positions), 4)).astype(np.float32)
    owners = np.full(len(indices), row, np.int64)
    return TriMesh(positions.astype(np.float32), normals, colors, indices.astype(np.uint32), owners)
