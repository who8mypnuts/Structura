"""Curated knot library (KNOTS_TAB_PLAN Phases 0 and 4): the loader of the curated knot catalogue."""

from __future__ import annotations

import numpy as np

from structura.core.scene.knot_library import CATEGORIES, KnotComponent, categories, knots


def test_library_loads_the_curated_knots() -> None:
    """Phase 0's hand-written knots and Phase 4's converted KnotPlot catalogue are all present."""
    assert {"trefoil", "unknot", "hopf"} <= set(knots())
    assert len(knots()) >= 50  # Phase 4: a catalogue large enough for the gallery's "large list" fidelity
    assert set(categories()) == set(CATEGORIES)


def test_every_catalogue_knot_has_a_category_and_buildable_beads() -> None:
    for name, knot in knots().items():
        assert knot.category in CATEGORIES, name
        assert knot.components, name
        for component in knot.components:
            assert component.beads and component.radius > 0.0, name


def test_converted_knots_are_centred_and_fit_a_unit_box() -> None:
    """The conversion tool normalises each KnotPlot sample, so the gallery's framing is consistent."""
    for name in ("3_1", "4_1", "rgs_1"):
        (component,) = knots()[name].components
        points = np.array(component.beads)
        centre = (points.min(axis=0) + points.max(axis=0)) / 2
        assert np.allclose(centre, 0.0, atol=1e-5), name
        assert np.ptp(points, axis=0).max() == 1.0, name


def test_the_hopf_link_has_two_components() -> None:
    assert len(knots()["hopf"].components) == 2


def test_trefoil_is_a_closed_torus_knot() -> None:
    (component,) = knots()["trefoil"].components
    assert isinstance(component, KnotComponent)
    assert component.closed
    assert len(component.beads) >= 3  # long enough to tessellate a smooth tube
    assert component.radius > 0.0
    assert len(component.rgba) == 4


def test_unknot_is_one_closed_loop() -> None:
    (component,) = knots()["unknot"].components
    assert isinstance(component, KnotComponent)
    assert component.closed
    assert len(component.beads) >= 3
    assert component.radius > 0.0
    assert len(component.rgba) == 4


def test_knot_library_is_loaded_once_per_process() -> None:
    assert knots() is knots()
