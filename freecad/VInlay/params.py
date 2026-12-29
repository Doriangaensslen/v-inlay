# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
"""Settings and calculations of V-Inlay (defaults, derived values, fit corrections).
Needs no FreeCAD, so it can be tested on its own."""
import math

try:
    from FreeCAD import Qt as _Qt
    translate = _Qt.translate
except Exception:  # outside FreeCAD (tests)  # noqa: BLE001
    def translate(context, text):
        return text


DEFAULTS = dict(
    source="svg",              # "svg" or "selection"
    svg_path="",
    width=0.0,                 # 0 = original size
    origin="center",           # origin X/Y: "center" = board centre, "corner" = front left corner; Z0 = board surface
    depth=5.0,                 # pocket depth D (0.2", as usual for V-carve inlays); below DEPTH_NOTE a note
    glue_gap=0.5,              # glue gap g
    surface_gap=0.5,           # surface gap s
    fit_adjust=0.0,            # + = plug smaller (looser)
    corner_r=0.0,              # 0 = automatic
    male_margin=15.0,          # clearing margin around the logo on the plug
    female_board_margin=30.0,  # only for model/stock
    male_board_margin=30.0,
    female_board_thickness=20.0,
    male_board_thickness=12.0,  # plug height h (about D) plus a base for the positioning holes
    vbit_id="",                # "" = custom V-bit
    vbit_angle=30.0,
    vbit_tip=0.3,
    vbit_tip_measured=0.0,     # effective tip from the test groove; replaces vbit_tip in the calculation, 0 = not measured
    vbit_tip_measured_for="",  # the V-bit it was measured with (vbit_key); "" = documents of 0.3.1 and older
    vbit_shank=6.35,           # shank diameter of the custom V-bit (1/4": a 30 degree cone reaches 11 mm deep, 1/8" only 5.4 mm)
    rpm_v=18000, feed_v=800.0, plunge_v=150.0, stepdown_v=1.0, stepover_v=0.0,  # 0 = auto
    use_clear=True,
    clear_id="",               # "" = custom end mill
    clear_d=4.0,
    rpm_c=18000, feed_c=1500.0, plunge_c=250.0, stepdown_c=2.0, stepover_c=60.0,
    clear_same=True,           # same clearing tool for pocket and plug
    clear_id_m="",             # own clearing tool for the plug (if clear_same=False)
    clear_d_m=6.0,
    rpm_cm=18000, feed_cm=2000.0, plunge_cm=300.0, stepdown_cm=2.0, stepover_cm=60.0,
    flutes_v=1, flutes_c=2, flutes_cm=2,   # number of flutes of custom tools (for the chip load)
    name="Inlay",
    export=False,              # write the G-code right away
    outdir="",
    prefix="",
    post="grbl",
    machine="auto",            # machine from FreeCAD (26.x and later); "auto" = first one available, "" = none (post processor)
    make_female=True,
    make_male=True,
    check=True,
    pins=False,                # two positioning holes for aligning when gluing
    pin_layout="fl_br",        # diagonal: "fl_br" = front left + back right, "fr_bl" = front right + back left
    pin_d=6.0,                 # hole diameter
    pin_depth=5.0,             # hole depth in each board (plug: from the milled-down floor)
    pin_offset=0.0,            # hole centre from the logo corner, in X and in Y; 0 = middle of the saw zone
)


DEPTH_NOTE = 4.0  # below this pocket depth the plug sits so shallow that an inexact machine can spoil the fit

# keys of the plug clearing tool -> keys under which the plug job uses it
PLUG_CLEAR_KEYS = dict(clear_id="clear_id_m", clear_d="clear_d_m", rpm_c="rpm_cm", feed_c="feed_cm",
                       plunge_c="plunge_cm", stepdown_c="stepdown_cm", stepover_c="stepover_cm",
                       flutes_c="flutes_cm")


def side_params(p, kind):
    """Parameters as seen by one job: the plug takes its own clearing tool if one is chosen."""
    if p is None or kind not in ("Stempel", "male") or p.get("clear_same", True):
        return p
    q = dict(p)
    for a, b in PLUG_CLEAR_KEYS.items():
        q[a] = p.get(b, p.get(a))
    return q


def chipload(feed, rpm, flutes):
    """Chip load in mm per flute: feed / (spindle speed x flutes)."""
    return feed / (rpm * flutes) if rpm > 0 and flutes > 0 else 0.0


def chipload_range(diameter):
    """Usual chip load in wood (hardwood low .. softwood high) for an end mill."""
    pts = [(3.175, 0.076, 0.152), (6.35, 0.229, 0.330), (9.525, 0.381, 0.508), (12.7, 0.483, 0.584)]
    if diameter <= pts[0][0]:
        f = diameter / pts[0][0]
        return pts[0][1] * f, pts[0][2] * f
    for (d0, a0, b0), (d1, a1, b1) in zip(pts, pts[1:]):
        if diameter <= d1:
            f = (diameter - d0) / (d1 - d0)
            return a0 + f * (a1 - a0), b0 + f * (b1 - b0)
    return pts[-1][1], pts[-1][2]


def derive(p):
    """Derived values. Raises ValueError for nonsensical input."""
    if not 5 <= p["vbit_angle"] <= 150:
        raise ValueError(translate("VInlay", "The V-bit angle must be between 5 and 150 degrees."))
    if p["vbit_tip"] < 0:
        raise ValueError(translate("VInlay", "The V-bit tip must not be negative."))
    if p["depth"] <= 0:
        raise ValueError(translate("VInlay", "The pocket depth must be greater than 0."))
    if p["glue_gap"] < 0 or p["surface_gap"] < 0:
        raise ValueError(translate("VInlay", "Gaps must not be negative."))
    if p["glue_gap"] >= p["depth"]:
        raise ValueError(translate("VInlay", "The glue gap must be smaller than the pocket depth."))
    T = math.tan(math.radians(p["vbit_angle"]) / 2)
    D, g, s, tip = p["depth"], p["glue_gap"], p["surface_gap"], p["vbit_tip"]
    t = D - g
    off = t * T + p["fit_adjust"]
    h = t + s
    wD = tip + 2 * D * T
    wH = tip + 2 * h * T
    # smallest sensible corner radius: half the V-bit width at the surface (pocket or plug)
    r_min = math.ceil(max(wD, wH) / 2 / 0.05 - 1e-9) * 0.05
    r = max(p["corner_r"], r_min)
    stock_f = ((t * T + 0.05) + (tip + D * T - 0.05)) / 2
    stock_m = ((t * T + 0.05) + (tip + h * T - 0.05)) / 2
    # automatic stepover: ridge at most 70 % of the gap. The check allows 80 %,
    # so there is a reserve and pointed V-bits (small angle) give no borderline cases.
    so_f = (tip + 2 * T * 0.7 * g) / wD if g > 0 else tip / wD
    so_m = (tip + 2 * T * 0.7 * s) / wH if s > 0 else tip / wH
    so_auto = max(10, min(50, int(math.floor(100 * min(so_f, so_m)))))
    so_v = p["stepover_v"] if p["stepover_v"] > 0 else so_auto
    return dict(T=T, t=t, offset=off, h=h, wD=wD, wH=wH, corner_r=r, corner_r_min=r_min,
                corner_r_clamped=0 < p["corner_r"] < r_min, stock_f=stock_f, stock_m=stock_m,
                stepover_v=so_v, stepover_v_auto=so_auto,
                clear_r=p["clear_d"] / 2 if p["use_clear"] else 0.0,
                clear_r_m=side_params(p, "Stempel")["clear_d"] / 2 if p["use_clear"] else 0.0,
                ridge_f=(so_v / 100 * wD - tip) / (2 * T), ridge_m=(so_v / 100 * wH - tip) / (2 * T))


FIT_RESERVE = 0.02   # slightly tighter when correcting: a plug sitting too high is planed off anyway
FIT_STEP = 0.03      # step when the plug does not go in at all
GROOVE_DEPTH = 1.0   # test groove for measuring the tip
GROOVE_LEN = 40.0


def vbit_key(p):
    """Identifies the V-bit a measured tip belongs to: the library tool, or the stated values of a custom V-bit."""
    if p.get("vbit_id"):
        return "id:" + p["vbit_id"]
    return f"custom:{p['vbit_angle']:g}/{p['vbit_tip']:g}/{p['vbit_shank']:g}"


def measured_tip(p):
    """The measured tip if it belongs to the current V-bit, else 0."""
    m = p.get("vbit_tip_measured", 0) or 0
    owner = p.get("vbit_tip_measured_for", "")
    return m if m > 0 and (not owner or owner == vbit_key(p)) else 0.0


def effective(p):
    """The measured tip replaces the stated one (also the one from the tool library),
    but only for the V-bit it was measured with."""
    m = measured_tip(p)
    return dict(p, vbit_tip=m) if m > 0 else p


def fit_from_play(p, play):
    """Rim rests, plug has play (total, in mm): new fit adjustment.
    The resting plug has already used up the reserve min(s, g) x tan(angle/2)."""
    T = derive(p)["T"]
    return p["fit_adjust"] - (max(0.0, play) / 2 + min(p["surface_gap"], p["glue_gap"]) * T + FIT_RESERVE)


def fit_from_gap(p, gap):
    """Plug sits without play, gap rim - base board measured (mm): new fit adjustment.
    Every 0.1 mm of height error corresponds to 0.1 x tan(angle/2) per side."""
    T = derive(p)["T"]
    return p["fit_adjust"] + (max(0.0, gap) - p["surface_gap"]) * T


def tip_from_groove(p, width, depth=GROOVE_DEPTH):
    """Effective tip from the width of a groove of depth depth, measured at the top."""
    return max(0.0, width - 2 * depth * derive(p)["T"])


def board_problems(p, d):
    """Pocket or plug that do not fit into their boards (empty list = fine)."""
    out = []
    if p["make_female"] and p["depth"] >= p["female_board_thickness"] - 1e-9:
        out.append(translate("VInlay", "The pocket ({v:.1f} mm) is as deep as the base board or deeper: base board thicker than {v:.1f} mm.").format(v=p["depth"]))
    if p["make_male"] and d["h"] >= p["male_board_thickness"] - 1e-9:
        out.append(translate("VInlay", "The plug ({v:.1f} mm high) does not fit into the plug board: plug board thicker than {v:.1f} mm.").format(v=d["h"]))
    return out


def depth_notes(p, d):
    """Hints that do not stop the inlay: little depth reserve, V-bit cone too short."""
    out = []
    if p["depth"] < DEPTH_NOTE - 1e-9:
        out.append(translate("VInlay", "Pocket depth below {r:.0f} mm: little reserve if the machine is not exact. A plug that comes out only slightly too wide sits higher and may no longer fill the pocket after planing.").format(r=DEPTH_NOTE))
    if not p.get("vbit_id"):
        reach = (p["vbit_shank"] - p["vbit_tip"]) / 2 / d["T"]
        if reach < max(p["depth"], d["h"]) - 1e-6:
            out.append(translate("VInlay", "The cone of the V-bit is only {c:.2f} mm high (shank {s:.2f} mm), less than the cutting depth ({dep:.2f} mm): larger shank or less depth.").format(
                c=reach, s=p["vbit_shank"], dep=max(p["depth"], d["h"])))
    return out
