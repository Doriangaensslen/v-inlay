# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
# ***************************************************************************
# *  VInlayCore.py  -  V-Carve-Inlay (Stempel-Intarsie) fuer FreeCAD 1.1 CAM
# *
# *  Legt im aktuellen Dokument ein Inlay-Objekt und zwei normale CAM-Jobs an:
# *    "<Name> Tasche"  (Grundholz, weiblich)
# *    "<Name> Stempel" (gespiegelter Stempel, maennlich)
# *  Je Job: Ausraeumfraeser (optional) und V-Bit mit den echten Werkzeugen.
# *  Die V-Bit-Bahn wird ueber "Extra Offset" auf die wirksame Breite gesetzt.
# *
# *  Begriffe:
# *    Taschentiefe D, Leimspalt g (glue gap), Oberflaechenspalt s (surface gap)
# *    Eintauchtiefe t = D - g, Stempelhoehe h = t + s
# *    Stempel-Offset o = t * tan(Winkel/2) (+ Passungskorrektur)
# *  Nullpunkt: X/Y = Mitte des Logos, Z = Oberseite des jeweiligen Holzes.
# ***************************************************************************
__version__ = "2.0"

import importlib
import json
import math
import os
import re
import time
import xml.etree.ElementTree as ET

import FreeCAD as App
import Part

try:
    import FreeCADGui as Gui
except ImportError:  # Konsole ohne GUI
    Gui = None

from shapely import affinity
from shapely.geometry import LineString, MultiLineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

try:
    translate = App.Qt.translate
except AttributeError:  # ausserhalb von FreeCAD (Tests)
    def translate(context, text):
        return text


def QT_TRANSLATE_NOOP(context, text):
    """Markiert Texte fuer die Uebersetzung; FreeCAD uebersetzt sie selbst (Eigenschaften, Befehle)."""
    return text


def kind_label(kind):
    """Anzeigename fuer die interne Job-Art ("Tasche"/"Stempel" bleiben als Schluessel unveraendert)."""
    return {"Tasche": translate("VInlay", "Pocket"), "Stempel": translate("VInlay", "Plug")}.get(kind, kind)

PREF_PATH = "User parameter:BaseApp/Preferences/Mod/VInlay"
Q = 16  # Kreisaufloesung fuer shapely-Offsets

DEFAULTS = dict(
    source="svg",              # "svg" oder "selection"
    svg_path="",
    width=0.0,                 # 0 = Originalgroesse
    origin="center",           # Nullpunkt X/Y: "center" = Brettmitte, "corner" = Ecke vorne links; Z0 = Brettoberflaeche
    depth=2.0,                 # Taschentiefe D
    glue_gap=0.5,              # Leimspalt g
    surface_gap=0.5,           # Oberflaechenspalt s
    fit_adjust=0.0,            # + = Stempel kleiner (lockerer)
    corner_r=0.0,              # 0 = automatisch
    male_margin=15.0,          # Ausraeumrand um das Logo am Stempel
    female_board_margin=30.0,  # nur fuer Modell/Rohteil
    male_board_margin=30.0,
    female_board_thickness=20.0,
    male_board_thickness=8.0,
    vbit_id="",                # "" = eigener V-Bit
    vbit_angle=30.0,
    vbit_tip=0.3,
    vbit_tip_measured=0.0,     # wirksame Spitze aus der Testnut; ersetzt vbit_tip in der Rechnung, 0 = nicht gemessen
    vbit_shank=3.175,          # Schaftdurchmesser des eigenen V-Bits
    rpm_v=18000, feed_v=800.0, plunge_v=150.0, stepdown_v=1.0, stepover_v=0.0,  # 0 = auto
    use_clear=True,
    clear_id="",               # "" = eigener Schaftfraeser
    clear_d=4.0,
    rpm_c=18000, feed_c=1500.0, plunge_c=250.0, stepdown_c=2.0, stepover_c=60.0,
    clear_same=True,           # gleicher Ausraeumfraeser fuer Tasche und Stempel
    clear_id_m="",             # eigener Ausraeumfraeser fuer den Stempel (wenn clear_same=False)
    clear_d_m=6.0,
    rpm_cm=18000, feed_cm=2000.0, plunge_cm=300.0, stepdown_cm=2.0, stepover_cm=60.0,
    flutes_v=1, flutes_c=2, flutes_cm=2,   # Schneidenzahl eigener Werkzeuge (fuer den Zahnvorschub)
    name="Inlay",
    export=False,              # G-Code gleich schreiben
    outdir="",
    prefix="",
    post="grbl",
    machine="auto",            # Maschine aus FreeCAD (ab 26.x); "auto" = erste vorhandene, "" = keine (Postprozessor)
    make_female=True,
    make_male=True,
    check=True,
    pins=False,                # zwei Positionsloecher zum Ausrichten beim Verleimen
    pin_layout="fl_br",        # diagonal: "fl_br" = vorne links + hinten rechts, "fr_bl" = vorne rechts + hinten links
    pin_d=6.0,                 # Lochdurchmesser
    pin_depth=5.0,             # Lochtiefe in jedem Brett (Stempel: ab dem abgefraesten Boden)
    pin_offset=0.0,            # Lochmitte von der Logo-Ecke aus, in X und in Y; 0 = Mitte der Saegezone
)


# Schluessel des Stempel-Ausraeumfraesers -> Schluessel, unter denen ihn der Stempel-Job verwendet
PLUG_CLEAR_KEYS = dict(clear_id="clear_id_m", clear_d="clear_d_m", rpm_c="rpm_cm", feed_c="feed_cm",
                       plunge_c="plunge_cm", stepdown_c="stepdown_cm", stepover_c="stepover_cm",
                       flutes_c="flutes_cm")


def side_params(p, kind):
    """Parameter aus Sicht eines Jobs: der Stempel nimmt seinen eigenen Ausraeumfraeser, wenn gewaehlt."""
    if p is None or kind not in ("Stempel", "male") or p.get("clear_same", True):
        return p
    q = dict(p)
    for a, b in PLUG_CLEAR_KEYS.items():
        q[a] = p.get(b, p.get(a))
    return q


def chipload(feed, rpm, flutes):
    """Zahnvorschub in mm pro Schneide: Vorschub / (Drehzahl x Schneiden)."""
    return feed / (rpm * flutes) if rpm > 0 and flutes > 0 else 0.0


def chipload_range(diameter):
    """Ueblicher Zahnvorschub in Holz (Hartholz unten .. Weichholz oben) fuer einen Schaftfraeser."""
    pts = [(3.175, 0.076, 0.152), (6.35, 0.229, 0.330), (9.525, 0.381, 0.508), (12.7, 0.483, 0.584)]
    if diameter <= pts[0][0]:
        f = diameter / pts[0][0]
        return pts[0][1] * f, pts[0][2] * f
    for (d0, a0, b0), (d1, a1, b1) in zip(pts, pts[1:]):
        if diameter <= d1:
            f = (diameter - d0) / (d1 - d0)
            return a0 + f * (a1 - a0), b0 + f * (b1 - b0)
    return pts[-1][1], pts[-1][2]


def log(msg):
    App.Console.PrintMessage("[V-Inlay] " + msg + "\n")
    if Gui:
        Gui.updateGui()


# =========================================================================
# SVG-Leser (Pfade, Rechtecke, Kreise, Ellipsen, Polygone; nonzero/evenodd)
# =========================================================================
_NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_TOK = re.compile(r"[MmZzLlHhVvCcSsQqTtAa]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_UNIT = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": 25.4 / 96, "": 25.4 / 96}


def _mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _transform(s):
    m = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = [float(x) for x in _NUM.findall(args)]
        if name == "matrix" and len(v) >= 6:
            t = tuple(v[:6])
        elif name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            a = math.radians(v[0])
            t = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(v) >= 3:
                t = _mul(_mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == "skewX" and v:
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY" and v:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = _mul(m, t)
    return m


def _apply(m, pts):
    return [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in pts]


def _style(el, parent):
    st = dict(parent)
    for k in ("fill", "fill-rule", "display", "visibility"):
        if el.get(k) is not None:
            st[k] = el.get(k).strip()
    for part in (el.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            st[k.strip()] = v.strip()
    return st


def _bezier(p0, p1, p2, p3, step):
    L = math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
    n = max(4, min(400, int(L / step) + 1))
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _arc(p0, rx, ry, phi, fa, fs, p1, step):
    if rx == 0 or ry == 0:
        return [p1]
    rx, ry = abs(rx), abs(ry)
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1, y1 = c * dx + s * dy, -s * dx + c * dy
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if fa == fs:
        k = -k
    cx1, cy1 = k * rx * y1 / ry, -k * ry * x1 / rx
    cx = c * cx1 - s * cy1 + (p0[0] + p1[0]) / 2
    cy = s * cx1 + c * cy1 + (p0[1] + p1[1]) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    dt = ang((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if not fs and dt > 0:
        dt -= 2 * math.pi
    elif fs and dt < 0:
        dt += 2 * math.pi
    n = max(4, min(400, int(abs(dt) * max(rx, ry) / step) + 1))
    out = []
    for i in range(1, n + 1):
        t = t1 + dt * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((c * x - s * y + cx, s * x + c * y + cy))
    return out


def _path_subpaths(d, step):
    toks = _TOK.findall(d or "")
    subs, cur = [], []
    i, cmd = 0, None
    x = y = sx = sy = 0.0
    lc = None  # letzter Kontrollpunkt (C/S bzw. Q/T)
    prev = None

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if cur:
                    subs.append(cur)
                cur = []
                x, y = sx, sy
                prev = cmd
                continue
        if cmd is None:
            i += 1
            continue
        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if C == "M":
            if cur:
                subs.append(cur)
            x, y = ox + num(), oy + num()
            sx, sy = x, y
            cur = [(x, y)]
            cmd = "l" if rel else "L"
        elif C == "L":
            x, y = ox + num(), oy + num()
            cur.append((x, y))
        elif C == "H":
            x = ox + num()
            cur.append((x, y))
        elif C == "V":
            y = (y if rel else 0.0) + num()
            cur.append((x, y))
        elif C == "C":
            p1 = (ox + num(), oy + num())
            p2 = (ox + num(), oy + num())
            p3 = (ox + num(), oy + num())
            cur += _bezier((x, y), p1, p2, p3, step)
            lc, (x, y) = p2, p3
        elif C == "S":
            p1 = (2 * x - lc[0], 2 * y - lc[1]) if prev and prev.upper() in "CS" and lc else (x, y)
            p2 = (ox + num(), oy + num())
            p3 = (ox + num(), oy + num())
            cur += _bezier((x, y), p1, p2, p3, step)
            lc, (x, y) = p2, p3
        elif C in "QT":
            if C == "Q":
                q = (ox + num(), oy + num())
            else:
                q = (2 * x - lc[0], 2 * y - lc[1]) if prev and prev.upper() in "QT" and lc else (x, y)
            p3 = (ox + num(), oy + num())
            p1 = (x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y))
            p2 = (p3[0] + 2 / 3 * (q[0] - p3[0]), p3[1] + 2 / 3 * (q[1] - p3[1]))
            cur += _bezier((x, y), p1, p2, p3, step)
            lc, (x, y) = q, p3
        elif C == "A":
            rx, ry, phi = num(), num(), num()
            fa, fs = int(num()), int(num())
            p3 = (ox + num(), oy + num())
            cur += _arc((x, y), rx, ry, phi, fa, fs, p3, step)
            x, y = p3
        else:
            i += 1
        prev = cmd
    if cur:
        subs.append(cur)
    return [s for s in subs if len(s) >= 3]


def _fill_geometry(subpaths, rule):
    polys = []
    for pts in subpaths:
        a = sum(pts[k][0] * pts[k - 1][1] - pts[k - 1][0] * pts[k][1] for k in range(len(pts))) / 2
        if abs(a) < 1e-12:
            continue
        polys.append((a, Polygon(pts).buffer(0)))
    if not polys:
        return None
    if rule == "evenodd":
        g = polys[0][1]
        for _, p in polys[1:]:
            g = g.symmetric_difference(p)
        return g
    # nonzero (Naeherung): gleiche Drehrichtung wie die groesste Kontur = Flaeche,
    # Gegenrichtung = Loch
    sgn = 1 if max(polys, key=lambda t: abs(t[0]))[0] > 0 else -1
    outer = unary_union([p for a, p in polys if a * sgn > 0])
    holes = unary_union([p for a, p in polys if a * sgn < 0])
    return outer.difference(holes) if not holes.is_empty else outer


def read_svg(path):
    """Liest gefuellte Formen einer SVG-Datei. Rueckgabe: shapely-Geometrie in mm (y nach oben), Warnungen."""
    root = ET.parse(path).getroot()
    warn = []

    def L(v):
        m = re.match(r"\s*([-+]?[\d.eE+-]+)\s*([a-z%]*)", v or "")
        if not m:
            return None
        return float(m.group(1)) * _UNIT.get(m.group(2), 25.4 / 96)

    vb = [float(v) for v in _NUM.findall(root.get("viewBox") or "")]
    w_mm, h_mm = L(root.get("width")), L(root.get("height"))
    if len(vb) == 4:
        sx = (w_mm / vb[2]) if w_mm else 25.4 / 96
        sy = (h_mm / vb[3]) if h_mm else sx
        rootm = (sx, 0, 0, sy, -vb[0] * sx, -vb[1] * sy)
        diag = math.hypot(vb[2], vb[3])
    else:
        rootm = (25.4 / 96, 0, 0, 25.4 / 96, 0, 0)
        diag = math.hypot(w_mm or 1000, h_mm or 1000) / (25.4 / 96)
    step = max(diag / 6000.0, 1e-6)
    geoms = []
    skipped = {"text": 0, "use": 0, "nofill": 0}

    def walk(el, m, st):
        tag = el.tag.split("}")[-1]
        if tag in ("defs", "clipPath", "mask", "symbol", "metadata", "title", "desc", "namedview", "marker", "pattern", "style"):
            return
        st = _style(el, st)
        if st.get("display") == "none" or st.get("visibility") == "hidden":
            return
        m = _mul(m, _transform(el.get("transform")))
        subs = None
        if tag == "path":
            subs = _path_subpaths(el.get("d"), step)
        elif tag == "rect":
            x0, y0 = float(el.get("x", 0)), float(el.get("y", 0))
            w, h = float(el.get("width", 0)), float(el.get("height", 0))
            subs = [[(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]]
        elif tag in ("circle", "ellipse"):
            cx, cy = float(el.get("cx", 0)), float(el.get("cy", 0))
            rx = float(el.get("r", el.get("rx", 0)))
            ry = float(el.get("r", el.get("ry", 0)))
            n = max(16, min(720, int(2 * math.pi * max(rx, ry) / step)))
            subs = [[(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]]
        elif tag in ("polygon", "polyline"):
            v = [float(x) for x in _NUM.findall(el.get("points") or "")]
            subs = [list(zip(v[0::2], v[1::2]))]
        elif tag in ("text", "flowRoot"):
            skipped["text"] += 1
            return
        elif tag == "use":
            skipped["use"] += 1
            return
        if subs is not None:
            if st.get("fill", "black") == "none":
                skipped["nofill"] += 1
                return
            g = _fill_geometry([_apply(m, s) for s in subs if len(s) >= 3], st.get("fill-rule", "nonzero"))
            if g is not None and not g.is_empty:
                geoms.append(g)
            return
        for ch in el:
            walk(ch, m, st)

    walk(root, rootm, {})
    if skipped["text"]:
        warn.append(translate("VInlay", "{n} text element(s) ignored - convert text to paths first.").format(n=skipped['text']))
    if skipped["use"]:
        warn.append(translate("VInlay", "{n} <use> element(s) ignored.").format(n=skipped['use']))
    if skipped["nofill"]:
        warn.append(translate("VInlay", "{n} element(s) without fill (outline only) ignored.").format(n=skipped['nofill']))
    if not geoms:
        raise RuntimeError(translate("VInlay", "No filled shapes found in the SVG."))
    S = unary_union(geoms)
    return affinity.scale(S, 1, -1, origin=(0, 0)), warn


def read_selection(sel=None):
    """Flaechen/geschlossene Konturen von FreeCAD-Objekten (XY-Ebene)."""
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
# Kennwerte und Geometrie
# =========================================================================
def derive(p):
    """Abgeleitete Werte. Wirft ValueError bei unsinnigen Eingaben."""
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
    # kleinster sinnvoller Eckenradius: halbe V-Bit-Breite an der Oberflaeche (Tasche bzw. Stempel)
    r_min = math.ceil(max(wD, wH) / 2 / 0.05 - 1e-9) * 0.05
    r = max(p["corner_r"], r_min)
    stock_f = ((t * T + 0.05) + (tip + D * T - 0.05)) / 2
    stock_m = ((t * T + 0.05) + (tip + h * T - 0.05)) / 2
    # Bahnabstand automatisch: Restgrat hoechstens 70 % des Spalts. Die Pruefung erlaubt 80 %,
    # so bleibt Reserve und spitze V-Bits (kleiner Winkel) erzeugen keine Grenzfaelle.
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
    # Stempel: der aeussere Rand der Saegezone wird weggesaegt. Der Schaftfraeser raeumt dort ohne
    # Aufmass bis an den Rand (Tasche im Modell um das Aufmass groesser), das V-Bit bleibt bei den Inseln.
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



def detail_changes(S_raw, p, d=None, r=None):
    """Was der Eckenradius (V-Bit) an der Grafik zerstoert, in mm, zentriert wie die Vorschau.
    Liefert (weggeschnitten, gefuellt) als Listen von Polygonen. Gezaehlt werden nur echte Verluste:
    Teile, die verschwinden oder zerfallen, zugelaufene Loecher, verbundene Formen und grosse Flaechen.
    Abgerundete Ecken (auch spitze) gehoeren zum V-Carve und zaehlen nicht."""
    d = d or derive(p)
    r = d["corner_r"] if r is None else r
    x0, y0, x1, y1 = S_raw.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = affinity.scale(affinity.translate(S_raw, -(x0 + x1) / 2, -(y0 + y1) / 2), sc, sc, origin=(0, 0))
    P = _open(_close(_open(S, r), r), r)
    big = 5 * r * r
    sp = [q for q in getattr(S, "geoms", [S]) if q.geom_type == "Polygon" and q.area > 0.01]
    pp = [q for q in getattr(P, "geoms", [P]) if q.geom_type == "Polygon" and q.area > 0.01]
    tp, ts = STRtree(pp), STRtree(sp)

    def n_parts(q):
        return sum(1 for i in tp.query(q) if pp[i].intersects(q) and pp[i].intersection(q).area > 0.01)
    broken = {i for i, q in enumerate(sp) if n_parts(q) != 1}       # verschwunden oder zerfallen
    filled_holes = [h for h in (Polygon(ring) for q in sp for ring in q.interiors)
                    if h.area > 0.01 and h.difference(P).area < 0.01]

    def parts(g):
        return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 0.02]
    cut, fill = [], []
    for c in parts(S.difference(P)):
        if c.area > big or any(i in broken for i in ts.query(c) if sp[i].intersects(c)):
            cut.append(c)
    for f in parts(P.difference(S)):
        fb = f.buffer(0.01)
        touching = [i for i in ts.query(fb) if sp[i].intersects(fb)]
        if f.area > big or len(touching) >= 2 or any(f.intersects(h) for h in filled_holes):
            fill.append(f)
    return cut, fill


def detail_hints(S_raw, p, d=None):
    """Wie es ohne Detailverlust ginge: (noetige Logobreite in mm oder None, groesster V-Bit-Winkel oder None,
    groesster zulaessiger Eckenradius oder None).
    Beides per Bisektion; dauert ein paar Sekunden, deshalb im Hintergrund aufrufen."""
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


# Abgleich mit den von FreeCAD berechneten Zykluszeiten (Anfahren, Rueckzuege, Rampen)
EST_FACTOR_CLEAR, EST_FACTOR_V = 1.4, 1.6


def estimate_times(S_raw, p):
    """Grobe Fraeszeit in Minuten, ohne Fraeswege zu berechnen: Flaeche / Bahnabstand x Ebenen / Vorschub.
    Liefert {True: {...}, False: {...}} fuer mit / ohne Schaftfraeser, je
    {'female': (min_schaft, min_vbit), 'male': (min_schaft, min_vbit)}."""
    x0, y0, x1, y1 = S_raw.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = affinity.scale(S_raw, sc, sc, origin=(0, 0))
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
# Passung nachmessen und korrigieren
# =========================================================================
FIT_RESERVE = 0.02   # beim Nachkorrigieren etwas strammer: ein zu hoch sitzender Stempel wird ohnehin abgehobelt
FIT_STEP = 0.03      # Schritt, wenn der Stempel gar nicht hineingeht
GROOVE_DEPTH = 1.0   # Testnut zum Ausmessen der Spitze
GROOVE_LEN = 40.0


def effective(p):
    """Die gemessene Spitze ersetzt die Angabe (auch die aus der Werkzeugbibliothek)."""
    m = p.get("vbit_tip_measured", 0) or 0
    return dict(p, vbit_tip=m) if m > 0 else p


def fit_from_play(p, play):
    """Rand liegt auf, Stempel hat Spiel (gesamt, in mm): neue Passungskorrektur.
    Der aufliegende Stempel hat die Reserve min(s, g) x tan(Winkel/2) schon verbraucht."""
    T = derive(p)["T"]
    return p["fit_adjust"] - (max(0.0, play) / 2 + min(p["surface_gap"], p["glue_gap"]) * T + FIT_RESERVE)


def fit_from_gap(p, gap):
    """Stempel sitzt ohne Spiel, Spalt Rand - Grundholz gemessen (mm): neue Passungskorrektur.
    Jede 0.1 mm Hoehenfehler entsprechen 0.1 x tan(Winkel/2) pro Seite."""
    T = derive(p)["T"]
    return p["fit_adjust"] + (max(0.0, gap) - p["surface_gap"]) * T


def tip_from_groove(p, width, depth=GROOVE_DEPTH):
    """Wirksame Spitze aus der oben gemessenen Breite einer Nut der Tiefe depth."""
    return max(0.0, width - 2 * depth * derive(p)["T"])


def make_groove_job(doc, p):
    """Testjob: gerade Nut mit dem V-Bit, GROOVE_DEPTH tief, zum Ausmessen der wirksamen Spitze.
    Nullpunkt: vordere linke Ecke des Reststuecks, Z0 = Oberflaeche."""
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


PIN_CLEAR = 1.0  # Mindestabstand Lochrand - Logo-Ecke / Saegezonenrand / Brettkante / Brettunterseite


def pin_offset(p):
    """Abstand der Lochmitte von der Logo-Ecke (in X und in Y)."""
    return p["pin_offset"] if p.get("pin_offset", 0) > 0 else p["male_margin"] / 2


def pin_positions(p, bounds):
    """Lochmitten auf dem Grundholz in Logo-Koordinaten (Mitte = 0/0), diagonal ausserhalb der Logo-Ecken.
    Der Stempel liegt beim Verleimen umgedreht darauf: dort sitzen die Loecher bei (-x, y)."""
    x0, y0, x1, y1 = bounds
    a = pin_offset(p)
    if p.get("pin_layout") == "fr_bl":
        return [(x1 + a, y0 - a), (x0 - a, y1 + a)]
    return [(x0 - a, y0 - a), (x1 + a, y1 + a)]


def pin_problems(p, d):
    """Gruende, warum die Positionsloecher so nicht gehen (leere Liste = in Ordnung)."""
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


def _pin_gcode(pts, z_top, z_bottom, hole_d, tool_d, feed, plunge, safe):
    """G-Code fuer die Positionsloecher (Vorschuebe in mm/s wie in FreeCAD-Bahnen).
    Loch groesser als der Fraeser: Helix mit Halbkreisen, unten ein flacher Umlauf.
    Loch = Fraeserdurchmesser: Eintauchen mit Entspanen."""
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


def _new_custom(job, name, tc):
    """Benutzerdefinierte Operation (eigener G-Code) anlegen, ohne dass FreeCAD nach dem Werkzeug fragt."""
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
# Werkzeuge
# =========================================================================
def library_tools(kind):
    """[(id, label, props)] der Werkzeugbibliothek; kind = 'vbit' oder 'endmill'."""
    out = []
    try:
        from Path.Tool.camassets import cam_assets
        for tb in cam_assets.fetch(asset_type="toolbit", store="local", depth=0):
            try:
                shape = tb.get_shape_name().lower()
            except Exception:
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
            except Exception:
                pass

            def val(k):
                try:
                    q = tb.get_property(k)
                    return float(q.Value) if hasattr(q, "Value") else float(q)
                except Exception:
                    pass
                # Attribute wie Chipload/Flutes stehen je nach Version nur im Asset-Dictionary ("0.05 mm")
                m = re.match(r"\s*([-+]?[0-9]*[.,]?[0-9]+)", str(raw.get(k, "")))
                return float(m.group(1).replace(",", ".")) if m else None
            out.append((tb.get_id(), tb.label, dict(Diameter=val("Diameter"), CuttingEdgeAngle=val("CuttingEdgeAngle"),
                                                    TipDiameter=val("TipDiameter"), CuttingEdgeHeight=val("CuttingEdgeHeight"),
                                                    Flutes=val("Flutes"), Chipload=val("Chipload"))))
    except Exception as e:
        log(translate("VInlay", "Tool library not readable: {e}").format(e=e))
    return sorted(out, key=lambda t: t[1].lower())


def _make_toolbit(doc, lib_id, shape_file, props, label, lib_suffix=""):
    """Bibliothekswerkzeug (unveraendert) oder eigenes Werkzeug mit props."""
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


def _clone(job, orig):
    for o in job.Model.Group:
        if o.Label in (orig.Label, "Model-" + orig.Label) or orig in (getattr(o, "Objects", None) or []):
            return o
    raise RuntimeError("Modellkopie nicht gefunden: " + orig.Label)


def _setup_pocket(op, base, tc, stepover, stepdown, depth, extra_offset=0.0):
    op.ToolController = tc
    op.Base = base
    op.StepOver = max(1, int(round(stepover)))
    op.ExtraOffset = extra_offset
    # Raster + Randkontur; reines "Offset" laesst Stege stehen
    _zigzag_with_outline(op)
    for prop in ("StartDepth", "FinalDepth", "StepDown"):
        op.setExpression(prop, None)
    op.StartDepth = 0
    op.FinalDepth = -depth
    op.StepDown = stepdown


# =========================================================================
# Pruefung der Fraeswege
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
    """shapely-Geometrie mit der Platzierung des Job-Modells (Nullpunkt) verschieben/drehen."""
    if plc is None:
        return g
    ax = plc.Rotation.Axis
    ang = math.degrees(plc.Rotation.Angle) * (1 if ax.z >= 0 else -1)
    if abs(ang) > 1e-9:
        g = affinity.rotate(g, ang, origin=(0, 0))
    return affinity.translate(g, plc.Base.x, plc.Base.y)


def check_job(kind, pairs, reg, p, d, plc=None):
    """Prueft Wandabstaende und Restgrate am Boden. Rueckgabe: Liste von Textzeilen."""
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
    out, cover = [], []
    for tc, op, is_v in pairs:
        lines = _path_lines(op, zoff - depth)
        all_pts = MultiPoint([pt for l in _path_lines(op, zoff - 1e-3) for pt in l])
        dist = all_pts.distance(ref) if not all_pts.is_empty else float("nan")
        r_c = d["clear_r"] if kind == "Grundholz" else d.get("clear_r_m", d["clear_r"])
        soll = vd / 2 if is_v else r_c + (d["stock_f"] if kind == "Grundholz" else d["stock_m"])
        if math.isnan(dist):
            continue
        flag = "OK" if dist >= soll - 0.06 else translate("VInlay", "TOO CLOSE")
        out.append(translate("VInlay", "  {op}: distance to contour {dist:.3f} mm (target {soll:.3f}) {flag}").format(op=op.Label, dist=dist, soll=soll, flag=flag))
        cover.append(_sweep(lines, (tip / 2 + tol * T) if is_v else r_c))
    miss = floor.difference(unary_union(cover))
    spots = [q for q in getattr(miss, "geoms", [miss]) if q.area > 0.05]
    if spots:
        out.append(translate("VInlay", "  WARNING: {n} spot(s) on the floor with ridges > {tol:.2f} mm ({a:.1f} mm²), e.g. at X{x:.1f} Y{y:.1f}").format(n=len(spots), tol=tol, a=sum(q.area for q in spots), x=spots[0].centroid.x, y=spots[0].centroid.y))
    else:
        out.append(translate("VInlay", "  Floor: no ridge higher than {tol:.2f} mm").format(tol=tol))
    return out




# =========================================================================
# Jobs anlegen, aktualisieren, loeschen
# =========================================================================
def _tool_dia(tc):
    q = tc.Tool.Diameter
    return float(q.Value) if hasattr(q, "Value") else float(q)


ROLE = "VInlayRole"
VZ = 0.01  # V-Bit-Flaechen liegen 0.01 mm unter dem Boden (nur Hilfsgeometrie)


def _tag(obj, role):
    if ROLE not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", ROLE, "V-Inlay", QT_TRANSLATE_NOOP("App::Property", "Role in the V-Inlay (do not change)"))
        obj.setEditorMode(ROLE, 1)
    setattr(obj, ROLE, role)


def _role(obj):
    return getattr(obj, ROLE, "")


def _model_shape(board, v_region, depth):
    """Ein Modell pro Job: Brett mit Vertiefung + V-Bit-Flaechen (knapp unter dem Boden)."""
    return Part.makeCompound([board] + _faces(v_region, -depth - VZ)), len(board.Faces)


def _face_sets(shape, nb, depth):
    floor = [f"Face{i + 1}" for i, f in enumerate(shape.Faces[:nb])
             if abs(f.BoundBox.ZMin + depth) < 1e-6 and abs(f.BoundBox.ZMax + depth) < 1e-6]
    vfaces = [f"Face{i + 1}" for i in range(nb, len(shape.Faces))]
    return floor, vfaces


def _new_pocket(job, name, tc):
    """PocketShape anlegen, ohne dass FreeCAD nach dem Werkzeug fragt."""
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
    """Raster mit abschliessender Randbahn. FreeCAD 1.1: Muster "ZigZagOffset".
    Neuere Versionen (26.x): Muster "ZigZag" plus ein Schlichtdurchgang ohne Aufmass."""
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
    # Kegelhoehe; die Form von FreeCAD setzt die Schneide darueber noch einmal so hoch an. Die Gesamtlaenge
    # muss beides fassen, sonst schneidet sich das Profil selbst (Revolution ungueltig, z.B. bei 15°).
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
    """Werkzeugsteuerung holen/anlegen. Bestehende Einstellungen bleiben, ausser der Dialogwert hat sich geaendert."""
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
    """CAM-Darstellung wie bei Jobs aus dem Menue: Doppelklick oeffnet Job, Operation und Werkzeug wie gewohnt."""
    if not Gui or job is None or not getattr(job, "ViewObject", None):
        return
    try:
        import Path.Main.Gui.Job as JG
        vo = job.ViewObject
        if vo.Proxy is None:
            vo.Proxy = JG.ViewProvider(vo)
            try:
                vo.addExtension("Gui::ViewProviderGroupExtensionPython")
            except Exception:
                pass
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
                    except Exception:
                        pass
                op.ViewObject.Proxy = OB.ViewProvider(op.ViewObject, res)
                op.ViewObject.Visibility = vis
            # Vom Add-on erzeugte Operationen gelten als fertig: Abbrechen im Bearbeitungsfenster
            # darf sie nicht loeschen (FreeCAD loescht sonst "neue" Operationen beim Abbrechen).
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
    """Nullpunkt: Z0 = Brettoberflaeche (Modell liegt darunter), X0/Y0 = Brettmitte oder Ecke vorne links.
    Nur bei neuem Job oder geaenderter Einstellung setzen, damit eigene Verschiebungen erhalten bleiben."""
    origin = p.get("origin", "center")
    if not (new_job or old is None or old.get("origin", "center") != origin):
        return
    clone, _src = _job_model(job)
    bb = board.BoundBox
    base = App.Vector(-bb.XMin, -bb.YMin, 0) if origin == "corner" else App.Vector(0, 0, 0)
    plc = clone.Placement
    plc.Base = base
    clone.Placement = plc
    # Rohteil (Stock) folgt dem Modell nicht von selbst: seine Lage ist die eigene Placement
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
    """Job anlegen oder aktualisieren. Rueckgabe: (job, [(tc, op, is_v)])."""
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
        # Name muss mit "Job" beginnen: daran erkennt FreeCAD (Simulator u.a.), dass ein CAM-Job existiert
        job = PJ.Create("Job", [src])
        _tag(job, "job_" + kind)
        doc.recompute()
        # Rohteil = zugeschnittenes Brett, ohne Zugabe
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
        if hasattr(job, "Machine") and job.Machine != p.get("machine", ""):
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

    # Ausraeumen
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

    # V-Bit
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
        # Bahnabstand: wird aus Spalten und V-Bit berechnet, in % des echten Werkzeugdurchmessers
        so_new = d["stepover_v"] / 100.0 * w_eff / dv * 100.0
        # FreeCAD nimmt ganze Prozent: abrunden, damit der Restgrat nie groesser wird als berechnet
        so_int = max(1, int(math.floor(so_new + 1e-6)))
        if fresh or new_job or od is None or abs(od["stepover_v"] - d["stepover_v"]) > 1e-9 \
                or _vbit_spec(p) != _vbit_spec(old) or op_v.StepOver > so_int:
            op_v.StepOver = so_int
        _set_depths(op_v, depth, p["stepdown_v"], fresh or new_job or p["stepdown_v"] != old["stepdown_v"])
        op_v.Label = translate("VInlay", "{kind} V-bit walls and rest").format(kind=kind_label(kind))
        pairs.append((tc_v, op_v, True))
    elif op_v is not None:
        op_v.Active = False

    # Positionsloecher (mit dem Ausraeumfraeser, nach dem Ausraeumen)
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
    # Reihenfolge: Ausraeumen, Positionsloecher (gleicher Fraeser, kein zusaetzlicher Wechsel), V-Bit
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
        # Koordinaten mit dem Nullpunkt des Modells; Stempel: ab Brettoberflaeche (darueber ist schon abgefraest)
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
    """Namen der in FreeCAD angelegten Maschinen (ab FreeCAD 26.x), sonst leere Liste."""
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
    """(max. Eilgang XY, max. Eilgang Z) in mm/min aus der Maschine, oder None."""
    m = get_machine(name)
    if m is None:
        return None
    ax = m.linear_axes
    try:
        return min(ax["X"].max_velocity, ax["Y"].max_velocity), ax["Z"].max_velocity
    except Exception:
        return None


def _apply_machine(tc, p, sfx):
    """Eilgang der Werkzeugsteuerung aus der Maschine; Vorschuebe auf die Achsgrenzen begrenzen.
    Rueckgabe: Liste von Hinweisen."""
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
    """CAM-Job mit Operationen, Werkzeugen, Modellkopien und Rohteil entfernen."""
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
        except Exception:
            pass
    for b in bodies:
        try:
            if b and b.Document:
                b.removeObjectsFromDocument()
                doc.removeObject(b.Name)
        except Exception:
            pass


def _export_machine(job, pairs, outdir, prefix):
    """Neuer Ablauf ab FreeCAD 26.x: Postprozessor aus der Maschine, ein Abschnitt pro Werkzeug."""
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


class VInlaySetup:
    """Parametrisches Inlay-Objekt: enthaelt die beiden CAM-Jobs und speichert alle Einstellungen."""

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
        add("App::PropertyLength", "FitAdjust", QT_TRANSLATE_NOOP("App::Property", "Fit adjustment"))
        add("App::PropertyLength", "InsertDepth", QT_TRANSLATE_NOOP("App::Property", "Insertion depth of the plug"))
        add("App::PropertyLength", "PlugHeight", QT_TRANSLATE_NOOP("App::Property", "Plug height"))
        add("App::PropertyLength", "PlugOffset", QT_TRANSLATE_NOOP("App::Property", "Plug smaller per side"))
        add("App::PropertyString", "VBit", "V-Bit")
        add("App::PropertyString", "ClearingTool", QT_TRANSLATE_NOOP("App::Property", "Clearing tool"))
        add("App::PropertyStringList", "Report", QT_TRANSLATE_NOOP("App::Property", "Result of the check"))

    def onDocumentRestored(self, obj):
        self.setup_properties(obj)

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


def get_params(obj):
    try:
        return dict(DEFAULTS, **json.loads(obj.Parameters or "{}"))
    except Exception:
        return dict(DEFAULTS)


def find_setups(doc):
    return [o for o in doc.Objects if hasattr(o, "Proxy") and isinstance(getattr(o, "Proxy", None), VInlaySetup)]


def create_or_update(p, setup=None, doc=None):
    """Erzeugt das Inlay-Objekt mit zwei CAM-Jobs oder aktualisiert sie (Benutzereinstellungen bleiben)."""
    t0 = time.time()
    only_male = bool(p.get("_only_male"))
    p_in = dict(DEFAULTS, **{k: v for k, v in p.items() if k in DEFAULTS})
    p = effective(p_in)
    d = derive(p)
    old = get_params(setup) if setup is not None and setup.Parameters else None
    if only_male:
        # nur zulaessig, wenn sich am Grundholz nichts aendert
        plug_only = {"fit_adjust", "surface_gap", "male_board_margin", "male_board_thickness",
                     "export", "outdir", "prefix", "check", "name"}
        old_e = effective(old) if old else None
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
        if not p["svg_path"] or not os.path.isfile(p["svg_path"]):
            raise RuntimeError(translate("VInlay", "SVG file not found: ") + str(p["svg_path"]))
        S, w = read_svg(p["svg_path"])
        src_txt = p["svg_path"]
    warn += w
    x0, y0, x1, y1 = S.bounds
    sc = p["width"] / (x1 - x0) if p["width"] > 0 else 1.0
    S = affinity.scale(affinity.translate(S, -(x0 + x1) / 2, -(y0 + y1) / 2), sc, sc, origin=(0, 0))
    x0, y0, x1, y1 = S.bounds
    log(f"Logo {x1 - x0:.1f} x {y1 - y0:.1f} mm")
    if p["vbit_id"]:
        lib = {i: pr for i, _, pr in library_tools("vbit")}
        ceh = (lib.get(p["vbit_id"]) or {}).get("CuttingEdgeHeight")
        if ceh and ceh < max(p["depth"], d["h"]) - 1e-6:
            warn.append(translate("VInlay", "The cutting edge height of the V-bit ({ceh:.2f} mm) is smaller than the cutting depth ({dep:.2f} mm).").format(ceh=ceh, dep=max(p['depth'], d['h'])))
    probs = pin_problems(p, d)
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
                import VInlayGui
                VInlayGui.ViewProviderVInlay(setup.ViewObject)
            except Exception as e:
                log(f"ViewProvider: {e}")
    setup.Label = p["name"] or "Inlay"
    geo = setup.GeometryGroup
    if geo is None or geo.Document is None:
        geo = doc.addObject("App::DocumentObjectGroup", "VInlay_Geometrie")
        setup.addObject(geo)
        setup.GeometryGroup = geo
    geo.Label = translate("VInlay", "{name} source geometry").format(name=setup.Label)

    jobs, report, files = [], [], []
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
    # nicht mehr gewuenschte Jobs entfernen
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
        job, pairs = _build_job(doc, setup, geo, p, d, old, kind, board, vreg, depth, w_eff, stock, pk)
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
            report += [f"{job.Label}:"] + check_job("Grundholz" if kind == "Tasche" else "Stempel",
                                                     [q for q in pairs if _role(q[1]) != "pins"], reg, p, d, plc)
        if p["export"]:
            outdir = p["outdir"] or (os.path.dirname(p["svg_path"]) if p["source"] == "svg" else
                                     (os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~")))
            os.makedirs(outdir, exist_ok=True)
            prefix = p["prefix"] or (re.sub(r"\W+", "_", setup.Label) + "_")
            files += export_gcode(pairs, outdir, prefix, p["post"], job)

    # die angegebene Spitze speichern, die gemessene steht separat (vbit_tip_measured)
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
        doc.recompute()      # Werkzeugformen, die erst nach den Operationen neu erzeugt wurden
    if Gui:
        Gui.SendMsgToActiveView("ViewFit")
    res = dict(setup=setup, jobs=[j for _, j, _ in jobs], report=report, warnings=warn, files=files,
               derived=d, seconds=time.time() - t0, size=(x1 - x0, y1 - y0))
    log(translate("VInlay", "Done in {s:.0f} s").format(s=res['seconds']))
    return res
