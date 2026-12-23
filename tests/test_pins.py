# SPDX-License-Identifier: LGPL-2.1-or-later
"""Positioning holes: no core may remain, small holes keep their previous G-code."""
import math
import re

import pytest


def _reference_gcode(pts, z_top, z_bottom, hole_d, tool_d, feed, plunge, safe):
    """G-code of V-Inlay 0.2.x (one helix), for holes up to about twice the tool diameter."""
    f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".")
    R = (hole_d - tool_d) / 2
    fh = max(plunge, feed * 0.5)
    out = []
    for x, y in pts:
        out += [f"G0 Z{f(safe)}", f"G0 X{f(x + max(R, 0))} Y{f(y)}", f"G0 Z{f(z_top + 1)}"]
        if R < 0.01:
            q = max(0.5, min(2.0, tool_d / 2))
            z = z_top
            while z > z_bottom + 1e-6:
                z = max(z_bottom, z - q)
                out.append(f"G1 Z{f(z)} F{f(plunge)}")
                out.append(f"G0 Z{f(z_top + 1)}")
                if z > z_bottom + 1e-6:
                    out.append(f"G0 Z{f(z + 0.5)}")
        else:
            pitch = 1.0 if R >= 0.5 else 0.5
            n = max(1, int(math.ceil((z_top - z_bottom) / pitch - 1e-9)))
            dz = (z_top - z_bottom) / n / 2
            out.append(f"G1 Z{f(z_top)} F{f(plunge)}")
            z = z_top
            for _ in range(n):
                z -= dz
                out.append(f"G3 X{f(x - R)} Y{f(y)} Z{f(z)} I{f(-R)} J0 F{f(fh)}")
                z -= dz
                out.append(f"G3 X{f(x + R)} Y{f(y)} Z{f(z)} I{f(R)} J0 F{f(fh)}")
            out.append(f"G3 X{f(x - R)} Y{f(y)} I{f(-R)} J0 F{f(fh)}")
            out.append(f"G3 X{f(x + R)} Y{f(y)} I{f(R)} J0 F{f(fh)}")
            out.append(f"G1 X{f(x)} Y{f(y)} F{f(fh)}")
        out.append(f"G0 Z{f(safe)}")
    return out


@pytest.mark.parametrize("hole,tool", [(6, 6), (6.5, 6), (8, 6), (10, 6), (6, 4), (7.5, 4), (3.5, 3.175)])
def test_small_holes_unchanged(pins, hole, tool):
    args = ([(10.0, 20.0), (-30.5, 7.25)], 0.0, -7.0, hole, tool, 25.0, 5.0, 5.0)
    assert pins.pin_gcode(*args) == _reference_gcode(*args)


def _uncut(radii, hole_d, tool_d, n=120):
    """Points of the hole that no ring reaches (polar grid)."""
    rt, out = tool_d / 2, []
    for i in range(n + 1):
        rho = hole_d / 2 * i / n * 0.999
        if radii:
            ok = any(abs(rho - r) <= rt + 1e-9 for r in radii)
        else:
            ok = rho <= rt + 1e-9
        if not ok:
            out.append(rho)
    return out


@pytest.mark.parametrize("tool", [3.175, 4.0, 6.0])
@pytest.mark.parametrize("hole", [6, 8, 10, 12, 16, 20, 30])
def test_no_core_remains(pins, hole, tool):
    if hole < tool:
        pytest.skip("hole smaller than the tool is rejected by pin_problems")
    radii = pins.ring_radii(hole, tool)
    assert not _uncut(radii, hole, tool)
    if radii:
        assert radii[-1] == pytest.approx((hole - tool) / 2)
        steps = [b - a for a, b in zip(radii, radii[1:])]
        assert all(s <= pins.RING_STEP * tool + 1e-9 for s in steps)


def test_large_hole_gcode(pins):
    # 12 mm hole, 4 mm end mill: the 0.2.x helix (radius 4) left a 4 mm core
    g = pins.pin_gcode([(0.0, 0.0)], 0.0, -5.0, 12.0, 4.0, 25.0, 5.0, 5.0)
    radii = sorted({abs(float(m)) for m in re.findall(r"G3 X(-?[\d.]+) Y0 I", "\n".join(g))})
    assert len(radii) >= 3 and radii[0] <= 2.0 and radii[-1] == pytest.approx(4.0)
    # every ring reaches the full depth
    assert sum(1 for line in g if line.startswith("G3") and "Z-5" in line) == len(radii)
    assert g[-2] == "G1 X0 Y0 F12.5" and g[-1] == "G0 Z5"
