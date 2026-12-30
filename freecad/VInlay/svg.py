# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
"""SVG reader for V-Inlay: filled shapes of an SVG file as a shapely geometry in mm.

Supported: path (all commands), rect (also with rounded corners), circle, ellipse, polygon,
polyline, groups with transforms, fill and fill-rule (nonzero/evenodd) from attributes, inline
styles and simple CSS rules in <style> elements (element, .class, #id and combinations).
Text and <use> are skipped with a warning.

This module needs no FreeCAD, so it can be tested on its own.
"""
import math
import re

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

try:
    # hardened XML parser (declared dependency, allow-listed for the Addon Manager)
    from defusedxml.ElementTree import fromstring as _xml_fromstring
except ImportError:  # only if defusedxml is missing; entity declarations are refused below anyway
    from xml.etree.ElementTree import fromstring as _xml_fromstring  # nosec B405  # see read_svg

try:
    from FreeCAD import Qt as _Qt
    translate = _Qt.translate
except Exception:  # outside FreeCAD (tests)
    def translate(context, text):
        return text

_NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_PATH_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_PATH_CMDS = "MmZzLlHhVvCcSsQqTtAa"
_UNIT = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": 25.4 / 96, "": 25.4 / 96}
_SKIP_TAGS = ("defs", "clipPath", "mask", "symbol", "metadata", "title", "desc", "namedview", "marker",
              "pattern", "style")
_STYLE_KEYS = ("fill", "fill-rule", "display", "visibility")


# -------------------------------------------------------------------------
# Transforms
# -------------------------------------------------------------------------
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


def _num(v, default=0.0):
    """First number of an attribute value (a unit after it is ignored)."""
    m = _NUM.search(v or "")
    return float(m.group(0)) if m else default


# -------------------------------------------------------------------------
# Styles (attributes, simple CSS, inline style)
# -------------------------------------------------------------------------
_SIMPLE_SEL = re.compile(r"^([A-Za-z][\w-]*|\*)?((?:[.#][\w-]+)*)$")


def _parse_decls(text):
    out = {}
    for part in (text or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            v = v.replace("!important", "").strip()
            out[k.strip().lower()] = v
    return out


def _css_rules(root):
    """Rules from all <style> elements: list of (specificity, order, tag, classes, id, decls).
    Returns the rules and the number of selectors that could not be used."""
    rules, unsupported, order = [], 0, 0
    for el in root.iter():
        if el.tag.split("}")[-1] != "style":
            continue
        text = re.sub(r"/\*.*?\*/", "", "".join(el.itertext()), flags=re.S)
        text = text.replace("<![CDATA[", "").replace("]]>", "")
        # @charset, @import ...: statements without a block; a ";" inside quotes or url(...) does not end them
        text = re.sub(r"""@[\w-]+(?:"[^"]*"|'[^']*'|url\([^)]*\)|[^;{}"'])*;""", "", text)
        for sels, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
            decls = {k: v for k, v in _parse_decls(body).items() if k in _STYLE_KEYS}
            for sel in sels.split(","):
                sel = sel.strip()
                if not sel:
                    continue
                if sel.startswith("@"):
                    continue
                m = _SIMPLE_SEL.match(sel)
                if not m or not sel:
                    unsupported += 1
                    continue
                tag = m.group(1) if m.group(1) not in (None, "*") else None
                parts = re.findall(r"([.#])([\w-]+)", m.group(2))
                classes = {n for k, n in parts if k == "."}
                ids = [n for k, n in parts if k == "#"]
                if len(ids) > 1:
                    unsupported += 1
                    continue
                spec = (len(ids), len(classes), 1 if tag else 0)
                rules.append((spec, order, tag, classes, ids[0] if ids else None, decls))
                order += 1
    rules.sort(key=lambda r: (r[0], r[1]))
    return rules, unsupported


def _style(el, parent, rules=()):
    st = dict(parent)
    for k in _STYLE_KEYS:
        if el.get(k) is not None:
            st[k] = el.get(k).strip()
    if rules:
        tag = el.tag.split("}")[-1]
        classes = set((el.get("class") or "").split())
        eid = el.get("id")
        for _, _, rtag, rcls, rid, decls in rules:
            if (rtag is None or rtag == tag) and rcls <= classes and (rid is None or rid == eid):
                st.update(decls)
    for k, v in _parse_decls(el.get("style")).items():
        st[k] = v
    return st


# -------------------------------------------------------------------------
# Curves
# -------------------------------------------------------------------------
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
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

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


# -------------------------------------------------------------------------
# Path data
# -------------------------------------------------------------------------
class _PathLexer:
    """Reads path data character by character, so that arc flags written without separators
    ("a40 40 0 0180 0") are read correctly."""

    def __init__(self, d):
        self.d = d or ""
        self.i = 0

    def _skip(self):
        d, i = self.d, self.i
        while i < len(d) and d[i] in " \t\r\n,":
            i += 1
        self.i = i

    def end(self):
        self._skip()
        return self.i >= len(self.d)

    def command(self):
        """Next command letter, or None if a number follows (implicit repetition)."""
        self._skip()
        if self.i < len(self.d) and self.d[self.i] in _PATH_CMDS:
            self.i += 1
            return self.d[self.i - 1]
        return None

    def number(self):
        self._skip()
        m = _PATH_NUM.match(self.d, self.i)
        if not m:
            raise ValueError(self.i)
        self.i = m.end()
        return float(m.group(0))

    def flag(self):
        self._skip()
        if self.i < len(self.d) and self.d[self.i] in "01":
            self.i += 1
            return int(self.d[self.i - 1])
        raise ValueError(self.i)


def _path_subpaths(d, step):
    """Subpaths of a path as point lists. Second value: True if the data could not be read completely."""
    lx = _PathLexer(d)
    subs, cur = [], []
    cmd = None
    x = y = sx = sy = 0.0
    lc = None  # last control point (C/S or Q/T)
    prev = None
    broken = False

    def start():
        if not cur:
            cur.append((x, y))

    try:
        while not lx.end():
            c = lx.command()
            if c is not None:
                cmd = c
                if cmd in "Zz":
                    if cur:
                        subs.append(cur)
                    cur = []
                    x, y = sx, sy
                    prev = cmd
                    continue
            elif cmd is None or cmd in "Zz":
                broken = True
                break
            rel = cmd.islower()
            C = cmd.upper()
            ox, oy = (x, y) if rel else (0.0, 0.0)
            if C == "M":
                nx, ny = ox + lx.number(), oy + lx.number()
                if cur:
                    subs.append(cur)
                x, y = nx, ny
                sx, sy = x, y
                cur = [(x, y)]
                cmd = "l" if rel else "L"
            elif C == "L":
                nx, ny = ox + lx.number(), oy + lx.number()
                start()
                x, y = nx, ny
                cur.append((x, y))
            elif C == "H":
                nx = ox + lx.number()
                start()
                x = nx
                cur.append((x, y))
            elif C == "V":
                ny = (y if rel else 0.0) + lx.number()
                start()
                y = ny
                cur.append((x, y))
            elif C in "CS":
                if C == "C":
                    p1 = (ox + lx.number(), oy + lx.number())
                else:
                    p1 = (2 * x - lc[0], 2 * y - lc[1]) if prev and prev.upper() in "CS" and lc else (x, y)
                p2 = (ox + lx.number(), oy + lx.number())
                p3 = (ox + lx.number(), oy + lx.number())
                start()
                cur += _bezier((x, y), p1, p2, p3, step)
                lc, (x, y) = p2, p3
            elif C in "QT":
                if C == "Q":
                    q = (ox + lx.number(), oy + lx.number())
                else:
                    q = (2 * x - lc[0], 2 * y - lc[1]) if prev and prev.upper() in "QT" and lc else (x, y)
                p3 = (ox + lx.number(), oy + lx.number())
                p1 = (x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y))
                p2 = (p3[0] + 2 / 3 * (q[0] - p3[0]), p3[1] + 2 / 3 * (q[1] - p3[1]))
                start()
                cur += _bezier((x, y), p1, p2, p3, step)
                lc, (x, y) = q, p3
            elif C == "A":
                rx, ry, phi = lx.number(), lx.number(), lx.number()
                fa, fs = lx.flag(), lx.flag()
                p3 = (ox + lx.number(), oy + lx.number())
                start()
                cur += _arc((x, y), rx, ry, phi, fa, fs, p3, step)
                x, y = p3
            prev = cmd
    except ValueError:
        broken = True
    if cur:
        subs.append(cur)
    return [s for s in subs if len(s) >= 3], broken


# -------------------------------------------------------------------------
# Filling
# -------------------------------------------------------------------------
def _area(pts):
    return sum(pts[k][0] * pts[k - 1][1] - pts[k - 1][0] * pts[k][1] for k in range(len(pts))) / 2


def _winding(px, py, r):
    """Winding number of the closed polygon r (N x 2 array) around the point."""
    x0, y0 = r[:, 0], r[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cross = (x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)
    up = (y0 <= py) & (y1 > py) & (cross > 0)
    down = (y0 > py) & (y1 <= py) & (cross < 0)
    return int(np.count_nonzero(up)) - int(np.count_nonzero(down))


def _fill_simple(polys, rule):
    """Fast fill: correct as long as no shape lies inside a hole of the same element."""
    if rule == "evenodd":
        g = polys[0][1]
        for _, p in polys[1:]:
            g = g.symmetric_difference(p)
        return g
    # nonzero: same direction as the largest outline = area, opposite direction = hole
    sgn = 1 if max(polys, key=lambda t: abs(t[0]))[0] > 0 else -1
    outer = unary_union([p for a, p in polys if a * sgn > 0])
    holes = unary_union([p for a, p in polys if a * sgn < 0])
    return outer.difference(holes) if not holes.is_empty else outer


def _fill_exact(rings, rule):
    """Exact fill: split the plane along all outlines and keep each face whose winding number
    is not 0 (nonzero) or odd (evenodd)."""
    faces = list(polygonize(unary_union([LineString(list(r) + [r[0]]) for r in rings])))
    if not faces:
        return None
    arrs = [np.asarray(r, dtype=float) for r in rings]
    tree = STRtree([LineString(list(r) + [r[0]]).envelope for r in rings])
    keep = []
    for f in faces:
        pt = f.representative_point()
        w = sum(_winding(pt.x, pt.y, arrs[i]) for i in tree.query(pt))
        if (w % 2 == 1) if rule == "evenodd" else (w != 0):
            keep.append(f)
    return unary_union(keep) if keep else None


def fill_geometry(subpaths, rule):
    """Filled area of the closed subpaths of one element according to the fill rule."""
    rings, polys = [], []
    for pts in subpaths:
        a = _area(pts)
        if abs(a) < 1e-12:
            continue
        rings.append(pts)
        polys.append((a, Polygon(pts).buffer(0)))
    if not polys:
        return None
    rule = "evenodd" if rule == "evenodd" else "nonzero"
    fast = _fill_simple(polys, rule)
    if len(rings) == 1 and Polygon(rings[0]).is_valid:
        return fast
    exact = _fill_exact(rings, rule)
    if exact is None or exact.is_empty:
        return fast if fast is not None and not fast.is_empty else None
    # keep the fast result where it is right (exactly the same geometry as before)
    if fast is not None and not fast.is_empty and \
            fast.symmetric_difference(exact).area <= 1e-9 * max(exact.area, 1e-12):
        return fast
    return exact


# -------------------------------------------------------------------------
# Elements
# -------------------------------------------------------------------------
def _rect(el, step):
    x0, y0 = _num(el.get("x")), _num(el.get("y"))
    w, h = _num(el.get("width")), _num(el.get("height"))
    rxa, rya = el.get("rx"), el.get("ry")
    rx = _num(rxa) if rxa not in (None, "auto") else None
    ry = _num(rya) if rya not in (None, "auto") else None
    if rx is None:
        rx = ry
    if ry is None:
        ry = rx
    rx = min(max(rx or 0.0, 0.0), w / 2)
    ry = min(max(ry or 0.0, 0.0), h / 2)
    if rx <= 0 or ry <= 0:
        return [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    n = max(4, min(90, int(math.pi / 2 * max(rx, ry) / step) + 1))
    pts = []
    for cx, cy, a0 in ((x0 + w - rx, y0 + ry, -90), (x0 + w - rx, y0 + h - ry, 0),
                       (x0 + rx, y0 + h - ry, 90), (x0 + rx, y0 + ry, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def read_svg(path):
    """Reads the filled shapes of an SVG file. Returns: shapely geometry in mm (y up), warnings."""
    with open(path, "rb") as f:
        data = f.read()
    # entity declarations are not needed for drawings and can blow up the parser (billion laughs)
    if b"<!ENTITY" in data:
        raise RuntimeError(translate("VInlay", "SVG files with entity declarations (<!ENTITY>) are not supported."))
    try:
        root = _xml_fromstring(data)  # nosec B314  # defusedxml, or stdlib only after the <!ENTITY check above
    except ValueError as e:  # defusedxml refuses DTDs/entities with a ValueError subclass
        raise RuntimeError(translate("VInlay", "The SVG file could not be read safely: {e}").format(e=e)) from e
    warn = []

    def L(v):
        m = re.match(r"\s*([-+]?[\d.eE+-]+)\s*([a-z%]*)", v or "")
        if not m or m.group(2) == "%":
            return None  # "100%" = no size given
        try:
            return float(m.group(1)) * _UNIT.get(m.group(2), 25.4 / 96)
        except ValueError:
            return None

    vb = [float(v) for v in _NUM.findall(root.get("viewBox") or "")]
    w_mm, h_mm = L(root.get("width")), L(root.get("height"))
    if len(vb) == 4:
        sx = (w_mm / vb[2]) if w_mm else None
        sy = (h_mm / vb[3]) if h_mm else None
        ox = oy = 0.0
        par = (root.get("preserveAspectRatio") or "xMidYMid meet").split()
        if sx and sy and abs(sx - sy) > 1e-12 * max(sx, sy) and par[0] != "none":
            # like an SVG viewer: one scale for both directions, the drawing aligned in the viewport
            s_ = max(sx, sy) if "slice" in par[1:] else min(sx, sy)
            align = par[0]
            fx = 0.0 if "xMin" in align else 1.0 if "xMax" in align else 0.5
            fy = 0.0 if "YMin" in align else 1.0 if "YMax" in align else 0.5
            ox, oy = (w_mm - vb[2] * s_) * fx, (h_mm - vb[3] * s_) * fy
            sx = sy = s_
        sx = sx or sy or 25.4 / 96
        sy = sy or sx
        rootm = (sx, 0, 0, sy, ox - vb[0] * sx, oy - vb[1] * sy)
        diag = math.hypot(vb[2], vb[3])
    else:
        rootm = (25.4 / 96, 0, 0, 25.4 / 96, 0, 0)
        diag = math.hypot(w_mm or 1000, h_mm or 1000) / (25.4 / 96)
    step = max(diag / 6000.0, 1e-6)
    rules, css_bad = _css_rules(root)
    geoms = []
    skipped = {"text": 0, "use": 0, "nofill": 0, "broken": 0}

    def walk(el, m, st):
        tag = el.tag.split("}")[-1]
        if tag in _SKIP_TAGS:
            return
        st = _style(el, st, rules)
        if st.get("display") == "none" or st.get("visibility") == "hidden":
            return
        m = _mul(m, _transform(el.get("transform")))
        subs = None
        if tag == "path":
            subs, broken = _path_subpaths(el.get("d"), step)
            skipped["broken"] += broken
        elif tag == "rect":
            subs = [_rect(el, step)]
        elif tag in ("circle", "ellipse"):
            cx, cy = _num(el.get("cx")), _num(el.get("cy"))
            rx = _num(el.get("r", el.get("rx", "0")))
            ry = _num(el.get("r", el.get("ry", "0")))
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
            if st.get("fill", "black") in ("none", "transparent"):
                skipped["nofill"] += 1
                return
            g = fill_geometry([_apply(m, s) for s in subs if len(s) >= 3], st.get("fill-rule", "nonzero"))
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
    if skipped["broken"]:
        warn.append(translate("VInlay", "{n} path(s) could not be read completely - check the preview.").format(n=skipped['broken']))
    if css_bad:
        warn.append(translate("VInlay", "Some CSS styles in the SVG could not be applied (only simple selectors such as .name, #id or an element name are supported) - check the preview."))
    if not geoms:
        raise RuntimeError(translate("VInlay", "No filled shapes found in the SVG."))
    S = unary_union(geoms)
    return affinity.scale(S, 1, -1, origin=(0, 0)), warn
