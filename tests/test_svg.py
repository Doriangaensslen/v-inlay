# SPDX-License-Identifier: LGPL-2.1-or-later
"""SVG reader: one file per case from the review in FreeCAD/Addons#264, plus a plain file."""
import math

import pytest

PX = 25.4 / 96


def area(svg, data, name):
    g, warn = svg.read_svg(data(name))
    return g, warn


def test_plain(svg, data):
    g, warn = area(svg, data, "plain.svg")
    assert g.area == pytest.approx(1200 + math.pi * 15 ** 2, rel=2e-3)
    assert any("text" in w for w in warn)
    # y axis points up: the file is 50 mm high, everything lies between y = -50 and 0
    assert -50 - 1e-6 <= g.bounds[1] and g.bounds[3] <= 1e-6


def test_shape_inside_hole_nonzero(svg, data):
    g, _ = area(svg, data, "ring_with_dot.svg")
    assert g.area == pytest.approx(80 * 80 - 40 * 40 + 20 * 20)
    assert g.contains(svg.Polygon([(49, -49), (51, -49), (51, -51)]))  # the dot is there


def test_shape_inside_hole_evenodd(svg, data):
    g, _ = area(svg, data, "ring_with_dot_evenodd.svg")
    assert g.area == pytest.approx(80 * 80 - 40 * 40 + 20 * 20)


def test_css_classes(svg, data):
    g, warn = area(svg, data, "css_classes.svg")
    # .a has no fill and is skipped; .b is filled; "a b": the later rule .b wins
    assert g.area == pytest.approx(20 * 20 + 30 * 30)
    assert any("CSS" in w for w in warn)  # "g > rect" is not supported


def test_compact_arc_flags(svg, data):
    g1, w1 = area(svg, data, "arc_compact.svg")
    g2, _ = area(svg, data, "arc_spaced.svg")
    assert not w1
    assert g1.area == pytest.approx(math.pi * 40 ** 2 / 2, rel=2e-3)
    assert g1.symmetric_difference(g2).area < 1e-9


def test_percent_size_keeps_aspect_ratio(svg, data):
    g, _ = area(svg, data, "percent_size.svg")
    x0, y0, x1, y1 = g.bounds
    assert (x1 - x0) / (y1 - y0) == pytest.approx(2.0)
    assert x1 - x0 == pytest.approx(200 * PX)


def test_rounded_rect(svg, data):
    g, _ = area(svg, data, "rounded_rect.svg")
    assert g.area == pytest.approx(80 * 60 - (4 - math.pi) * 10 ** 2, rel=1e-3)


def test_broken_path_warns(svg, tmp_path):
    f = tmp_path / "broken.svg"
    f.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10">'
                 '<path d="M1 1 L9 1 L9 9 L1 9 Z M2 2 L x"/></svg>')
    g, warn = svg.read_svg(str(f))
    assert g.area == pytest.approx(64)
    assert any("could not be read" in w for w in warn)


def test_no_filled_shapes(svg, tmp_path):
    f = tmp_path / "empty.svg"
    f.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"><rect width="5" height="5" fill="none"/></svg>')
    with pytest.raises(RuntimeError):
        svg.read_svg(str(f))


def test_self_intersecting_nonzero(svg, tmp_path):
    # a five-pointed star drawn in one stroke: nonzero fills the centre, evenodd does not
    pts = [(50 + 40 * math.sin(math.radians(144 * k)), 50 - 40 * math.cos(math.radians(144 * k))) for k in range(5)]
    d = "M" + " L".join(f"{x:.4f} {y:.4f}" for x, y in pts) + " Z"
    for rule, filled in (("nonzero", True), ("evenodd", False)):
        f = tmp_path / f"star_{rule}.svg"
        f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">'
                     f'<path fill-rule="{rule}" d="{d}"/></svg>')
        g, _ = svg.read_svg(str(f))
        assert g.contains(svg.Polygon([(49.5, -49.5), (50.5, -49.5), (50.5, -50.5)])) == filled


def test_entities_rejected(svg, tmp_path):
    f = tmp_path / "entities.svg"
    f.write_text('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;">]>'
                 '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"><rect width="5" height="5"/><desc>&b;</desc></svg>')
    with pytest.raises(RuntimeError):
        svg.read_svg(str(f))
