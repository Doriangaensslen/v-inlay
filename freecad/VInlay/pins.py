# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
"""Positioning holes: positions and G-code. Needs no FreeCAD, so it can be tested on its own."""
import math

PIN_CLEAR = 1.0  # minimum distance hole edge - logo corner / saw zone edge / board edge / board bottom
RING_STEP = 0.4  # radial step between the rings of a large hole, as a share of the tool diameter


def pin_offset(p):
    """Distance of the hole centre from the logo corner (in X and in Y)."""
    return p["pin_offset"] if p.get("pin_offset", 0) > 0 else p["male_margin"] / 2


def pin_positions(p, bounds):
    """Hole centres on the base board in logo coordinates (centre = 0/0), diagonally outside the logo corners.
    The plug lies upside down on it when gluing: there the holes are at (-x, y)."""
    x0, y0, x1, y1 = bounds
    a = pin_offset(p)
    if p.get("pin_layout") == "fr_bl":
        return [(x1 + a, y0 - a), (x0 - a, y1 + a)]
    return [(x0 - a, y0 - a), (x1 + a, y1 + a)]


def ring_radii(hole_d, tool_d):
    """Radii of the tool centre for the helices of one hole, from inside to outside.
    One ring as long as no core can remain in the middle; for larger holes several rings, the
    innermost one so small that the tool covers the centre, neighbouring rings at most
    RING_STEP x tool diameter apart."""
    R = (hole_d - tool_d) / 2
    rt = tool_d / 2
    if R < 0.01:
        return []
    if R <= 0.95 * rt:
        return [R]
    r0 = 0.5 * rt
    n = int(math.ceil((R - r0) / (RING_STEP * tool_d) - 1e-9))
    return [r0 + (R - r0) * k / n for k in range(n + 1)]


def pin_gcode(pts, z_top, z_bottom, hole_d, tool_d, feed, plunge, safe):
    """G-code for the positioning holes (feeds in mm/s as in FreeCAD paths).
    Hole larger than the tool: helix with half circles, at the bottom one flat circle; large holes
    in several rings from inside to outside, so that no core remains.
    Hole = tool diameter: plunge with chip breaking."""
    f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".")
    radii = ring_radii(hole_d, tool_d)
    fh = max(plunge, feed * 0.5)
    out = []
    for x, y in pts:
        R0 = radii[0] if radii else 0.0
        out += [f"G0 Z{f(safe)}", f"G0 X{f(x + R0)} Y{f(y)}", f"G0 Z{f(z_top + 1)}"]
        if not radii:
            q = max(0.5, min(2.0, tool_d / 2))
            z = z_top
            while z > z_bottom + 1e-6:
                z = max(z_bottom, z - q)
                out.append(f"G1 Z{f(z)} F{f(plunge)}")
                out.append(f"G0 Z{f(z_top + 1)}")
                if z > z_bottom + 1e-6:
                    out.append(f"G0 Z{f(z + 0.5)}")
        else:
            for k, R in enumerate(radii):
                if k > 0:
                    # next ring: up above the board, over to the start of the ring
                    out += [f"G0 Z{f(z_top + 1)}", f"G0 X{f(x + R)} Y{f(y)}"]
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
