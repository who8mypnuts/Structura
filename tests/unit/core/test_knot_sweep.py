"""Continuous swept-tube geometry for knots (KNOTS_TUBE_PLAN Task 4)."""

from __future__ import annotations

import numpy as np
import pytest

from structura.core.geometry.knot_sweep import frames, sweep_tube, tube_mesh
from structura.core.scene.ir import KNOT_AUX_STRIDE, PrimitiveKind, SceneIR

SQUARE = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
OPEN = np.array([[0.0, 0.0, 0.0], [0.5, 0.3, 0.0], [1.0, 0.0, 0.0]])


def _edges(indices: np.ndarray) -> np.ndarray:
    return np.sort(np.concatenate([indices[:, [0, 1]], indices[:, [1, 2]], indices[:, [2, 0]]]), axis=1)


def _boundary_edges(indices: np.ndarray) -> int:
    _, counts = np.unique(_edges(indices), axis=0, return_counts=True)
    return int((counts != 2).sum())


def _components(indices: np.ndarray, vertices: int) -> int:
    parent = list(range(vertices))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in np.unique(_edges(indices), axis=0):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[ra] = rb
    used = np.unique(indices)
    return len({find(int(v)) for v in used})


def _euler(positions: np.ndarray, indices: np.ndarray) -> int:
    return len(positions) - len(np.unique(_edges(indices), axis=0)) + len(indices)


def test_a_closed_tube_is_one_watertight_torus() -> None:
    positions, normals, indices = sweep_tube(SQUARE, True, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _components(indices, len(positions)) == 1
    assert _euler(positions, indices) == 0  # a torus: V - E + F = 0
    assert np.allclose(np.linalg.norm(normals, axis=1), 1.0, atol=1e-5)


def test_an_open_tube_has_round_caps() -> None:
    positions, normals, indices = sweep_tube(OPEN, False, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _components(indices, len(positions)) == 1
    assert _euler(positions, indices) == 2  # a capped tube is a sphere
    assert np.allclose(np.linalg.norm(normals, axis=1), 1.0, atol=1e-5)
    tangent = OPEN[-1] - OPEN[-2]
    tangent /= np.linalg.norm(tangent)
    assert (positions @ tangent).max() > OPEN[-1] @ tangent + 0.09  # the cap reaches one radius past the last bead


def test_a_single_bead_is_a_sphere() -> None:
    positions, normals, indices = sweep_tube(np.array([[0.5, 0.5, 0.5]]), False, 0.1, 16)
    assert _boundary_edges(indices) == 0
    assert _euler(positions, indices) == 2
    assert np.allclose(np.linalg.norm(normals, axis=1), 1.0, atol=1e-5)
    assert np.allclose(positions.min(axis=0), [0.4, 0.4, 0.4], atol=1e-5)
    assert np.allclose(positions.max(axis=0), [0.6, 0.6, 0.6], atol=1e-5)


def test_a_closed_loop_distributes_its_closure_twist() -> None:
    angle = 2.0 * np.pi * np.arange(16) / 16
    points = np.stack([np.cos(angle), np.sin(angle), 0.3 * np.sin(2.0 * angle)], axis=1)
    tangents, normals = frames(points, True)
    transported = normals[-1] - np.dot(normals[-1], tangents[0]) * tangents[0]
    transported /= np.linalg.norm(transported)
    residual = np.degrees(
        np.arctan2(np.dot(np.cross(transported, normals[0]), tangents[0]), np.dot(transported, normals[0]))
    )
    assert abs(residual) < 2.0  # the raw transport is ~88 degrees; the correction spreads it out


def _knot_scene(scale: float) -> SceneIR:
    beads = SQUARE
    n = len(beads)
    payload = np.zeros(KNOT_AUX_STRIDE, np.float32)
    payload[0] = n
    for i, (x, y, z) in enumerate(beads):
        payload[1 + 3 * i], payload[2 + 3 * i], payload[3 + 3 * i] = x, y, z
    payload[3 * n + 1], payload[3 * n + 2] = 1.0, 0.1
    xform = np.eye(3, 4, dtype=np.float32)[None].copy()
    xform[0, :, :3] *= scale
    return SceneIR(
        kind=np.array([PrimitiveKind.KNOT], np.uint8),
        xform=xform,
        rgba=np.array([[0.8, 0.2, 0.2, 1.0]], np.float32),
        tag=np.zeros(1, np.int32),
        source=np.zeros(1, np.int32),
        generation=np.zeros(1, np.int32),
        aux=np.array([0], np.int32),
        aux_data=np.zeros((1, 13), np.float32),
        aux_k=payload[None, :].copy(),
        tags=("",),
    )


def _signed_volume(mesh: object) -> float:
    positions = mesh.positions[mesh.indices]  # type: ignore[attr-defined]
    return float(np.einsum("ij,ij->i", positions[:, 0], np.cross(positions[:, 1], positions[:, 2])).sum() / 6.0)


def test_the_tube_radius_scales_with_the_instance() -> None:
    one = tube_mesh(_knot_scene(1.0), 0, 16)
    two = tube_mesh(_knot_scene(2.0), 0, 16)
    assert _signed_volume(two) == pytest.approx(8.0 * _signed_volume(one), rel=0.02)
