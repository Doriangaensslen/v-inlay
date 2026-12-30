# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
# ***************************************************************************
# *  core.py  -  V-carve inlay (plug inlay) for FreeCAD CAM
# *
# *  Creates an inlay object and two ordinary CAM jobs in the active document:
# *    "<Name> Pocket" (base board, female; internal key "Tasche")
# *    "<Name> Plug"   (mirrored plug, male; internal key "Stempel")
# *  Per job: clearing end mill (optional) and V-bit with the real tools.
# *  The V-bit path is set to the effective width with "Extra Offset".
# *
# *  Terms:
# *    pocket depth D, glue gap g, surface gap s
# *    insertion depth t = D - g, plug height h = t + s
# *    plug offset o = t * tan(angle/2) (+ fit adjustment)
# *  Origin: X/Y = centre of the logo, Z = top of the respective board.
# ***************************************************************************
import importlib
import json
import math
import os
import re
import shutil
import tempfile
import time
import traceback

import FreeCAD as App
import Part

try:
    import FreeCADGui as Gui
except ImportError:  # console without GUI
    Gui = None

import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .params import (DEFAULTS, DEPTH_NOTE, FIT_RESERVE, board_problems, depth_notes, FIT_STEP, GROOVE_DEPTH, GROOVE_LEN, PLUG_CLEAR_KEYS,  # noqa: F401
                     chipload, chipload_range, derive, effective, fit_from_gap, fit_from_play, measured_tip, side_params, vbit_key,
                     tip_from_groove)
from .pins import PIN_CLEAR, pin_offset, pin_positions, pin_gcode as _pin_gcode
from .svg import fill_geometry as _fill_geometry, read_svg

try:
    translate = App.Qt.translate
except AttributeError:  # outside FreeCAD (tests)
    def translate(context, text):
        return text


def QT_TRANSLATE_NOOP(context, text):
    """Marks texts for translation; FreeCAD translates them itself (properties, commands)."""
    return text


def kind_label(kind):
    """Display name of the internal job kind ("Tasche"/"Stempel" stay unchanged as keys, they are stored in documents)."""
    return {"Tasche": translate("VInlay", "Pocket"), "Stempel": translate("VInlay", "Plug")}.get(kind, kind)

PREF_PATH = "User parameter:BaseApp/Preferences/Mod/VInlay"
Q = 16  # circle resolution for shapely offsets

class _Progress:
    """Busy indicator in the status bar while an inlay is computed. Unlike Gui.updateGui() it does not
    process clicks and key presses, so the document cannot be changed in the middle of the computation."""

    def __init__(self, text):
        self.pi = None
        try:
            self.pi = App.Base.ProgressIndicator()
            self.pi.start(text, 0)
        except Exception as e:  # noqa: BLE001 - no progress bar (e.g. console): compute without it
            App.Console.PrintLog(f"[V-Inlay] no progress indicator: {e}\n")
            self.pi = None

    def next(self):
        if self.pi is not None:
            try:
                self.pi.next()
            except Exception as e:  # noqa: BLE001
                App.Console.PrintLog(f"[V-Inlay] progress indicator: {e}\n")
                self.pi = None

    def stop(self):
        if self.pi is not None:
            try:
                self.pi.stop()
            except Exception as e:  # noqa: BLE001
                App.Console.PrintLog(f"[V-Inlay] progress indicator: {e}\n")
            self.pi = None


_PROGRESS = None


def _log_ignored(what, e):
    """Failures of optional steps: only in the log file, the computation goes on."""
    App.Console.PrintLog(f"[V-Inlay] {what}: {e}\n")


def log(msg):
    App.Console.PrintMessage("[V-Inlay] " + msg + "\n")
    if _PROGRESS is not None:
        _PROGRESS.next()


def read_selection(sel=None):
    """Faces/closed outlines of FreeCAD objects (XY plane)."""
    if sel is None:
        sel = Gui.Selection.getSelection() if Gui else []
    if not sel:
        raise RuntimeError(translate("VInlay", "Nothing selected."))
    geoms = []
    for o in sel:
        sh = o.Shape
        faces = sh.Faces
        if faces:
            for f in faces:
                rings = [[(v.x, v.y) for v in w.discretize(Deflection=0.005)] for w in f.Wires]
                g = Polygon(rings[0]).buffer(0)
                for r in rings[1:]:
                    g = g.difference(Polygon(r).buffer(0))
                geoms.append(g)
        else:
            subs = [[(v.x, v.y) for v in w.discretize(Deflection=0.005)] for w in sh.Wires if w.isClosed()]
            g = _fill_geometry(subs, "evenodd")
            if g is not None:
                geoms.append(g)
    if not geoms:
        raise RuntimeError(translate("VInlay", "The selection contains no faces or closed outlines."))
    return unary_union(geoms), []


# =========================================================================
# Key values and geometry
# =========================================================================
def summary_text(p, d):
    return (translate("VInlay", "Insertion depth of the plug: {t:.2f} mm\n").format(t=d["t"]) +
            (translate("VInlay", "Plug larger per side by: {o:.3f} mm\n") if d["offset"] < 0 else
             translate("VInlay", "Plug smaller per side by: {o:.3f} mm\n")).format(o=abs(d["offset"])) +
            translate("VInlay", "Plug height (cutting depth plug): {h:.2f} mm\nV-bit width at the surface: base board {wd:.3f} mm, plug {wh:.3f} mm\nCorner radius: {r:.2f} mm\nV-bit stepover: {so:.0f} % (auto {sa} %), max. ridge {rg:.2f} mm").format(t=d['t'], o=d['offset'], h=d['h'], wd=d['wD'], wh=d['wH'], r=d['corner_r'], so=d['stepover_v'], sa=d['stepover_v_auto'], rg=max(d['ridge_f'], d['ridge_m'])))


def _open(g, r):
    return g.buffer(-r, quad_segs=Q).buffer(r, quad_segs=Q)


def _close(g, r):
    return g.buffer(r, quad_segs=Q).buffer(-r, quad_segs=Q)


def _split(region, stock, vd, R):
    if R <= 0:
        return None, region
    em = region.buffer(-stock, quad_segs=Q)
    reached = _open(em, R) if not em.is_empty else em
    un = region.difference(reached)
    v = region.intersection(un.buffer(max(1.0, 0.75 * vd), quad_segs=Q))
    return em, v


def build_regions(S, p, d):
    S = _open(_close(_open(S, d["corner_r"]), d["corner_r"]), d["corner_r"])
    M = affinity.scale(S, -1, 1, origin=(0, 0))
    I = M.buffer(-d["offset"], quad_segs=Q)
    x0, y0, x1, y1 = M.bounds
    m = p["male_margin"]
    rect = box(x0 - m, y0 - m, x1 + m, y1 + m)
    C = rect.difference(I)
    f_em, f_v = _split(S, d["stock_f"], d["wD"], d["clear_r"])
    # Plug: the outer edge of the saw zone is sawn off. The end mill clears there without
    # stock allowance up to the edge (pocket in the model larger by the allowance), the V-bit stays at the islands.
    stock_m, r_m = d["stock_m"], d.get("clear_r_m", d["clear_r"])
    if p["use_clear"] and r_m > 0:
        e = max(stock_m, 0.0)
        C_mill = box(x0 - m - e, y0 - m - e, x1 + m + e, y1 + m + e).difference(I)
        m_em, m_v = _split(C_mill, stock_m, d["wH"], r_m)
        band = r_m + stock_m + 0.5
        keep = rect.buffer(-band, join_style=2) if m - band >= stock_m + max(1.0, 0.75 * d["wH"]) + 1.0 else rect
        m_v = m_v.intersection(keep)
    else:
        C_mill = C
        m_em, m_v = _split(C, stock_m, d["wH"], r_m)
    return dict(female=S, female_em=f_em, female_v=f_v, islands=I, rect=rect,
                male=C_mill, male_em=m_em, male_v=m_v)



def _valid(g):
    """Valid polygonal geometry. Scaling a logo down can let nearly touching edges cross by rounding;
    such a geometry is repaired (valid geometries stay exactly as they are)."""
    if g.is_valid:
        return g
    from shapely.validation import make_valid
    v = make_valid(g)
    return unary_union([q for q in getattr(v, "geoms", [v]) if q.geom_type in ("Polygon", "MultiPolygon")])


def _robust(op, a, b):
    """Boolean operation of two shapely geometries; if GEOS fails on nearly touching edges, again
    with snap rounding to 1e-6 mm (the result is the same within that tolerance)."""
    try:
        return op(a, b)
    except shapely.errors.GEOSException:
        return op(a, b, grid_size=1e-6)


def detail_changes(S_raw, p, d=None, r=None):
    """What the corner radius (V-bit) destroys in the graphic, in mm, centred like the preview.
    Returns (cut away, filled) as lists of polygons. Only real losses count:
    parts that vanish or fall apart, holes that close up, shapes that join and large areas.
    Rounded corners (also pointed ones) belong to V-carving and do not count."""
    d = d or derive(p)
    r = d["corner_r"] if r is None else r
    x0, y0, x1, y1 = S_raw.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = _valid(affinity.scale(affinity.translate(S_raw, -(x0 + x1) / 2, -(y0 + y1) / 2), sc, sc, origin=(0, 0)))
    P = _open(_close(_open(S, r), r), r)
    big = 5 * r * r
    sp = [q for q in getattr(S, "geoms", [S]) if q.geom_type == "Polygon" and q.area > 0.01]
    pp = [q for q in getattr(P, "geoms", [P]) if q.geom_type == "Polygon" and q.area > 0.01]
    tp, ts = STRtree(pp), STRtree(sp)

    def n_parts(q):
        return sum(1 for i in tp.query(q) if pp[i].intersects(q) and _robust(shapely.intersection, pp[i], q).area > 0.01)
    broken = {i for i, q in enumerate(sp) if n_parts(q) != 1}       # vanished or fallen apart
    filled_holes = [h for h in (Polygon(ring) for q in sp for ring in q.interiors)
                    if h.area > 0.01 and _robust(shapely.difference, h, P).area < 0.01]

    def parts(g):
        return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 0.02]
    cut, fill = [], []
    for c in parts(_robust(shapely.difference, S, P)):
        if c.area > big or any(i in broken for i in ts.query(c) if sp[i].intersects(c)):
            cut.append(c)
    for f in parts(_robust(shapely.difference, P, S)):
        fb = f.buffer(0.01)
        touching = [i for i in ts.query(fb) if sp[i].intersects(fb)]
        if f.area > big or len(touching) >= 2 or any(f.intersects(h) for h in filled_holes):
            fill.append(f)
    return cut, fill


def detail_hints(S_raw, p, d=None):
    """How it would work without losing details: (required logo width in mm or None, largest V-bit angle or None,
    largest permissible corner radius or None).
    Both by bisection; takes a few seconds, so call it in the background."""
    d = d or derive(p)
    x0, y0, x1, y1 = S_raw.bounds
    w0 = p["width"] if p["width"] > 0 else (x1 - x0)

    def clean(width=w0, r=None):
        return not any(detail_changes(S_raw, dict(p, width=width), d, r))
    width = None
    lo, hi = 1.0, 1.0
    while hi < 8:
        hi *= 1.5
        if clean(w0 * hi):
            break
        lo = hi
    else:
        hi = None
    if hi is not None:
        for _ in range(6):
            mid = (lo + hi) / 2
            if clean(w0 * mid):
                hi = mid
            else:
                lo = mid
        width = w0 * hi
    angle = r_ok = None
    r_lo, r_hi = 0.02, d["corner_r"]
    if clean(r=r_lo):
        for _ in range(7):
            mid = (r_lo + r_hi) / 2
            if clean(r=mid):
                r_lo = mid
            else:
                r_hi = mid
        r_ok = r_lo
        T = (2 * r_lo - p["vbit_tip"]) / (2 * max(p["depth"], d["h"]))
        if T > 0:
            angle = 2 * math.degrees(math.atan(T))
    return width, angle, r_ok


# matched to the cycle times computed by FreeCAD (approach, retracts, ramps)
EST_FACTOR_CLEAR, EST_FACTOR_V = 1.4, 1.6


def estimate_times(S_raw, p):
    """Rough machining time in minutes, without computing toolpaths: area / stepover x levels / feed.
    Returns {True: {...}, False: {...}} for with / without end mill, each
    {'female': (min_endmill, min_vbit), 'male': (min_endmill, min_vbit)}."""
    x0, y0, x1, y1 = S_raw.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = _valid(affinity.scale(S_raw, sc, sc, origin=(0, 0)))
    res = {}
    for uc in (True, False):
        q = dict(p, use_clear=uc)
        d = derive(q)
        r = build_regions(S, q, d)
        out = {}
        for side, depth, w in (("female", q["depth"], d["wD"]), ("male", d["h"], d["wH"])):
            em, v = r[side + "_em"], r[side + "_v"]
            tc = 0.0
            if uc and em is not None and not em.is_empty:
                q = side_params(dict(p, use_clear=uc), side)
                reached = _open(em, q["clear_d"] / 2)
                step = max(0.05, q["clear_d"] * q["stepover_c"] / 100.0)
                layers = max(1, math.ceil(depth / max(0.05, q["stepdown_c"]) - 1e-9))
                tc = (reached.area / step + reached.length) * layers / max(1.0, q["feed_c"]) * EST_FACTOR_CLEAR
            stepv = max(0.02, d["stepover_v"] / 100.0 * w)
            layv = max(1, math.ceil(depth / max(0.05, q["stepdown_v"]) - 1e-9))
            tv = (v.area / stepv + v.length) * layv / max(1.0, q["feed_v"]) * EST_FACTOR_V if not v.is_empty else 0.0
            out[side] = (tc, tv)
        res[uc] = out
    return res


def _polys(g, min_area=0.05):
    if g is None or g.is_empty:
        return []
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > min_area]


def _faces(g, z):
    out = []
    for poly in _polys(g.simplify(0.01) if g is not None else g):
        rings = [poly.exterior.coords] + [r.coords for r in poly.interiors]
        wires = []
        for r in rings:
            pts = [App.Vector(x, y, z) for x, y in r]
            if (pts[0] - pts[-1]).Length > 1e-9:
                pts.append(pts[0])
            wires.append(Part.makePolygon(pts))
        out.append(Part.makeFace(wires, "Part::FaceMakerBullseye"))
    return out


# =========================================================================
# Measure and correct the fit
# =========================================================================
def make_groove_job(doc, p):
    """Test job: straight groove with the V-bit, GROOVE_DEPTH deep, for measuring the effective tip.
    Origin: front left corner of the offcut, Z0 = surface."""
    import Path.Main.Job as PJ
    p = dict(DEFAULTS, **{k: v for k, v in p.items() if k in DEFAULTS})
    d = derive(p)
    p = dict(p, machine=resolve_machine(p.get("machine", "")))
    L, W, H = GROOVE_LEN + 20.0, 20.0, 10.0
    box = doc.addObject("Part::Box", "VInlay_Testnut_Brett")
    box.Length, box.Width, box.Height = L, W, H
    box.Placement.Base = App.Vector(0, 0, -H)
    box.Label = translate("VInlay", "V-bit test groove board")
    doc.recompute()
    job = PJ.Create("Job", [box])
    job.Label = translate("VInlay", "V-bit test groove")
    if box.ViewObject:
        box.ViewObject.Visibility = False
    if p["post"]:
        job.PostProcessor = p["post"]
    if hasattr(job, "Machine"):
        job.Machine = p.get("machine", "")
    default = list(job.Tools.Group)
    ceh = (p["vbit_shank"] - p["vbit_tip"]) / 2 / d["T"]
    tool = _make_toolbit(doc, p["vbit_id"], "v-bit.fcstd",
                         dict(Diameter=p["vbit_shank"], CuttingEdgeAngle=p["vbit_angle"], TipDiameter=p["vbit_tip"],
                              CuttingEdgeHeight=ceh, ShankDiameter=p["vbit_shank"], Length=max(20.0, 2 * ceh + 10.0)),
                         translate("VInlay", "V-bit {a:g}° x {t:g} mm").format(a=p['vbit_angle'], t=p['vbit_tip']), " [Test]")
    tc = _tool_controller(doc, job, tool, 1, p["rpm_v"], p["feed_v"], p["plunge_v"])
    _apply_machine(tc, p, "v")
    for t in default:
        _remove_tc(doc, job, t)
    op = _new_custom(job, "VInlay_Testnut", tc)
    op.Label = translate("VInlay", "Test groove {d:g} mm deep").format(d=GROOVE_DEPTH)
    f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".")
    y, x0, x1 = W / 2, 10.0, 10.0 + GROOVE_LEN
    op.Gcode = ["G0 Z5", f"G0 X{f(x0)} Y{f(y)}", "G0 Z1", f"G1 Z{f(-GROOVE_DEPTH)} F{f(tc.VertFeed.Value)}",
                f"G1 X{f(x1)} F{f(tc.HorizFeed.Value)}", "G0 Z5"]
    doc.recompute()
    attach_gui(job)
    return job


def pin_problems(p, d):
    """Reasons why the positioning holes do not work like this (empty list = fine)."""
    if not p.get("pins"):
        return []
    r, a, c = p["pin_d"] / 2, pin_offset(p), PIN_CLEAR
    out = []
    amin = (r + c) / math.sqrt(2)
    if a < amin - 1e-9:
        out.append(translate("VInlay", "The positioning holes are too close to the logo: distance at least {v:.1f} mm.").format(v=amin))
    if p["make_male"] and a + r + c > p["male_margin"] + 1e-9:
        out.append(translate("VInlay", "The positioning holes do not fit into the saw zone of the plug board: saw zone at least {v:.1f} mm, or smaller holes / smaller distance.").format(
            v=(2 * (r + c) if p.get("pin_offset", 0) <= 0 else a + r + c)))
    if p["make_female"] and a + r + c > p["female_board_margin"] + 1e-9:
        out.append(translate("VInlay", "The positioning holes do not fit on the base board: margin at least {v:.1f} mm.").format(v=a + r + c))
    if p["make_female"] and p["pin_depth"] + c > p["female_board_thickness"] + 1e-9:
        out.append(translate("VInlay", "The positioning holes are too deep for the base board: at most {v:.1f} mm.").format(v=p["female_board_thickness"] - c))
    if p["make_male"] and d["h"] + p["pin_depth"] + c > p["male_board_thickness"] + 1e-9:
        out.append(translate("VInlay", "The positioning holes are too deep for the plug board: at most {v:.1f} mm.").format(v=p["male_board_thickness"] - d["h"] - c))
    if not p["use_clear"]:
        out.append(translate("VInlay", "The positioning holes are milled with the end mill for clearing: switch clearing on."))
    else:
        for kind, on in (("Tasche", p["make_female"]), ("Stempel", p["make_male"])):
            td = side_params(p, kind)["clear_d"]
            if on and p["pin_d"] < td - 1e-6:
                out.append(translate("VInlay", "The positioning holes ({h:g} mm) are smaller than the end mill of the {kind} job ({t:g} mm).").format(h=p["pin_d"], kind=kind_label(kind), t=td))
    return out


def _new_custom(job, name, tc):
    """Creates a custom operation (own G-code) without FreeCAD asking for the tool."""
    import Path.Op.Custom as OP
    others = [t for t in job.Tools.Group if t is not tc]
    for t in others:
        job.Tools.removeObject(t)
    try:
        op = OP.Create(name, parentJob=job)
    finally:
        for t in others:
            job.Tools.addObject(t)
    op.ToolController = tc
    if hasattr(op, "Source"):
        op.Source = "Text"
    if hasattr(op, "PostProcessOutput"):
        op.PostProcessOutput = True
    return op


def _board(region, outline, margin, thickness, depth):
    x0, y0, x1, y1 = outline.bounds
    sx, sy = x1 - x0 + 2 * margin, y1 - y0 + 2 * margin
    b = Part.makeBox(sx, sy, thickness, App.Vector((x0 + x1) / 2 - sx / 2, (y0 + y1) / 2 - sy / 2, -thickness))
    tools = [f.extrude(App.Vector(0, 0, depth + 1)) for f in _faces(region, -depth)]
    return b.cut(Part.makeCompound(tools)) if tools else b


# =========================================================================
# Tools
# =========================================================================
def library_tools(kind):
    """[(id, label, props)] of the tool library; kind = 'vbit' or 'endmill'."""
    out = []
    try:
        from Path.Tool.camassets import cam_assets
        for tb in cam_assets.fetch(asset_type="toolbit", store="local", depth=0):
            try:
                shape = tb.get_shape_name().lower()
            except Exception as e:  # noqa: BLE001 - entry without a readable shape: skip it, but say so in the log
                _log_ignored("tool library entry without shape", e)
                continue
            if kind == "vbit" and shape != "vbit":
                continue
            if kind == "endmill" and shape != "endmill":
                continue

            raw = {}
            try:
                dd = tb.to_dict()
                for sec in ("parameter", "attribute", "parameters", "attributes"):
                    raw.update(dd.get(sec) or {})
            except Exception as e:  # noqa: BLE001 - optional step, keep going
                _log_ignored("tool library entry", e)

            def val(k):
                try:
                    q = tb.get_property(k)
                    return float(q.Value) if hasattr(q, "Value") else float(q)
                except Exception as e:  # noqa: BLE001 - optional step, keep going
                    _log_ignored("tool property", e)
                # depending on the version, attributes such as Chipload/Flutes are only in the asset dictionary ("0.05 mm")
                m = re.match(r"\s*([-+]?[0-9]*[.,]?[0-9]+)", str(raw.get(k, "")))
                return float(m.group(1).replace(",", ".")) if m else None
            out.append((tb.get_id(), tb.label, dict(Diameter=val("Diameter"), CuttingEdgeAngle=val("CuttingEdgeAngle"),
                                                    TipDiameter=val("TipDiameter"), CuttingEdgeHeight=val("CuttingEdgeHeight"),
                                                    Flutes=val("Flutes"), Chipload=val("Chipload"))))
    except Exception as e:
        log(translate("VInlay", "Tool library not readable: {e}").format(e=e))
    return sorted(out, key=lambda t: t[1].lower())


def _make_toolbit(doc, lib_id, shape_file, props, label, lib_suffix=""):
    """Library tool (unchanged) or custom tool with props."""
    from Path.Tool.toolbit import ToolBit
    bit = None
    if lib_id:
        try:
            from Path.Tool.camassets import cam_assets
            a = cam_assets.get(f"toolbit://{lib_id}")
            bit = ToolBit.from_dict(a.to_dict())
            label = a.label + lib_suffix
            props = {}
        except Exception as e:
            log(translate("VInlay", "Tool {id} not found ({e}), using custom values.").format(id=lib_id, e=e))
    if bit is None:
        bit = ToolBit.from_shape_id(shape_file)
    t = bit.attach_to_doc(doc=doc)
    for k, v in props.items():
        if v is not None and hasattr(t, k):
            setattr(t, k, v)
    t.Label = label
    if t.ViewObject:
        t.ViewObject.Visibility = False
    return t


def _tool_controller(doc, job, tool, number, rpm, feed, plunge):
    import Path.Tool.Controller as TC
    tc = TC.Create("TC", tool=tool, toolNumber=number)
    tc.Label = "TC: " + tool.Label
    tc.SpindleSpeed = float(rpm)
    tc.HorizFeed = f"{feed} mm/min"
    tc.VertFeed = f"{plunge} mm/min"
    job.Tools.addObject(tc)
    return tc


def _remove_tc(doc, job, tc):
    tool = tc.Tool
    job.Tools.removeObject(tc)
    doc.removeObject(tc.Name)
    if tool:
        body = getattr(tool, "BitBody", None)
        doc.removeObject(tool.Name)
        if body:
            body.removeObjectsFromDocument()
            doc.removeObject(body.Name)






# =========================================================================
# Toolpath check
# =========================================================================
def _path_lines(op, zmax):
    lines = []
    x = y = z = 0.0
    for c in op.Path.Commands:
        P = c.Parameters
        nx, ny, nz = P.get("X", x), P.get("Y", y), P.get("Z", z)
        if c.Name in ("G1", "G01", "G2", "G02", "G3", "G03"):
            pts = [(x, y)]
            if c.Name in ("G2", "G02", "G3", "G03") and ("I" in P or "J" in P):
                cx, cy = x + P.get("I", 0), y + P.get("J", 0)
                r = math.hypot(x - cx, y - cy)
                a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                if c.Name in ("G2", "G02"):
                    if a1 >= a0:
                        a1 -= 2 * math.pi
                elif a1 <= a0:
                    a1 += 2 * math.pi
                n = max(2, int(abs(a1 - a0) * r / 0.1))
                pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
            else:
                pts.append((nx, ny))
            if max(z, nz) <= zmax + 1e-3:
                lines.append(pts)
        x, y, z = nx, ny, nz
    return lines


def _sweep(lines, r):
    geo = [LineString(l) for l in lines if len(set(l)) > 1]
    pts = [Point(l[0]) for l in lines if len(set(l)) <= 1]
    if not geo and not pts:
        return Polygon()
    return unary_union([MultiLineString(geo).buffer(r, quad_segs=8)] + [q.buffer(r) for q in pts])


def _placed(g, plc):
    """Moves/rotates a shapely geometry with the placement of the job model (origin)."""
    if plc is None:
        return g
    ax = plc.Rotation.Axis
    ang = math.degrees(plc.Rotation.Angle) * (1 if ax.z >= 0 else -1)
    if abs(ang) > 1e-9:
        g = affinity.rotate(g, ang, origin=(0, 0))
    return affinity.translate(g, plc.Base.x, plc.Base.y)


def check_job(kind, pairs, reg, p, d, plc=None):
    """Checks wall distances and ridges on the floor. Returns: text lines, number of problems."""
    T, tip = d["T"], p["vbit_tip"]
    reg = {k: (_placed(v, plc) if hasattr(v, "geom_type") else v) for k, v in reg.items()}
    zoff = plc.Base.z if plc is not None else 0.0
    if kind == "Grundholz":
        depth, vd, gap = p["depth"], d["wD"], p["glue_gap"]
        ref = reg["female"].boundary
        floor = reg["female"].buffer(-depth * T, quad_segs=Q)
    else:
        depth, vd, gap = d["h"], d["wH"], p["surface_gap"]
        ref = reg["islands"]
        floor = reg["rect"].buffer(-2.0).difference(reg["islands"].buffer(depth * T, quad_segs=Q))
    tol = 0.8 * gap if gap > 0 else 0.05
    out, cover, bad = [], [], 0
    for tc, op, is_v in pairs:
        lines = _path_lines(op, zoff - depth)
        all_pts = MultiPoint([pt for l in _path_lines(op, zoff - 1e-3) for pt in l])
        dist = all_pts.distance(ref) if not all_pts.is_empty else float("nan")
        r_c = d["clear_r"] if kind == "Grundholz" else d.get("clear_r_m", d["clear_r"])
        soll = vd / 2 if is_v else r_c + (d["stock_f"] if kind == "Grundholz" else d["stock_m"])
        if math.isnan(dist):
            continue
        ok = dist >= soll - 0.06
        bad += not ok
        flag = "OK" if ok else translate("VInlay", "TOO CLOSE")
        out.append(translate("VInlay", "  {op}: distance to contour {dist:.3f} mm (target {soll:.3f}) {flag}").format(op=op.Label, dist=dist, soll=soll, flag=flag))
        cover.append(_sweep(lines, (tip / 2 + tol * T) if is_v else r_c))
    miss = floor.difference(unary_union(cover))
    spots = [q for q in getattr(miss, "geoms", [miss]) if q.area > 0.05]
    if spots:
        bad += 1
        out.append(translate("VInlay", "  WARNING: {n} spot(s) on the floor with ridges > {tol:.2f} mm ({a:.1f} mm²), e.g. at X{x:.1f} Y{y:.1f}").format(n=len(spots), tol=tol, a=sum(q.area for q in spots), x=spots[0].centroid.x, y=spots[0].centroid.y))
    else:
        out.append(translate("VInlay", "  Floor: no ridge higher than {tol:.2f} mm").format(tol=tol))
    return out, bad




# =========================================================================
# Create, update and delete jobs
# =========================================================================
def _tool_dia(tc):
    q = tc.Tool.Diameter
    return float(q.Value) if hasattr(q, "Value") else float(q)


ROLE = "VInlayRole"
VZ = 0.01  # V-bit faces lie 0.01 mm below the floor (helper geometry only)


def _tag(obj, role):
    if ROLE not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", ROLE, "V-Inlay", QT_TRANSLATE_NOOP("App::Property", "Role in the V-Inlay (do not change)"))
        obj.setEditorMode(ROLE, 1)
    setattr(obj, ROLE, role)


def _role(obj):
    return getattr(obj, ROLE, "")


def _model_shape(board, v_region, depth):
    """One model per job: board with recess + V-bit faces (just below the floor)."""
    return Part.makeCompound([board] + _faces(v_region, -depth - VZ)), len(board.Faces)


def _face_sets(shape, nb, depth):
    floor = [f"Face{i + 1}" for i, f in enumerate(shape.Faces[:nb])
             if abs(f.BoundBox.ZMin + depth) < 1e-6 and abs(f.BoundBox.ZMax + depth) < 1e-6]
    vfaces = [f"Face{i + 1}" for i in range(nb, len(shape.Faces))]
    return floor, vfaces


def _new_pocket(job, name, tc):
    """Creates a PocketShape without FreeCAD asking for the tool."""
    import Path.Op.PocketShape as OP
    others = [t for t in job.Tools.Group if t is not tc]
    for t in others:
        job.Tools.removeObject(t)
    try:
        op = OP.Create(name, parentJob=job)
    finally:
        for t in others:
            job.Tools.addObject(t)
    op.ToolController = tc
    _zigzag_with_outline(op)
    return op


def _zigzag_with_outline(op):
    """Zigzag with a final outline pass. FreeCAD 1.1: pattern "ZigZagOffset".
    Newer versions (26.x): pattern "ZigZag" plus one finishing pass without allowance."""
    try:
        enums = op.getEnumerationsOfProperty("ClearingPattern") or []
    except Exception:
        enums = []
    if "ZigZagOffset" in enums:
        op.ClearingPattern = "ZigZagOffset"
        return
    op.ClearingPattern = "ZigZag"
    if hasattr(op, "FinishingPasses"):
        op.FinishingPasses = 1
    if hasattr(op, "FinishingOffset"):
        op.FinishingOffset = 0
    if hasattr(op, "FinishingOneStepDown"):
        op.FinishingOneStepDown = False


def _vbit_spec(p):
    return (p["vbit_id"], p["vbit_angle"], p["vbit_tip"], p["vbit_shank"])


def _clear_spec(p):
    return (p["clear_id"], p["clear_d"])


def _set_tool(doc, tc, tool, kind):
    old = tc.Tool
    tc.Tool = tool
    if old is not None and old is not tool:
        body = getattr(old, "BitBody", None)
        doc.removeObject(old.Name)
        if body:
            body.removeObjectsFromDocument()
            doc.removeObject(body.Name)


def _make_vtool(doc, p, d, kind):
    # Cone height; FreeCAD's shape puts the cutting edge that high once more above it. The total length
    # must hold both, otherwise the profile intersects itself (invalid revolution, e.g. at 15°).
    ceh = (p["vbit_shank"] - p["vbit_tip"]) / 2 / d["T"]
    t = _make_toolbit(doc, p["vbit_id"], "v-bit.fcstd",
                      dict(Diameter=p["vbit_shank"], CuttingEdgeAngle=p["vbit_angle"], TipDiameter=p["vbit_tip"],
                           CuttingEdgeHeight=ceh, ShankDiameter=p["vbit_shank"], Length=max(20.0, 2 * ceh + 10.0)),
                      translate("VInlay", "V-bit {a:g}° x {t:g} mm").format(a=p['vbit_angle'], t=p['vbit_tip']), f" [{kind_label(kind)}]")
    if not t.Label.endswith(f"[{kind_label(kind)}]"):
        t.Label += f" [{kind_label(kind)}]"
    return t


def _make_ctool(doc, p, kind):
    t = _make_toolbit(doc, p["clear_id"], "endmill.fcstd", dict(Diameter=p["clear_d"]),
                      translate("VInlay", "End mill {d:g} mm").format(d=p['clear_d']), f" [{kind_label(kind)}]")
    if not t.Label.endswith(f"[{kind_label(kind)}]"):
        t.Label += f" [{kind_label(kind)}]"
    return t


MACHINE_NOTES = []


def _ensure_tc(doc, job, role, kind, p, d, old, number):
    """Gets/creates the tool controller. Existing settings stay unless the dialog value has changed."""
    tcs = {_role(t): t for t in job.Tools.Group if _role(t)}
    tc = tcs.get(role)
    sfx = "v" if role == "vbit" else "c"
    spec_now = _vbit_spec(p) if role == "vbit" else _clear_spec(p)
    spec_old = (_vbit_spec(old) if role == "vbit" else _clear_spec(old)) if old else None
    if tc is None:
        tool = _make_vtool(doc, p, d, kind) if role == "vbit" else _make_ctool(doc, p, kind)
        tc = _tool_controller(doc, job, tool, number, p["rpm_" + sfx], p["feed_" + sfx], p["plunge_" + sfx])
        _tag(tc, role)
        MACHINE_NOTES.extend(_apply_machine(tc, p, sfx))
        return tc
    if spec_now != spec_old:
        _set_tool(doc, tc, _make_vtool(doc, p, d, kind) if role == "vbit" else _make_ctool(doc, p, kind), kind)
        tc.Label = "TC: " + tc.Tool.Label
    if old is None or p["rpm_" + sfx] != old["rpm_" + sfx]:
        tc.SpindleSpeed = float(p["rpm_" + sfx])
    if old is None or p["feed_" + sfx] != old["feed_" + sfx]:
        tc.HorizFeed = f"{p['feed_' + sfx]} mm/min"
    if old is None or p["plunge_" + sfx] != old["plunge_" + sfx]:
        tc.VertFeed = f"{p['plunge_' + sfx]} mm/min"
    MACHINE_NOTES.extend(_apply_machine(tc, p, sfx))
    return tc


def _set_depths(op, depth, stepdown, force):
    for prop in ("StartDepth", "FinalDepth", "StepDown"):
        op.setExpression(prop, None)
    op.StartDepth = 0
    op.FinalDepth = -depth
    if force:
        op.StepDown = stepdown


def attach_gui(job):
    """CAM display like jobs from the menu: double click opens job, operation and tool as usual."""
    if not Gui or job is None or not getattr(job, "ViewObject", None):
        return
    try:
        import Path.Main.Gui.Job as JG
        vo = job.ViewObject
        if vo.Proxy is None:
            vo.Proxy = JG.ViewProvider(vo)
            try:
                vo.addExtension("Gui::ViewProviderGroupExtensionPython")
            except Exception as e:  # noqa: BLE001 - optional step, keep going
                _log_ignored("job view extension", e)
            vo.Proxy.deleteOnReject = False
    except Exception as e:
        log(translate("VInlay", "Job display: {e}").format(e=e))
    try:
        import Path.Op.Gui.Base as OB
        import Path.Op.Gui.PocketShape as PS
        for op in job.Operations.Group:
            if op.ViewObject and op.ViewObject.Proxy is None:
                vis = op.ViewObject.Visibility
                res = PS.Command.res
                if _role(op) == "pins":
                    try:
                        import Path.Op.Gui.Custom as CU
                        res = CU.Command.res
                    except Exception as e:  # noqa: BLE001 - optional step, keep going
                        _log_ignored("custom operation icon", e)
                op.ViewObject.Proxy = OB.ViewProvider(op.ViewObject, res)
                op.ViewObject.Visibility = vis
            # Operations created by the add-on count as finished: cancelling the edit panel
            # must not delete them (otherwise FreeCAD deletes "new" operations on cancel).
            prx = getattr(op.ViewObject, "Proxy", None) if op.ViewObject else None
            if prx is not None and getattr(prx, "deleteOnReject", False):
                if hasattr(prx, "setDeleteObjectsOnReject"):
                    prx.setDeleteObjectsOnReject(False)
                else:
                    prx.deleteOnReject = False
    except Exception as e:
        log(translate("VInlay", "Operation display: {e}").format(e=e))
    try:
        import Path.Tool.Gui.Controller as TCG
        for tc in job.Tools.Group:
            if tc.ViewObject and tc.ViewObject.Proxy is None:
                tc.ViewObject.Proxy = TCG.ViewProvider(tc.ViewObject)
    except Exception as e:
        log(translate("VInlay", "Tool display: {e}").format(e=e))


def _set_origin(job, board, p, old, new_job):
    """Origin: Z0 = board surface (model lies below), X0/Y0 = board centre or front left corner.
    Only set for a new job or a changed setting, so that the user's own shifts are kept."""
    origin = p.get("origin", "center")
    if not (new_job or old is None or old.get("origin", "center") != origin):
        return
    clone, _src = _job_model(job)
    bb = board.BoundBox
    base = App.Vector(-bb.XMin, -bb.YMin, 0) if origin == "corner" else App.Vector(0, 0, 0)
    plc = clone.Placement
    plc.Base = base
    clone.Placement = plc
    # the stock does not follow the model by itself: its position is its own placement
    st = getattr(job, "Stock", None)
    if st is not None:
        sp = st.Placement
        sp.Base = App.Vector(bb.XMin + base.x, bb.YMin + base.y, bb.ZMin)
        st.Placement = sp


def _job_model(job):
    clone = job.Model.Group[0]
    src = (getattr(clone, "Objects", None) or [None])[0]
    return clone, src


def _build_job(doc, setup, geo_group, p, d, old, kind, board, v_region, depth, w_eff, stock, pins=()):
    p, old = side_params(p, kind), side_params(old, kind)
    """Creates or updates a job. Returns: (job, [(tc, op, is_v)])."""
    import Path.Main.Job as PJ
    name = setup.Label
    jobs = {getattr(j, ROLE, ""): j for j in setup.Jobs if j and j.Document}
    job = jobs.get("job_" + kind)
    shape, nb = _model_shape(board, v_region, depth)
    new_job = job is None
    if new_job:
        src = doc.addObject("Part::Feature", "VInlay_Modell")
        src.Label = translate("VInlay", "{name} {kind} model").format(name=name, kind=kind_label(kind))
        src.Shape = shape
        _tag(src, "model_" + kind)
        geo_group.addObject(src)
        if src.ViewObject:
            src.ViewObject.Visibility = False
        doc.recompute()
        # the name must start with "Job": that is how FreeCAD (simulator etc.) recognises a CAM job
        job = PJ.Create("Job", [src])
        _tag(job, "job_" + kind)
        doc.recompute()
        # stock = cut board, without allowance
        for ext in ("ExtXneg", "ExtXpos", "ExtYneg", "ExtYpos", "ExtZneg", "ExtZpos"):
            if hasattr(job.Stock, ext):
                setattr(job.Stock, ext, 0)
        job.SplitOutput = True
        job.OrderOutputBy = "Tool"
        if p["post"]:
            job.PostProcessor = p["post"]
        if hasattr(job, "Machine"):
            job.Machine = p.get("machine", "")
        default = list(job.Tools.Group)
    else:
        clone, src = _job_model(job)
        src.Shape = shape
        src.Label = translate("VInlay", "{name} {kind} model").format(name=name, kind=kind_label(kind))
        if old and p["post"] != old.get("post") and p["post"]:
            job.PostProcessor = p["post"]
        # only when the machine was changed in the dialog; a machine chosen in the job itself stays
        if hasattr(job, "Machine") and old is not None and \
                p.get("machine", "") != resolve_machine(old.get("machine", "")):
            job.Machine = p.get("machine", "")
        default = []
        doc.recompute()
    job.Label = f"{name} {kind_label(kind)}"
    clone, src = _job_model(job)
    floor, vfaces = _face_sets(src.Shape, nb, depth)

    tc_v = _ensure_tc(doc, job, "vbit", kind, p, d, None if new_job else old, 2)
    tc_c = _ensure_tc(doc, job, "clear", kind, p, d, None if new_job else old, 1) if p["use_clear"] else \
        {_role(t): t for t in job.Tools.Group}.get("clear")
    ops = {_role(o): o for o in job.Operations.Group if _role(o)}
    pairs = []
    od = derive(old) if old else None

    # Clearing
    op_c = ops.get("clear")
    if p["use_clear"] and floor:
        fresh = op_c is None
        if fresh:
            op_c = _new_pocket(job, "VInlay_Ausraeumen", tc_c)
            _tag(op_c, "clear")
        op_c.Active = True
        op_c.ToolController = tc_c
        op_c.Base = [(clone, floor)]
        op_c.ExtraOffset = stock
        if fresh or new_job or p["stepover_c"] != old["stepover_c"]:
            op_c.StepOver = max(1, int(round(p["stepover_c"])))
        _set_depths(op_c, depth, p["stepdown_c"], fresh or new_job or p["stepdown_c"] != old["stepdown_c"])
        op_c.Label = translate("VInlay", "{kind} clearing").format(kind=kind_label(kind))
        pairs.append((tc_c, op_c, False))
    elif op_c is not None:
        op_c.Active = False

    # V-bit
    op_v = ops.get("vbit")
    if vfaces:
        fresh = op_v is None
        if fresh:
            op_v = _new_pocket(job, "VInlay_VBit", tc_v)
            _tag(op_v, "vbit")
        op_v.Active = True
        op_v.ToolController = tc_v
        op_v.Base = [(clone, vfaces)]
        dv = _tool_dia(tc_v)
        op_v.ExtraOffset = w_eff / 2 - dv / 2
        # stepover: computed from the gaps and the V-bit, in % of the real tool diameter
        so_new = d["stepover_v"] / 100.0 * w_eff / dv * 100.0
        # FreeCAD takes whole percent: round down, so that the ridge never becomes larger than computed
        so_int = max(1, int(math.floor(so_new + 1e-6)))
        if fresh or new_job or od is None or abs(od["stepover_v"] - d["stepover_v"]) > 1e-9 \
                or _vbit_spec(p) != _vbit_spec(old) or op_v.StepOver > so_int:
            op_v.StepOver = so_int
        _set_depths(op_v, depth, p["stepdown_v"], fresh or new_job or p["stepdown_v"] != old["stepdown_v"])
        op_v.Label = translate("VInlay", "{kind} V-bit walls and rest").format(kind=kind_label(kind))
        pairs.append((tc_v, op_v, True))
    elif op_v is not None:
        op_v.Active = False

    # Positioning holes (with the clearing end mill, after clearing)
    op_p = ops.get("pins")
    if pins and tc_c is not None:
        if op_p is None:
            op_p = _new_custom(job, "VInlay_Positionsloecher", tc_c)
            _tag(op_p, "pins")
        op_p.Active = True
        op_p.ToolController = tc_c
        op_p.Label = translate("VInlay", "{kind} positioning holes").format(kind=kind_label(kind))
    elif op_p is not None:
        op_p.Active = False
        op_p = None
    # order: clearing, positioning holes (same cutter, no extra tool change), V-bit
    rank = {"clear": 0, "pins": 1, "vbit": 2}
    grp = list(job.Operations.Group)
    want = sorted(grp, key=lambda o: rank.get(_role(o), 3))
    if want != grp:
        job.Operations.Group = want

    for t in default:
        _remove_tc(doc, job, t)
    if new_job:
        for o in job.Model.Group:
            if o.ViewObject:
                o.ViewObject.Visibility = (kind == "Tasche")
    if job not in setup.Group:
        setup.addObject(job)
    _set_origin(job, board, p, old, new_job)
    if op_p is not None:
        # coordinates with the origin of the model; plug: from the board surface (above it is already milled away)
        plc = clone.Placement
        pts = [(v.x, v.y) for v in (plc.multVec(App.Vector(x, y, 0)) for x, y in pins)]
        z0 = plc.Base.z
        bottom = z0 - p["pin_depth"] - (0.0 if kind == "Tasche" else d["h"])
        op_p.Gcode = _pin_gcode(pts, z0, bottom, p["pin_d"], _tool_dia(tc_c), tc_c.HorizFeed.Value,
                                tc_c.VertFeed.Value, z0 + 5.0)
        pairs.append((tc_c, op_p, None))
    attach_gui(job)
    return job, pairs


def available_machines():
    """Names of the machines set up in FreeCAD (FreeCAD 26.x and later), otherwise an empty list."""
    try:
        from Machine.models.machine import MachineFactory
        return list(MachineFactory.list_configurations())
    except Exception:
        return []


def resolve_machine(name):
    if name == "auto":
        ms = available_machines()
        return ms[0] if ms else ""
    return name or ""


def get_machine(name):
    if not name:
        return None
    try:
        from Machine.models.machine import MachineFactory
        return MachineFactory.get_machine(name)
    except Exception:
        return None


def machine_limits(name):
    """(max. rapid XY, max. rapid Z) in mm/min from the machine, or None."""
    m = get_machine(name)
    if m is None:
        return None
    ax = m.linear_axes
    try:
        return min(ax["X"].max_velocity, ax["Y"].max_velocity), ax["Z"].max_velocity
    except Exception:
        return None


def _apply_machine(tc, p, sfx):
    """Rapid speeds of the tool controller from the machine; limit feeds to the axis limits.
    Returns: list of notes."""
    lim = machine_limits(p.get("machine"))
    if lim is None or not hasattr(tc, "HorizRapid"):
        return []
    xy, z = lim
    tc.HorizRapid = f"{xy} mm/min"
    tc.VertRapid = f"{z} mm/min"
    out = []
    if p["feed_" + sfx] > xy:
        tc.HorizFeed = f"{xy} mm/min"
        out.append(translate("VInlay", "{tc}: feed rate {f:.0f} mm/min is above the machine limit, limited to {m:.0f} mm/min.").format(tc=tc.Label, f=p["feed_" + sfx], m=xy))
    if p["plunge_" + sfx] > z:
        tc.VertFeed = f"{z} mm/min"
        out.append(translate("VInlay", "{tc}: plunge rate {f:.0f} mm/min is above the Z limit of the machine, limited to {m:.0f} mm/min.").format(tc=tc.Label, f=p["plunge_" + sfx], m=z))
    return out


def available_posts():
    import Path
    d = os.path.join(os.path.dirname(Path.__file__), "Post", "scripts")
    return sorted(f[:-8] for f in os.listdir(d) if f.endswith("_post.py") and not f.startswith("refactored"))


def delete_job(doc, job):
    """Removes a CAM job with operations, tools, model copies and stock."""
    if job is None or job.Document is None:
        return
    tools = [tc.Tool for tc in job.Tools.Group if getattr(tc, "Tool", None)]
    bodies = [getattr(t, "BitBody", None) for t in tools]
    try:
        job.Proxy.onDelete(job, ())
    except Exception as e:
        log(translate("VInlay", "Job cleanup: {e}").format(e=e))
    for o in [job] + tools:
        try:
            if o.Document:
                doc.removeObject(o.Name)
        except Exception as e:  # noqa: BLE001 - optional step, keep going
            _log_ignored("remove job object", e)
    for b in bodies:
        try:
            if b and b.Document:
                b.removeObjectsFromDocument()
                doc.removeObject(b.Name)
        except Exception as e:  # noqa: BLE001 - optional step, keep going
            _log_ignored("remove tool body", e)


def _export_machine(job, pairs, outdir, prefix):
    """New flow from FreeCAD 26.x: post processor from the machine, one section per tool."""
    from Path.Post.Processor import PostProcessorFactory
    m = get_machine(job.Machine)
    post = (m.postprocessor_file_name if m else "") or "generic"
    pp = PostProcessorFactory.get_post_processor(job, post)
    data = pp.export2() or []
    try:
        ext = pp.get_file_extension() or "nc"
    except Exception:
        ext = "nc"
    files = []
    for i, (sec, gcode) in enumerate(data):
        labels = [op.Label for _tc, op, _ in pairs if f"({op.Label})" in gcode]
        label = "-".join(labels) if labels else (sec or str(i + 1))
        fn = os.path.join(outdir, f"{prefix}{label}.{ext}".replace(" ", "_"))
        if fn in files:
            fn = fn[:-len(ext) - 1] + f"_{i + 1}.{ext}"
        with open(fn, "w", encoding="utf-8") as f:
            f.write(gcode)
        files.append(fn)
    return files


def export_gcode(pairs, outdir, prefix, post, job=None):
    if job is not None and getattr(job, "Machine", ""):
        return _export_machine(job, pairs, outdir, prefix)
    mod = importlib.import_module(f"Path.Post.scripts.{post}_post")
    files = []
    for tc, op, _ in pairs:
        tc.recompute()
        fn = os.path.join(outdir, f"{prefix}{op.Label}.nc".replace(" ", "_"))
        try:
            mod.export([tc, op], fn, "--no-show-editor")
        except Exception:
            mod.export([tc, op], fn, "")
        files.append(fn)
    return files


def prepare_export(to_export, outdir, prefix, post, check_bad=()):
    """Writes the G-code into a temporary folder first. Returns what finish_export needs, with the
    jobs whose check found problems and the files in outdir that would be replaced."""
    tmp = tempfile.mkdtemp(prefix="vinlay_")
    written = []
    try:
        for job, pairs in to_export:
            written += export_gcode(pairs, tmp, prefix, post, job)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)    # no temporary folder left behind
        raise
    existing = [os.path.join(outdir, os.path.basename(f)) for f in written
                if os.path.exists(os.path.join(outdir, os.path.basename(f)))]
    return dict(tmp=tmp, files=written, outdir=outdir, check_bad=list(check_bad), existing=existing)


def finish_export(pending):
    """Moves the prepared G-code files into the output folder (replacing files of the same name).
    The temporary folder is removed also when copying fails."""
    try:
        os.makedirs(pending["outdir"], exist_ok=True)
        out = []
        for f in pending["files"]:
            dst = os.path.join(pending["outdir"], os.path.basename(f))
            shutil.copyfile(f, dst)
            out.append(dst)
        return out
    finally:
        discard_export(pending)


def discard_export(pending):
    """Deletes the prepared G-code files without writing them."""
    shutil.rmtree(pending["tmp"], ignore_errors=True)


class VInlaySetup:
    """Parametric inlay object: holds the two CAM jobs and stores all settings."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup_properties(obj)

    def setup_properties(self, obj):
        def add(t, n, doc, ro=True):
            if n not in obj.PropertiesList:
                obj.addProperty(t, n, "V-Inlay", doc)
                if ro:
                    obj.setEditorMode(n, 1)
        add("App::PropertyString", "Parameters", QT_TRANSLATE_NOOP("App::Property", "All settings (JSON)"))
        obj.setEditorMode("Parameters", 2)
        add("App::PropertyLinkList", "Jobs", QT_TRANSLATE_NOOP("App::Property", "CAM jobs (pocket, plug)"))
        add("App::PropertyLink", "GeometryGroup", QT_TRANSLATE_NOOP("App::Property", "Source geometry of the jobs"))
        add("App::PropertyLinkList", "SourceObjects", QT_TRANSLATE_NOOP("App::Property", "Source (if selection)"))
        add("App::PropertyString", "Source", QT_TRANSLATE_NOOP("App::Property", "Source"))
        add("App::PropertyString", "Size", QT_TRANSLATE_NOOP("App::Property", "Size of the logo"))
        add("App::PropertyLength", "PocketDepth", QT_TRANSLATE_NOOP("App::Property", "Pocket depth"))
        add("App::PropertyLength", "GlueGap", QT_TRANSLATE_NOOP("App::Property", "Glue gap"))
        add("App::PropertyLength", "SurfaceGap", QT_TRANSLATE_NOOP("App::Property", "Surface gap"))
        add("App::PropertyDistance", "FitAdjust", QT_TRANSLATE_NOOP("App::Property", "Fit adjustment (negative = tighter)"))
        add("App::PropertyLength", "InsertDepth", QT_TRANSLATE_NOOP("App::Property", "Insertion depth of the plug"))
        add("App::PropertyLength", "PlugHeight", QT_TRANSLATE_NOOP("App::Property", "Plug height"))
        add("App::PropertyDistance", "PlugOffset", QT_TRANSLATE_NOOP("App::Property", "Plug smaller per side (negative = larger)"))
        add("App::PropertyString", "VBit", "V-Bit")
        add("App::PropertyString", "ClearingTool", QT_TRANSLATE_NOOP("App::Property", "Clearing tool"))
        add("App::PropertyStringList", "Report", QT_TRANSLATE_NOOP("App::Property", "Result of the check"))
        add("App::PropertyFileIncluded", "SvgFile",
            QT_TRANSLATE_NOOP("App::Property", "Copy of the SVG file, used when the original file is missing"))

    def onDocumentRestored(self, obj):
        # 0.2.x stored FitAdjust and PlugOffset as lengths, which cannot be negative
        for n in ("FitAdjust", "PlugOffset"):
            if n in obj.PropertiesList and obj.getTypeIdOfProperty(n) == "App::PropertyLength":
                obj.removeProperty(n)
        self.setup_properties(obj)
        try:
            p = effective(get_params(obj))
            obj.FitAdjust = p["fit_adjust"]
            obj.PlugOffset = derive(p)["offset"]
        except (ValueError, KeyError, TypeError) as e:
            App.Console.PrintLog(f"[V-Inlay] {obj.Label}: {e}\n")

    def execute(self, obj):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def params_damaged(obj):
    """True if the stored settings of the inlay object cannot be read."""
    try:
        v = json.loads(obj.Parameters or "{}")
        return not isinstance(v, dict)
    except ValueError:
        return True


def get_params(obj):
    """Stored settings; defaults (with a warning in the report view) if they cannot be read."""
    if params_damaged(obj):
        App.Console.PrintWarning(translate("VInlay", "V-Inlay: the stored settings of \"{name}\" cannot be read, the defaults are used.").format(name=obj.Label) + "\n")
        return dict(DEFAULTS)
    return dict(DEFAULTS, **json.loads(obj.Parameters or "{}"))


def find_setups(doc):
    return [o for o in doc.Objects if hasattr(o, "Proxy") and isinstance(getattr(o, "Proxy", None), VInlaySetup)]


def create_or_update(p, setup=None, doc=None):
    """Creates the inlay object with two CAM jobs or updates them (the user's settings in the jobs stay).
    If "export" is set, the G-code is only written if the check finds nothing and no file is
    replaced; otherwise it waits in res["export_pending"] (finish_export / discard_export)."""
    global _PROGRESS
    _PROGRESS = _Progress(translate("VInlay", "V-Inlay: computing ..."))
    try:
        return _create_or_update(p, setup, doc)
    finally:
        _PROGRESS.stop()
        _PROGRESS = None


def _create_or_update(p, setup, doc):
    t0 = time.time()
    only_male = bool(p.get("_only_male"))
    p_in = dict(DEFAULTS, **{k: v for k, v in p.items() if k in DEFAULTS})
    p = effective(p_in)
    d = derive(p)
    old = get_params(setup) if setup is not None and setup.Parameters else None
    # compare with the effective previous values (measured V-bit tip), as the new ones are effective too;
    # otherwise every update after measuring the tip would create new tools and reset the stepover
    old_e = effective(old) if old else None
    if only_male:
        # only allowed if nothing changes on the base board
        plug_only = {"fit_adjust", "surface_gap", "male_board_margin", "male_board_thickness",
                     "export", "outdir", "prefix", "check", "name"}
        if not old_e or any(p[k] != old_e.get(k) for k in DEFAULTS if k not in plug_only):
            only_male = False
    doc = doc or (setup.Document if setup else App.ActiveDocument) or App.newDocument("VInlay")
    warn = []
    src_objs = []
    if p["source"] == "selection":
        src_objs = list(setup.SourceObjects) if (setup and setup.SourceObjects) else (Gui.Selection.getSelection() if Gui else [])
        src_objs = [o for o in src_objs if o.Document is doc and not _role(o) and not isinstance(getattr(o, "Proxy", None), VInlaySetup)]
        S, w = read_selection(src_objs)
        src_txt = translate("VInlay", "Selection: ") + ", ".join(o.Label for o in src_objs)
    else:
        svg_file = p["svg_path"]
        if not svg_file or not os.path.isfile(svg_file):
            emb = getattr(setup, "SvgFile", "") if setup is not None else ""
            if emb and os.path.isfile(emb):
                svg_file = emb
                warn.append(translate("VInlay", "SVG file not found ({f}); the copy stored in the document was used.").format(f=p["svg_path"]))
            else:
                raise RuntimeError(translate("VInlay", "SVG file not found: ") + str(p["svg_path"]))
        S, w = read_svg(svg_file)
        src_txt = p["svg_path"]
    warn += w
    x0, y0, x1, y1 = S.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = _valid(affinity.scale(affinity.translate(S, -(x0 + x1) / 2, -(y0 + y1) / 2), sc, sc, origin=(0, 0)))
    x0, y0, x1, y1 = S.bounds
    log(f"Logo {x1 - x0:.1f} x {y1 - y0:.1f} mm")
    if p["vbit_id"]:
        lib = {i: pr for i, _, pr in library_tools("vbit")}
        ceh = (lib.get(p["vbit_id"]) or {}).get("CuttingEdgeHeight")
        if ceh and ceh < max(p["depth"], d["h"]) - 1e-6:
            warn.append(translate("VInlay", "The cutting edge height of the V-bit ({ceh:.2f} mm) is smaller than the cutting depth ({dep:.2f} mm).").format(ceh=ceh, dep=max(p['depth'], d['h'])))
    warn += depth_notes(p, d)
    probs = board_problems(p, d) + pin_problems(p, d)
    if probs:
        raise ValueError("\n".join(probs))
    pins = pin_positions(p, S.bounds) if p["pins"] else []
    reg = build_regions(S, p, d)
    cut, fill = detail_changes(S, p, d)
    if cut:
        warn.append(translate("VInlay", "{n} spot(s) of the graphic are too fine for the V-bit and are cut away ({a:.1f} mm²).").format(n=len(cut), a=sum(q.area for q in cut)))
    if fill:
        warn.append(translate("VInlay", "{n} gap(s) in the graphic are narrower than the V-bit and are filled ({a:.1f} mm²).").format(n=len(fill), a=sum(q.area for q in fill)))

    if setup is None:
        setup = doc.addObject("App::DocumentObjectGroupPython", "VInlay")
        VInlaySetup(setup)
        if Gui and setup.ViewObject:
            try:
                from . import gui as _gui
                _gui.ViewProviderVInlay(setup.ViewObject)
            except Exception as e:
                log(f"ViewProvider: {e}")
    setup.Label = p["name"] or "Inlay"
    if p["source"] == "svg" and svg_file != getattr(setup, "SvgFile", None):
        setup.SvgFile = svg_file    # keep a copy in the document
    geo = setup.GeometryGroup
    if geo is None or geo.Document is None:
        geo = doc.addObject("App::DocumentObjectGroup", "VInlay_Geometrie")
        setup.addObject(geo)
        setup.GeometryGroup = geo
    geo.Label = translate("VInlay", "{name} source geometry").format(name=setup.Label)

    jobs, report, files = [], [], []
    to_export, check_bad = [], []
    MACHINE_NOTES.clear()
    p = dict(p, machine=resolve_machine(p.get("machine", "")))
    wanted = []
    if p["make_female"]:
        wanted.append(("Tasche", _board(reg["female"], reg["female"], p["female_board_margin"],
                                        p["female_board_thickness"], p["depth"]),
                       reg["female_v"], p["depth"], d["wD"], d["stock_f"], pins))
    if p["make_male"]:
        wanted.append(("Stempel", _board(reg["male"], reg["rect"], p["male_board_margin"],
                                         p["male_board_thickness"], d["h"]),
                       reg["male_v"], d["h"], d["wH"], d["stock_m"], [(-x, y) for x, y in pins]))
    # remove jobs that are no longer wanted
    kinds = {w[0] for w in wanted}
    for j in list(setup.Jobs):
        if j and j.Document and getattr(j, ROLE, "")[4:] not in kinds:
            clone, src = _job_model(j)
            delete_job(doc, j)
            if src is not None and src.Document:
                doc.removeObject(src.Name)
    existing = {getattr(j, ROLE, ""): j for j in setup.Jobs if j and j.Document}
    for kind, board, vreg, depth, w_eff, stock, pk in wanted:
        if only_male and kind == "Tasche" and existing.get("job_Tasche") is not None:
            jobs.append((kind, existing["job_Tasche"], None))
            continue
        log(f"{kind_label(kind)}: Job ...")
        job, pairs = _build_job(doc, setup, geo, p, d, old_e, kind, board, vreg, depth, w_eff, stock, pk)
        jobs.append((kind, job, pairs))
    setup.Jobs = [j for _, j, _ in jobs]
    for kind, job, pairs in jobs:
        if pairs is None:
            report.append(translate("VInlay", "{job}: unchanged (only the plug was recomputed)").format(job=job.Label))
            continue
        for tc, op, _ in list(pairs):
            log(translate("VInlay", "Computing {op} ...").format(op=op.Label))
            op.recompute()
            if not any(c.Name in ("G1", "G2", "G3") for c in op.Path.Commands):
                op.Active = False
                pairs.remove((tc, op, _))
                report.append(translate("VInlay", "{op}: no toolpaths - the cutter fits nowhere, operation deactivated").format(op=op.Label))
            else:
                report.append(f"{op.Label}: {op.CycleTime}")
        clone, _src = _job_model(job)
        plc = clone.Placement
        if p["check"]:
            log(translate("VInlay", "Checking {job} ...").format(job=job.Label))
            lines, bad = check_job("Grundholz" if kind == "Tasche" else "Stempel",
                                   [q for q in pairs if _role(q[1]) != "pins"], reg, p, d, plc)
            report += [f"{job.Label}:"] + lines
            if bad:
                check_bad.append(job.Label)
        if p["export"]:
            to_export.append((job, pairs))
    pending = None
    if to_export:
        svg_dir = os.path.dirname(p["svg_path"]) if p["source"] == "svg" else ""
        outdir = p["outdir"] or (svg_dir if svg_dir and os.path.isdir(svg_dir) else
                                 (os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~")))
        prefix = p["prefix"] or (re.sub(r"\W+", "_", setup.Label) + "_")
        try:
            pending = prepare_export(to_export, outdir, prefix, p["post"], check_bad)
            if not pending["check_bad"] and not pending["existing"]:
                files = finish_export(pending)
                pending = None
        except Exception as e:
            # post processor or copying failed (folder read-only, full, gone): keep the finished jobs, report it
            App.Console.PrintError(traceback.format_exc())
            warn.append(translate("VInlay", "G-code could not be written: {e}. The jobs are kept; create the G-code with Post Process.").format(e=e))
            pending = None

    # store the stated tip; the measured one is kept separately (vbit_tip_measured)
    setup.Parameters = json.dumps({k: (p_in[k] if k == "vbit_tip" else p[k]) for k in DEFAULTS})
    setup.SourceObjects = src_objs
    setup.Source = src_txt
    setup.Size = f"{x1 - x0:.1f} x {y1 - y0:.1f} mm"
    setup.PocketDepth = p["depth"]
    setup.GlueGap = p["glue_gap"]
    setup.SurfaceGap = p["surface_gap"]
    setup.FitAdjust = p["fit_adjust"]
    setup.InsertDepth = d["t"]
    setup.PlugHeight = d["h"]
    setup.PlugOffset = d["offset"]
    setup.VBit = translate("VInlay", "{a:g}°, tip {t:g} mm").format(a=p['vbit_angle'], t=p['vbit_tip']) + (f" ({p['vbit_id']})" if p["vbit_id"] else "")
    if not p["use_clear"]:
        setup.ClearingTool = translate("VInlay", "none")
    elif p["clear_same"]:
        setup.ClearingTool = f"{p['clear_d']:g} mm"
    else:
        setup.ClearingTool = translate("VInlay", "Pocket {a:g} mm, plug {b:g} mm").format(a=p["clear_d"], b=p["clear_d_m"])
    warn += MACHINE_NOTES
    setup.Report = report + ([translate("VInlay", "Notes:")] + warn if warn else [])
    doc.recompute()
    if any("Touched" in o.State for o in doc.Objects):
        doc.recompute()      # tool shapes that were only regenerated after the operations
    if Gui:
        Gui.SendMsgToActiveView("ViewFit")
    res = dict(setup=setup, jobs=[j for _, j, _ in jobs], report=report, warnings=warn, files=files,
               export_pending=pending, derived=d, seconds=time.time() - t0, size=(x1 - x0, y1 - y0))
    log(translate("VInlay", "Done in {s:.0f} s").format(s=res['seconds']))
    return res
