# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
# gui.py - dialog and view provider of the V-Inlay add-on (only loaded when the command is first used)
import json
import math
import os
import traceback

import FreeCAD as App
from shapely import affinity
import FreeCADGui as Gui

from .core import (translate, _log_ignored, finish_export, discard_export, params_damaged, DEFAULTS, estimate_times, chipload, chipload_range,
                        detail_changes, detail_hints, board_problems, depth_notes, PREF_PATH, available_posts, available_machines, create_or_update, derive, get_params,
                        library_tools, read_svg, summary_text, pin_offset, pin_positions, pin_problems,
                        effective, fit_from_play, fit_from_gap, tip_from_groove, make_groove_job, measured_tip, vbit_key,
                        FIT_STEP, FIT_RESERVE, GROOVE_DEPTH, GROOVE_LEN)

ICON = os.path.join(os.path.dirname(__file__), "resources", "icons", "VInlay.svg")


# =========================================================================
# Cross-section sketch (live, shows which parameter changes what)
# =========================================================================
def _sketch_class():
    from PySide import QtCore, QtGui, QtWidgets

    ACCENT = QtGui.QColor(232, 89, 12)
    WOOD_BASE, WOOD_BASE_LINE = QtGui.QColor(232, 196, 138), QtGui.QColor(122, 85, 35)
    WOOD_PLUG, WOOD_PLUG_LINE = QtGui.QColor(138, 90, 43), QtGui.QColor(74, 46, 16)

    # which input field affects which dimensions in the sketch
    AFFECTS = {
        "depth": {"D", "t"}, "glue_gap": {"g", "t", "h"}, "surface_gap": {"s", "h"},
        "fit_adjust": {"o", "fit"}, "vbit_angle": {"a", "o"}, "vbit_tip": {"tip"},
    }

    global SKETCH_AFFECTS, SKETCH_ACCENT
    SKETCH_AFFECTS, SKETCH_ACCENT = AFFECTS, ACCENT

    class InlaySketch(QtWidgets.QWidget):
        PAD_L, PAD_R, PAD_T, PAD_B = 62, 160, 56, 96

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(560, 430)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            self.p, self.d, self.focus, self.G = None, None, None, None
            self.focus_tag = None
            self.inputs = {}
            self.side = {}

        def set_values(self, p, d):
            self.p, self.d = p, d
            self._compute()
            self._place()
            self.update()

        def set_focus(self, key):
            self.focus = key
            self.focus_tag = {"depth": "D", "glue_gap": "g", "surface_gap": "s", "fit_adjust": "fit",
                              "vbit_angle": "a", "vbit_tip": "tip"}.get(key)
            self.update()

        def hl(self, tag):
            return tag in AFFECTS.get(self.focus, set())

        # ---- Drawing helpers
        def _pen(self, color, w=1.0, style=QtCore.Qt.SolidLine):
            pen = QtGui.QPen(color, w, style)
            pen.setCapStyle(QtCore.Qt.FlatCap)
            return pen

        def _arrow(self, qp, x, y, dx, dy, color):
            s = 5.0
            if dy:
                pts = [QtCore.QPointF(x, y), QtCore.QPointF(x - s * 0.6, y - s * dy), QtCore.QPointF(x + s * 0.6, y - s * dy)]
            else:
                pts = [QtCore.QPointF(x, y), QtCore.QPointF(x - s * dx, y - s * 0.6), QtCore.QPointF(x - s * dx, y + s * 0.6)]
            qp.setBrush(color)
            qp.setPen(QtCore.Qt.NoPen)
            qp.drawPolygon(QtGui.QPolygonF(pts))

        def _vdim(self, qp, x, y1, y2, tag, label_left=False):
            col = ACCENT if self.hl(tag) else self.fg
            w = 2.0 if self.hl(tag) else 1.0
            if abs(y2 - y1) < 1:
                return
            qp.setPen(self._pen(col, w))
            qp.drawLine(QtCore.QPointF(x, y1), QtCore.QPointF(x, y2))
            self._arrow(qp, x, y1, 0, -1, col)
            self._arrow(qp, x, y2, 0, 1, col)
            self._tag(qp, x + (-14 if label_left else 6), (y1 + y2) / 2 + 5, tag, col)

        def _hdim(self, qp, y, x1, x2, tag):
            col = ACCENT if self.hl(tag) else self.fg
            w = 2.0 if self.hl(tag) else 1.0
            if abs(x2 - x1) < 1:
                return
            qp.setPen(self._pen(col, w))
            qp.drawLine(QtCore.QPointF(x1, y), QtCore.QPointF(x2, y))
            self._arrow(qp, x1, y, -1, 0, col)
            self._arrow(qp, x2, y, 1, 0, col)
            self._tag(qp, (x1 + x2) / 2 - 4, y + 16, tag, col)

        def _tag(self, qp, x, y, tag, col):
            f = qp.font()
            f.setBold(col == ACCENT)
            f.setItalic(True)
            qp.setFont(f)
            qp.setPen(col)
            qp.drawText(QtCore.QPointF(x, y), {"a": "\u03b1"}.get(tag, tag))
            f.setItalic(False)
            f.setBold(False)
            qp.setFont(f)

        # ---- Geometry (shared by drawing and placing the input fields)
        def _compute(self):
            self.G = None
            if not self.p or not self.d:
                return
            p, d = self.p, self.d
            D, s_, T = p["depth"], p["surface_gap"], d["T"]
            t, o, tip = d["t"], d["offset"], p["vbit_tip"]
            floor_w = max(2.5, 3 * tip)
            Wt = floor_w + 2 * D * T
            Wb = Wt + 2 * max(1.2, 0.35 * Wt)
            board = max(1.0, 0.5 * D)
            below = D + max(0.8, 0.4 * D)
            total_h = below + s_ + board
            avail_w = self.width() - self.PAD_L - self.PAD_R
            avail_h = self.height() - self.PAD_T - self.PAD_B
            k = max(5.0, min(avail_w / Wb, avail_h / total_h))
            cx = self.PAD_L + (Wb * k) / 2
            ys = self.PAD_T + (avail_h - total_h * k) / 2 + (s_ + board) * k
            self.G = dict(D=D, s=s_, T=T, t=t, o=o, Wt=Wt, Wb=Wb, board=board, below=below, k=k, cx=cx, ys=ys,
                          r=min(0.45 * D, 1.0) * k)

        def X(self, mm):
            return self.G["cx"] + mm * self.G["k"]

        def Y(self, mm):
            return self.G["ys"] + mm * self.G["k"]

        def hp(self, z):
            return self.G["Wt"] / 2 - z * self.G["T"]

        def hs(self, z):
            G = self.G
            return G["Wt"] / 2 - G["o"] + (G["t"] - z) * G["T"]

        def anchors(self):
            """Anchor points (pixels) of the input fields: (x, y, leader line target or None)."""
            G = self.G
            wb2 = G["Wb"] / 2
            xr = self.X(wb2) + 14
            ih = 24
            a = {}
            ys_ = self.Y(-G["s"] / 2) - ih / 2
            yd = max(self.Y(G["D"] / 2) - ih / 2, ys_ + ih + 6)
            a["s"] = (xr + 22, ys_, None)
            a["D"] = (xr + 22, yd, None)
            yb = self.Y(G["below"]) + 24
            a["g"] = (self.X(0) - 48, yb, (self.X(0), self.Y(G["D"])))
            a["tip"] = (self.X(-wb2), yb, (self.X(-self.hp(G["D"]) * 0.5), self.Y(G["D"]) - 2))
            a["a"] = (self.X(wb2) - 96, yb, (self.X(G["Wt"] / 2) + 3, self.Y(0) + G["r"] * 0.8))
            a["fit"] = (self.X(0) - 48, self.Y(-G["s"] - G["board"]) - ih - 14,
                        (self.X(self.hs(-G["s"])) - 2, self.Y(-G["s"] - G["board"] * 0.5)))
            return a

        def add_input(self, tag, widget, label):
            widget.setParent(self)
            widget.setFixedWidth(96)
            self.inputs[tag] = (widget, label)
            widget.show()

        def add_side(self, tag, widget):
            """Additional control to the right of the input field tag (e.g. a button)."""
            widget.setParent(self)
            self.side[tag] = widget
            widget.show()

        def _place(self):
            if not self.G:
                return
            for tag, (x, y, _) in self.anchors().items():
                if tag in self.inputs:
                    w, _lab = self.inputs[tag]
                    x = min(max(2, x), self.width() - w.width() - 2)
                    y = min(max(2, y), self.height() - w.height() - 2)
                    w.move(int(x), int(y))
                    b = self.side.get(tag)
                    if b is not None:
                        b.adjustSize()
                        bx = min(x + w.width() + 6, self.width() - b.width() - 2)
                        b.move(int(bx), int(y + (w.height() - b.height()) / 2))

        def resizeEvent(self, ev):
            self._compute()
            self._place()
            super().resizeEvent(ev)

        def paintEvent(self, ev):
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            pal = self.palette()
            self.fg = pal.color(QtGui.QPalette.WindowText)
            self.muted = pal.color(QtGui.QPalette.Mid)
            if not self.G:
                qp.setPen(self.fg)
                qp.drawText(self.rect(), QtCore.Qt.AlignCenter, translate("VInlay", "Invalid input"))
                return
            G = self.G
            D, s_, t = G["D"], G["s"], G["t"]
            Wt, Wb, board, below = G["Wt"], G["Wb"], G["board"], G["below"]
            X, Y, hp, hs = self.X, self.Y, self.hp, self.hs
            P = lambda x, y: QtCore.QPointF(X(x), Y(y))

            # base board with pocket
            base = [P(-Wb / 2, 0), P(-Wt / 2, 0), P(-hp(D), D), P(hp(D), D), P(Wt / 2, 0), P(Wb / 2, 0),
                    P(Wb / 2, below), P(-Wb / 2, below)]
            qp.setPen(self._pen(WOOD_BASE_LINE, 1.2))
            qp.setBrush(WOOD_BASE)
            qp.drawPolygon(QtGui.QPolygonF(base))
            gap_col = QtGui.QColor(ACCENT)
            for tag, poly in (("g", [P(-hp(t), t), P(hp(t), t), P(hp(D), D), P(-hp(D), D)]),
                              ("s", [P(-Wb / 2, -s_), P(-hs(-s_), -s_), P(-Wt / 2, 0), P(-Wb / 2, 0)]),
                              ("s", [P(Wb / 2, -s_), P(hs(-s_), -s_), P(Wt / 2, 0), P(Wb / 2, 0)])):
                gap_col.setAlpha(110 if self.hl(tag) else 35)
                qp.setPen(QtCore.Qt.NoPen)
                qp.setBrush(gap_col)
                qp.drawPolygon(QtGui.QPolygonF(poly))
            # plug (upside down) with board
            plug = [P(-Wb / 2, -s_ - board), P(Wb / 2, -s_ - board), P(Wb / 2, -s_), P(hs(-s_), -s_),
                    P(hs(t), t), P(-hs(t), t), P(-hs(-s_), -s_), P(-Wb / 2, -s_)]
            qp.setPen(self._pen(ACCENT if self.hl("o") else WOOD_PLUG_LINE, 2.0 if self.hl("o") else 1.2))
            qp.setBrush(WOOD_PLUG)
            qp.drawPolygon(QtGui.QPolygonF(plug))
            # logo outline (pocket edge at the top)
            qp.setPen(self._pen(self.muted, 1, QtCore.Qt.DashLine))
            for sx in (-1, 1):
                qp.drawLine(P(sx * Wt / 2, -s_ - board * 0.3), P(sx * Wt / 2, t + 0.15 * D))
            # V angle
            col = ACCENT if self.hl("a") else self.fg
            qp.setPen(self._pen(col, 2.0 if self.hl("a") else 1.0))
            r = G["r"]
            ang = math.degrees(math.atan(G["T"]))
            qp.setBrush(QtCore.Qt.NoBrush)
            qp.drawArc(QtCore.QRectF(X(Wt / 2) - r, Y(0) - r, 2 * r, 2 * r), -90 * 16, int(-ang * 16))
            # dimensions
            xr = X(Wb / 2) + 14
            self._vdim(qp, xr, Y(-s_), Y(0), "s")
            self._vdim(qp, xr, Y(0), Y(D), "D")
            self._vdim(qp, X(0), Y(t), Y(D), "g")
            xl = X(-Wb / 2) - 12
            self._vdim(qp, xl, Y(0), Y(t), "t", label_left=True)
            self._vdim(qp, xl - 22, Y(-s_), Y(t), "h", label_left=True)
            self._hdim(qp, Y(t) + 2, X(hs(t)), X(Wt / 2), "o")
            if self.hl("tip"):
                self._hdim(qp, Y(D) + 12, X(-hp(D)), X(hp(D)), "tip")
            # leader lines and names of the input fields
            fm = qp.fontMetrics()
            for tag, (x, y, target) in self.anchors().items():
                if tag not in self.inputs:
                    continue
                w, label = self.inputs[tag]
                col = ACCENT if (self.hl(tag) or self.focus_tag == tag) else self.fg
                gx, gy = w.x(), w.y()
                if target is not None:
                    qp.setPen(self._pen(self.muted if col != ACCENT else ACCENT, 1, QtCore.Qt.DotLine))
                    sx = gx + w.width() / 2
                    sy = gy if target[1] < gy else gy + w.height()
                    qp.drawLine(QtCore.QPointF(sx, sy), QtCore.QPointF(*target))
                if label:
                    f = qp.font()
                    f.setBold(col == ACCENT)
                    qp.setFont(f)
                    qp.setPen(col)
                    tw = fm.horizontalAdvance(label)
                    if tag in ("s", "D"):
                        continue
                    qp.drawText(QtCore.QPointF(gx + (w.width() - tw) / 2, gy - 4 if target is None or target[1] < gy else gy + w.height() + 14), label)
                    f.setBold(False)
                    qp.setFont(f)
            # label the parts
            qp.setPen(self.fg)
            qp.drawText(P(-Wb / 2 + 0.3, -s_ - board / 2 + 0.15), translate("VInlay", "Plug (flipped)"))
            qp.drawText(P(-Wb / 2 + 0.3, below - 0.3), translate("VInlay", "Base board"))
            qp.end()

    return InlaySketch


SKETCH_AFFECTS, SKETCH_ACCENT = {}, None


# =========================================================================
# Top view sketch: clearing margin and corner radius
# =========================================================================
def _top_sketch_class():
    from PySide import QtCore, QtGui, QtWidgets

    ACCENT = QtGui.QColor(232, 89, 12)
    PLUG, PLUG_LINE = QtGui.QColor(138, 90, 43), QtGui.QColor(74, 46, 16)
    CLEARED = QtGui.QColor(196, 150, 100)

    class TopSketch(QtWidgets.QWidget):
        """Plug board from above, to scale: real logo (mirrored), clearing area, board."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(440, 330)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            self.p = self.d = None
            self.geom = None          # shapely geometry of the logo (original scale)
            self._cache = None        # (key, path in mm)
            self.focus = None
            self.inputs = {}
            self.L = None
            self.changes = ([], [])   # (cut away, filled) in mm, centred, not mirrored

        def set_changes(self, cut, fill):
            self.changes = (cut, fill)
            self.update()

        def add_input(self, tag, widget):
            widget.setParent(self)
            widget.setFixedWidth(110)
            self.inputs[tag] = widget
            widget.show()

        def set_geometry(self, geom):
            self.geom = geom
            self._cache = None
            self.set_values(self.p, self.d)

        def set_values(self, p, d):
            self.p, self.d = p, d
            self._layout()
            self.update()

        def set_focus(self, key):
            self.focus = {"male_margin": "margin", "corner_r": "r"}.get(key)
            self.update()

        def resizeEvent(self, ev):
            self._layout()
            super().resizeEvent(ev)

        # ---- Logo as a path (mm, centred, mirrored like the plug)
        def _logo_mm(self):
            if self.p is None:
                return None
            return logo_polys(self.geom, self.p["width"], True)

        def _layout(self):
            self.L = None
            data = self._logo_mm()
            if data is None:
                return
            polys, lw, lh = data
            tw, th = lw * 1.06 + 8, lh * 1.06 + 8
            W, H = self.width(), self.height()
            area = QtCore.QRectF(14, 28, W * 0.6, H - 78)
            k = min(area.width() / tw, area.height() / th)
            cx, cy = area.left() + area.width() / 2, area.top() + area.height() / 2
            R = lambda w, h: QtCore.QRectF(cx - w * k / 2, cy - h * k / 2, w * k, h * k)
            # corner for the magnifier: outermost bottom left point of the largest outline
            area_of = lambda r: abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]))) / 2
            big = max(polys, key=lambda pr: area_of(pr[0]))
            cxm, cym = min(big[0], key=lambda c: c[0] + c[1])
            self.L = dict(k=k, cx=cx, cy=cy, polys=polys, lw=lw, lh=lh,
                          board=R(tw, th), bbox=R(lw, lh), corner=QtCore.QPointF(cx + cxm * k, cy - cym * k))
            zx = area.right() + (W - area.right()) / 2
            zr = max(30.0, min((W - area.right()) / 2 - 12, (H - 120) / 2, 80))
            self.L.update(zc=QtCore.QPointF(zx, area.top() + zr + 6), zr=zr)
            if "r" in self.inputs:
                w = self.inputs["r"]
                w.move(int(zx - w.width() / 2), int(self.L["zc"].y() + zr + 40))

        def _pen(self, c, w=1.0, st=QtCore.Qt.SolidLine):
            pen = QtGui.QPen(c, w, st)
            pen.setCapStyle(QtCore.Qt.FlatCap)
            return pen

        def paintEvent(self, ev):
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            fg = self.palette().color(QtGui.QPalette.WindowText)
            muted = self.palette().color(QtGui.QPalette.Mid)
            L = self.L
            if not L:
                qp.setPen(fg)
                qp.drawText(self.rect(), QtCore.Qt.AlignCenter, translate("VInlay", "Invalid input"))
                return
            hl_r = self.focus == "r"
            k, cx, cy = L["k"], L["cx"], L["cy"]
            qp.setPen(fg)
            qp.drawText(QtCore.QPointF(14, 18), translate("VInlay", "Logo from above, as it remains standing on the plug (mirrored), {w:.0f} x {h:.0f} mm").format(w=L['lw'], h=L['lh']))
            qp.setPen(self._pen(PLUG_LINE, 1))
            qp.setBrush(CLEARED)
            qp.drawRect(L["board"])
            path = QtGui.QPainterPath()
            path.setFillRule(QtCore.Qt.OddEvenFill)
            for poly in L["polys"]:
                for ring in poly:
                    path.moveTo(cx + ring[0][0] * k, cy - ring[0][1] * k)
                    for x, y in ring[1:]:
                        path.lineTo(cx + x * k, cy - y * k)
                    path.closeSubpath()
            qp.setPen(self._pen(PLUG_LINE, 0.8))
            qp.setBrush(PLUG)
            qp.drawPath(path)
            # too fine spots: red = cut away, blue = gap is filled (mirrored like the plug)
            for geoms, col in ((self.changes[0], QtGui.QColor(220, 30, 30)), (self.changes[1], QtGui.QColor(30, 90, 220))):
                for q in geoms:
                    pp = QtGui.QPainterPath()
                    c = list(q.exterior.coords)
                    pp.moveTo(cx - c[0][0] * k, cy - c[0][1] * k)
                    for x, y in c[1:]:
                        pp.lineTo(cx - x * k, cy - y * k)
                    pp.closeSubpath()
                    qp.setPen(QtCore.Qt.NoPen)
                    qp.setBrush(col)
                    qp.drawPath(pp)
                    ctr = q.centroid
                    qp.setPen(self._pen(col, 1.4))
                    qp.setBrush(QtCore.Qt.NoBrush)
                    qp.drawEllipse(QtCore.QPointF(cx - ctr.x * k, cy - ctr.y * k), 7, 7)
            f = qp.font()
            # magnifier on a corner of the logo
            zc, zr = L["zc"], L["zr"]
            corner = L["corner"]
            qp.setPen(self._pen(ACCENT if hl_r else muted, 1, QtCore.Qt.DotLine))
            qp.drawEllipse(corner, 9, 9)
            qp.drawLine(corner, zc + QtCore.QPointF(-zr * 0.72, zr * 0.72))
            qp.setPen(self._pen(ACCENT if hl_r else fg, 2 if hl_r else 1))
            qp.setBrush(CLEARED)
            qp.drawEllipse(zc, zr, zr)
            qp.save()
            clip = QtGui.QPainterPath()
            clip.addEllipse(zc, zr - 1, zr - 1)
            qp.setClipPath(clip)
            Rr = self.d["corner_r"] if self.d else 0.7
            sc = zr / 2.2
            ex, ey = zc.x() + zr * 0.2, zc.y() - zr * 0.2
            pth = QtGui.QPainterPath()
            pth.moveTo(ex - zr * 2, ey)
            pth.lineTo(ex - Rr * sc, ey)
            pth.quadTo(QtCore.QPointF(ex, ey), QtCore.QPointF(ex, ey + Rr * sc))
            pth.lineTo(ex, ey + zr * 2)
            pth.lineTo(ex - zr * 2, ey + zr * 2)
            pth.closeSubpath()
            qp.setPen(self._pen(PLUG_LINE, 1.2))
            qp.setBrush(PLUG)
            qp.drawPath(pth)
            qp.setPen(self._pen(muted, 1, QtCore.Qt.DashLine))
            qp.drawLine(QtCore.QPointF(ex - Rr * sc - 8, ey), QtCore.QPointF(ex, ey))
            qp.drawLine(QtCore.QPointF(ex, ey), QtCore.QPointF(ex, ey + Rr * sc + 8))
            col = ACCENT if hl_r else fg
            qp.setPen(self._pen(col, 2 if hl_r else 1))
            c0 = QtCore.QPointF(ex - Rr * sc, ey + Rr * sc)
            qp.drawLine(c0, c0 + QtCore.QPointF(Rr * sc * 0.707, -Rr * sc * 0.707))
            qp.restore()
            f.setBold(hl_r)
            qp.setFont(f)
            qp.setPen(ACCENT if hl_r else fg)
            rmin = self.d["corner_r_min"] if self.d else Rr
            lines = [translate("VInlay", "Corners in the logo: r = {r:.2f} mm").format(r=Rr),
                     translate("VInlay", "(minimum set by V-bit)") if Rr <= rmin + 1e-9 else translate("VInlay", "(minimum {r:.2f} mm)").format(r=rmin)]
            for n, txt in enumerate(lines):
                qp.drawText(QtCore.QPointF(zc.x() - qp.fontMetrics().horizontalAdvance(txt) / 2,
                                           zc.y() + zr + 18 + n * 15), txt)
            f.setBold(False)
            qp.setFont(f)
            qp.end()

    return TopSketch


# =========================================================================
# Stock sketch: top view and front view of base board and plug board
# =========================================================================
_LOGO_CACHE = {}
_LOGO_CACHE_MAX = 24


def geom_key(g):
    """Fingerprint of a geometry for caches (id() can be reused by Python for a new object)."""
    if g is None:
        return None
    return (g.geom_type, round(g.area, 6), tuple(round(v, 6) for v in g.bounds), len(getattr(g, "geoms", [g])))


def _cache_put(key, value):
    if len(_LOGO_CACHE) >= _LOGO_CACHE_MAX:
        _LOGO_CACHE.pop(next(iter(_LOGO_CACHE)))
    _LOGO_CACHE[key] = value


def _placeholder(mirror):
    """Lettering INLAY in block letters as a placeholder (120 mm wide) while no logo is loaded."""
    key = ("INLAY", mirror)
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    H, st, w, gap = 30.0, 6.0, 22.0, 5.0
    xs = 0.0
    letters = []
    # I
    letters.append(box(0, 0, st, H)); xs = st + gap
    # N
    n = unary_union([box(0, 0, st, H), box(w - st, 0, w, H),
                     Polygon([(0, H), (st * 1.3, H), (w, 0), (w - st * 1.3, 0)])])
    letters.append(affinity.translate(n, xs)); xs += w + gap
    # L
    letters.append(affinity.translate(unary_union([box(0, 0, st, H), box(0, 0, w * 0.85, st)]), xs)); xs += w * 0.85 + gap
    # A
    outer = Polygon([(0, 0), (w / 2 - 3, H), (w / 2 + 3, H), (w, 0)])
    inner = outer.buffer(-st * 0.85, join_style=2)
    yb = H * 0.28
    a_ = outer.difference(inner).union(outer.intersection(box(0, yb, w, yb + st * 0.8)))
    ib = inner.bounds
    a_ = a_.difference(box(ib[0], -1, ib[2], yb))
    letters.append(affinity.translate(a_, xs)); xs += w + gap
    # Y
    y_ = unary_union([Polygon([(0, H), (st * 1.3, H), (w / 2 + st / 2, H * 0.42), (w / 2 - st / 2, H * 0.42)]),
                      Polygon([(w, H), (w - st * 1.3, H), (w / 2 - st / 2, H * 0.42), (w / 2 + st / 2, H * 0.42)]),
                      box(w / 2 - st / 2, 0, w / 2 + st / 2, H * 0.45)])
    letters.append(affinity.translate(y_, xs)); xs += w
    g = unary_union(letters)
    x0, y0, x1, y1 = g.bounds
    sc = 120.0 / (x1 - x0)
    g = affinity.scale(affinity.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2), -sc if mirror else sc, sc, origin=(0, 0))
    polys = [[list(q.exterior.coords)] + [list(r.coords) for r in q.interiors]
             for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and not q.is_empty]
    res = (polys, 120.0, (y1 - y0) * sc)
    _LOGO_CACHE[key] = res
    return res


def logo_polys(geom, width, mirror):
    """Logo outlines in mm (centred, y up), optionally mirrored. Placeholder INLAY without geometry."""
    if geom is None or geom.is_empty:
        return _placeholder(mirror)
    x0, y0, x1, y1 = geom.bounds
    sc = width / (x1 - x0) if width > 0 else 1.0
    key = (geom_key(geom), round(sc, 6), mirror)
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    g = affinity.scale(affinity.translate(geom, -(x0 + x1) / 2, -(y0 + y1) / 2), -sc if mirror else sc, sc, origin=(0, 0))
    g = g.simplify(max(0.05, (x1 - x0) * sc / 1500))
    polys = [[list(q.exterior.coords)] + [list(r.coords) for r in q.interiors]
             for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and not q.is_empty]
    res = (polys, (x1 - x0) * sc, (y1 - y0) * sc)
    _cache_put(key, res)
    return res


def _stock_sketch_class():
    from PySide import QtCore, QtGui, QtWidgets

    ACCENT = QtGui.QColor(232, 89, 12)
    BASE, BASE_LINE, POCKET = QtGui.QColor(232, 196, 138), QtGui.QColor(122, 85, 35), QtGui.QColor(196, 160, 104)
    PLUG, PLUG_LINE, CLEARED = QtGui.QColor(138, 90, 43), QtGui.QColor(74, 46, 16), QtGui.QColor(196, 150, 100)
    KEYS = {"female_board_margin": "fm", "female_board_thickness": "ft",
            "male_board_margin": "mm", "male_board_thickness": "mt", "male_margin": "sz",
            "pin_d": "pin", "pin_depth": "pin", "pin_offset": "pin"}
    HOLE = QtGui.QColor(255, 255, 255)
    BAD = QtGui.QColor(204, 0, 0)

    class StockSketch(QtWidgets.QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(560, 420)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            self.p = self.d = self.geom = None
            self.focus = None
            self.inputs = {}
            self.L = None

        def add_input(self, tag, widget):
            widget.setParent(self)
            widget.setFixedWidth(100)
            self.inputs[tag] = widget
            widget.show()

        def set_geometry(self, geom):
            self.geom = geom
            self.set_values(self.p, self.d)


        def set_values(self, p, d):
            self.p, self.d = p, d
            self._layout()
            self.update()

        def set_focus(self, key):
            self.focus = KEYS.get(key)
            self.update()

        def resizeEvent(self, ev):
            self._layout()
            super().resizeEvent(ev)

        def _layout(self):
            self.L = None
            if not self.p or not self.d:
                return
            p = self.p
            pf, lw, lh = logo_polys(self.geom, p["width"], False)
            pm, _, _ = logo_polys(self.geom, p["width"], True)
            fm, mm_, mb = p["female_board_margin"], p["male_margin"], p["male_board_margin"]
            fw, fh = lw + 2 * fm, lh + 2 * fm
            mw, mh = lw + 2 * (mm_ + mb), lh + 2 * (mm_ + mb)
            W, H = self.width(), self.height()
            draw_w = W - 150
            row_h = H / 2
            front_h = 30.0
            top_h = row_h - front_h - 74
            k = min(draw_w / max(fw, mw), top_h / max(fh, mh))
            kv = front_h / max(p["female_board_thickness"], p["male_board_thickness"])
            rows = []
            for ri, (bw, bh) in enumerate(((fw, fh), (mw, mh))):
                y0 = ri * row_h
                cx = 10 + draw_w / 2
                cy = y0 + 42 + top_h / 2
                board = QtCore.QRectF(cx - bw * k / 2, cy - bh * k / 2, bw * k, bh * k)
                th = p["female_board_thickness"] if ri == 0 else p["male_board_thickness"]
                front = QtCore.QRectF(board.left(), y0 + 42 + top_h + 12, board.width(), max(2.0, th * kv))
                rows.append(dict(y0=y0, cx=cx, cy=cy, board=board, front=front, bw=bw, bh=bh, th=th))
            self.L = dict(k=k, kv=kv, lw=lw, lh=lh, pf=pf, pm=pm, rows=rows, xin=W - 128)
            place = {"fm": (0, "m"), "ft": (0, "t"), "sz": (1, "s"), "mm": (1, "m"), "mt": (1, "t")}
            for tag, (ri, what) in place.items():
                if tag not in self.inputs:
                    continue
                r = rows[ri]
                w = self.inputs[tag]
                y = {"m": r["board"].bottom() - 26, "s": r["board"].bottom() - 56,
                     "t": r["front"].center().y() - 4}[what]
                w.move(int(self.L["xin"] + 22), int(y))

        def _pen(self, c, w=1.0, st=QtCore.Qt.SolidLine):
            pen = QtGui.QPen(c, w, st)
            pen.setCapStyle(QtCore.Qt.FlatCap)
            return pen

        def _zero(self, qp, o, label, corner, small=False):
            col = QtGui.QColor(204, 0, 0)
            r = 4 if small else 6
            qp.setPen(self._pen(col, 1.6))
            qp.setBrush(QtCore.Qt.NoBrush)
            qp.drawEllipse(o, r, r)
            qp.drawLine(o + QtCore.QPointF(-r - 4, 0), o + QtCore.QPointF(r + 4, 0))
            qp.drawLine(o + QtCore.QPointF(0, -r - 4), o + QtCore.QPointF(0, r + 4))
            f = qp.font()
            f.setBold(True)
            qp.setFont(f)
            if small:
                pos = o + QtCore.QPointF(-qp.fontMetrics().horizontalAdvance(label) - r - 6, -3) if corner \
                    else o + QtCore.QPointF(r + 5, -4)
                if corner:
                    pos = o + QtCore.QPointF(-qp.fontMetrics().horizontalAdvance(label) - r - 6, 10)
            else:
                pos = o + QtCore.QPointF(-qp.fontMetrics().horizontalAdvance(label) - r - 6, -4) if corner \
                    else o + QtCore.QPointF(r + 5, -r - 3)
            qp.drawText(pos, label)
            f.setBold(False)
            qp.setFont(f)

        def _path(self, polys, cx, cy, k):
            path = QtGui.QPainterPath()
            path.setFillRule(QtCore.Qt.OddEvenFill)
            for poly in polys:
                for ring in poly:
                    path.moveTo(cx + ring[0][0] * k, cy - ring[0][1] * k)
                    for x, y in ring[1:]:
                        path.lineTo(cx + x * k, cy - y * k)
                    path.closeSubpath()
            return path

        def paintEvent(self, ev):
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            fg = self.palette().color(QtGui.QPalette.WindowText)
            muted = self.palette().color(QtGui.QPalette.Mid)
            L = self.L
            if not L:
                qp.setPen(fg)
                qp.drawText(self.rect(), QtCore.Qt.AlignCenter, translate("VInlay", "Invalid input"))
                return
            p, d = self.p, self.d
            k, kv = L["k"], L["kv"]
            pins = pin_positions(p, (-L["lw"] / 2, -L["lh"] / 2, L["lw"] / 2, L["lh"] / 2)) if p.get("pins") else []
            pins_bad = bool(pin_problems(p, d)) if pins else False
            specs = [(translate("VInlay", "Base board"), L["pf"], "fm", "ft", BASE, BASE_LINE, POCKET, None, p["depth"]),
                     (translate("VInlay", "Plug board"), L["pm"], "mm", "mt", PLUG, PLUG_LINE, CLEARED, p["male_margin"], d["h"])]
            for r, (name, polys, tm, tt, fill, line, recess, clear_m, depth) in zip(L["rows"], specs):
                hm, ht = self.focus == tm, self.focus == tt
                board, front, cx, cy = r["board"], r["front"], r["cx"], r["cy"]
                f = qp.font()
                f.setBold(True)
                qp.setFont(f)
                qp.setPen(fg)
                qp.drawText(QtCore.QPointF(10, r["y0"] + 16),
                            translate("VInlay", "{name}: cut to {w:.0f} x {h:.0f} x {t:.0f} mm").format(name=name, w=r['bw'], h=r['bh'], t=r['th']))
                f.setBold(False)
                qp.setFont(f)
                qp.setPen(muted)
                qp.drawText(QtCore.QPointF(10, r["y0"] + 32),
                            translate("VInlay", "Margin = wood around the logo, the logo is cut as a pocket") if clear_m is None else
                            translate("VInlay", "grid = saw zone (milled down), dash-dot = saw line"))
                # top view
                qp.setPen(self._pen(ACCENT if hm else line, 2 if hm else 1.2))
                qp.setBrush(fill)
                qp.drawRect(board)
                if clear_m is not None:
                    cw, ch = L["lw"] + 2 * clear_m, L["lh"] + 2 * clear_m
                    qp.setPen(self._pen(line, 1))
                    qp.setBrush(recess)
                    qp.drawRect(QtCore.QRectF(cx - cw * k / 2, cy - ch * k / 2, cw * k, ch * k))
                    # grid only in the saw zone: ring between the logo rectangle and the edge of the milled-down area
                    sdist = (pin_offset(p) + p["pin_d"] / 2 + clear_m) / 2 if pins else clear_m / 2
                    saw = QtCore.QRectF(cx - cw * k / 2, cy - ch * k / 2, cw * k, ch * k)
                    ring = QtGui.QPainterPath()
                    ring.setFillRule(QtCore.Qt.OddEvenFill)
                    ring.addRect(saw)
                    ring.addRect(QtCore.QRectF(cx - L["lw"] * k / 2, cy - L["lh"] * k / 2, L["lw"] * k, L["lh"] * k))
                    qp.save()
                    qp.setClipPath(ring)
                    gc = QtGui.QColor(line)
                    gc.setAlpha(110)
                    qp.setPen(self._pen(gc, 0.7))
                    step = 5.0
                    xx = saw.left() + step / 2
                    while xx < saw.right():
                        qp.drawLine(QtCore.QPointF(xx, saw.top()), QtCore.QPointF(xx, saw.bottom()))
                        xx += step
                    yy = saw.top() + step / 2
                    while yy < saw.bottom():
                        qp.drawLine(QtCore.QPointF(saw.left(), yy), QtCore.QPointF(saw.right(), yy))
                        yy += step
                    qp.restore()
                    qp.setBrush(fill)
                else:
                    qp.setBrush(recess)
                qp.setPen(self._pen(line, 0.6))
                qp.drawPath(self._path(polys, cx, cy, k))
                if clear_m is not None:
                    hs = self.focus == "sz"
                    # saw line: middle of the saw zone, with positioning holes between hole and zone edge
                    sw, sh = L["lw"] + 2 * sdist, L["lh"] + 2 * sdist
                    qp.setBrush(QtCore.Qt.NoBrush)
                    qp.setPen(self._pen(fg, 1, QtCore.Qt.DashDotLine))
                    qp.drawRect(QtCore.QRectF(cx - sw * k / 2, cy - sh * k / 2, sw * k, sh * k))
                    # dimension saw zone: logo edge to the end of the milled-down area (top right)
                    xl, xc = cx + L["lw"] * k / 2, cx + (L["lw"] / 2 + clear_m) * k
                    ys = cy - L["lh"] * k / 2 + 6
                    col = ACCENT if hs else fg
                    qp.setPen(self._pen(col, 2 if hs else 1))
                    for xx in (xl, xc):
                        qp.drawLine(QtCore.QPointF(xx, ys - 5), QtCore.QPointF(xx, ys + 5))
                    qp.drawLine(QtCore.QPointF(xl, ys), QtCore.QPointF(xc, ys))
                    if "sz" in self.inputs:
                        wi = self.inputs["sz"]
                        qp.setPen(self._pen(ACCENT if hs else muted, 1, QtCore.Qt.DotLine))
                        qp.drawLine(QtCore.QPointF(xc, ys), QtCore.QPointF(wi.x() - 2, wi.y() + 12))
                        qp.setPen(col)
                        qp.drawText(QtCore.QPointF(L["xin"] + 16 - qp.fontMetrics().horizontalAdvance(translate("VInlay", "Saw zone")),
                                                   wi.y() + 17), translate("VInlay", "Saw zone"))
                # positioning holes (plug mirrored, it lies upside down on the base board when gluing)
                hp = self.focus == "pin"
                front_holes = []
                for px, py in pins:
                    if clear_m is not None:
                        px = -px
                    rr = max(2.0, p["pin_d"] / 2 * k)
                    qp.setPen(self._pen(BAD if pins_bad else (ACCENT if hp else fg), 2 if (hp or pins_bad) else 1.2))
                    qp.setBrush(HOLE)
                    qp.drawEllipse(QtCore.QPointF(cx + px * k, cy - py * k), rr, rr)
                    z_top = 0.0 if clear_m is None else depth
                    hd = min(p["pin_depth"] + z_top, r["th"]) - z_top
                    front_holes.append(QtCore.QRectF(cx + px * k - rr, front.top() + z_top * kv, 2 * rr, max(1.0, hd * kv)))
                # dimension margin: from the board edge to the logo or the clearing area (bottom right)
                inner_w = L["lw"] + (2 * clear_m if clear_m is not None else 0)
                inner_h = L["lh"] + (2 * clear_m if clear_m is not None else 0)
                x_in, y_in = cx + inner_w * k / 2, cy + inner_h * k / 2
                col = ACCENT if hm else fg
                qp.setPen(self._pen(col, 2 if hm else 1))
                qp.drawLine(QtCore.QPointF(x_in, y_in - 6), QtCore.QPointF(x_in, y_in + 4))
                qp.drawLine(QtCore.QPointF(x_in, y_in - 1), QtCore.QPointF(board.right(), y_in - 1))
                qp.drawLine(QtCore.QPointF(board.right(), y_in - 6), QtCore.QPointF(board.right(), y_in + 4))
                if tm in self.inputs:
                    wi = self.inputs[tm]
                    qp.setPen(self._pen(ACCENT if hm else muted, 1, QtCore.Qt.DotLine))
                    qp.drawLine(QtCore.QPointF(board.right(), y_in - 1), QtCore.QPointF(wi.x() - 2, wi.y() + 12))
                    qp.setPen(col)
                    lab = translate("VInlay", "Margin") if clear_m is None else translate("VInlay", "Clamping margin")
                    qp.drawText(QtCore.QPointF(L["xin"] + 16 - qp.fontMetrics().horizontalAdvance(lab), wi.y() + 17), lab)
                # front view (thickness exaggerated)
                qp.setPen(self._pen(ACCENT if ht else line, 2 if ht else 1.2))
                qp.setBrush(fill)
                qp.drawRect(front)
                rw = inner_w * k
                dz = min(depth, r["th"]) * kv
                qp.setPen(QtCore.Qt.NoPen)
                qp.setBrush(recess)
                if clear_m is None:
                    qp.drawRect(QtCore.QRectF(cx - L["lw"] * k / 2, front.top(), L["lw"] * k, dz))
                else:
                    qp.drawRect(QtCore.QRectF(cx - rw / 2, front.top(), rw, dz))
                    qp.setBrush(fill)
                    qp.drawRect(QtCore.QRectF(cx - L["lw"] * k / 2, front.top(), L["lw"] * k, dz))
                qp.setPen(QtCore.Qt.NoPen)
                qp.setBrush(BAD if pins_bad else muted)
                for fr in front_holes:
                    qp.drawRect(fr)
                col = ACCENT if ht else fg
                qp.setPen(self._pen(col, 2 if ht else 1))
                xd = front.right() + 8
                qp.drawLine(QtCore.QPointF(xd, front.top()), QtCore.QPointF(xd, front.bottom()))
                for yy in (front.top(), front.bottom()):
                    qp.drawLine(QtCore.QPointF(xd - 4, yy), QtCore.QPointF(xd + 4, yy))
                if tt in self.inputs:
                    wi = self.inputs[tt]
                    qp.setPen(self._pen(ACCENT if ht else muted, 1, QtCore.Qt.DotLine))
                    qp.drawLine(QtCore.QPointF(xd + 4, front.center().y()), QtCore.QPointF(wi.x() - 2, wi.y() + 12))
                    qp.setPen(col)
                    qp.drawText(QtCore.QPointF(L["xin"] + 16 - qp.fontMetrics().horizontalAdvance(translate("VInlay", "Thickness")), wi.y() + 17), translate("VInlay", "Thickness"))
                qp.setPen(muted)
                qp.drawText(QtCore.QPointF(front.left(), front.bottom() + 14), translate("VInlay", "Front view (thickness exaggerated)"))
                # origin
                corner = p.get("origin", "center") == "corner"
                o = QtCore.QPointF(board.left(), board.bottom()) if corner else QtCore.QPointF(cx, cy)
                self._zero(qp, o, "X0 Y0", corner)
                oz = QtCore.QPointF(front.left() if corner else cx, front.top())
                self._zero(qp, oz, "Z0", corner, small=True)
            qp.end()

    return StockSketch


# =========================================================================
# Clearing sketch: which cutter mills what in the pocket
# =========================================================================
def _clear_sketch_class():
    from PySide import QtCore, QtGui, QtWidgets

    ACCENT = QtGui.QColor(232, 89, 12)
    BASE, BASE_LINE = QtGui.QColor(232, 196, 138), QtGui.QColor(122, 85, 35)
    EM = QtGui.QColor(114, 159, 207)     # end mill (blue as in the CAM icons)
    VB = QtGui.QColor(245, 160, 90)      # V-bit
    EM_PATH = QtGui.QColor(32, 74, 135)
    VB_PATH = QtGui.QColor(166, 64, 0)
    STEEL_LINE = QtGui.QColor(46, 52, 54)

    class ClearSketch(QtWidgets.QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumHeight(200)
            self.p = self.d = None
            self.focus = None

        def set_values(self, p, d):
            self.p, self.d = p, d
            self.update()

        def set_focus(self, key):
            self.focus = key
            self.update()

        def _pen(self, c, w=1.0, st=QtCore.Qt.SolidLine):
            pen = QtGui.QPen(c, w, st)
            pen.setCapStyle(QtCore.Qt.FlatCap)
            return pen

        def _qpath(self, geom, X, Y):
            path = QtGui.QPainterPath()
            path.setFillRule(QtCore.Qt.OddEvenFill)
            polys = getattr(geom, "geoms", [geom])
            for g in polys:
                if g.is_empty or g.geom_type != "Polygon":
                    continue
                for ring in [g.exterior] + list(g.interiors):
                    c = list(ring.coords)
                    path.moveTo(X(c[0][0]), Y(c[0][1]))
                    for x, y in c[1:]:
                        path.lineTo(X(x), Y(y))
                    path.closeSubpath()
            return path

        def paintEvent(self, ev):
            from shapely.geometry import Polygon, box
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            fg = self.palette().color(QtGui.QPalette.WindowText)
            if not self.p or not self.d:
                qp.setPen(fg)
                qp.drawText(self.rect(), QtCore.Qt.AlignCenter, translate("VInlay", "Invalid input"))
                return
            p, d = self.p, self.d
            use = bool(p["use_clear"])
            cd = max(0.5, p["clear_d"])
            stock = d["stock_f"]
            # example pocket from above in fixed mm (independent of the cutter), so that one sees
            # how another cutter diameter changes the split
            region = box(0, 0, 22, 12)
            region = region.union(box(21.6, 4.6, 34, 7.6))                    # channel 3 mm
            region = region.union(Polygon([(6.4, 11.6), (11.2, 11.6), (7.6, 17.6)]))   # pointed corner
            region = region.union(box(-10, 1.2, 0.4, 3.2))                    # channel 2 mm
            # as in the real logo: corners rounded with the corner radius (opening), otherwise the V-bit would not get there
            r = d["corner_r"]
            region = region.buffer(-r, join_style=1).buffer(r, join_style=1)
            wD = d["wD"]
            so_v = max(5.0, d["stepover_v"]) / 100.0 * wD
            so_c = max(5.0, p["stepover_c"]) / 100.0 * cd
            if use:
                em = region.buffer(-stock, join_style=2)
                core = em.buffer(-cd / 2, join_style=2)
                reached = core.buffer(cd / 2)
            else:
                core = reached = Polygon()

            def rings(geom, first, step, limit=400):
                out, i = [], 0
                while i < limit:
                    g = geom.buffer(-(first + i * step), join_style=1)
                    if g.is_empty:
                        break
                    for pg in getattr(g, "geoms", [g]):
                        out.append(pg.exterior)
                        out.extend(pg.interiors)
                    i += 1
                return out

            # paths of the end mill (centre) and the V-bit (centre, only where it has to cut)
            em_paths = rings(region, stock + cd / 2, so_c) if use else []
            vzone = region.difference(reached).buffer(0.5 * wD) if use else region.buffer(1.0)
            v_paths = []
            for ln in rings(region, wD / 2, so_v):
                cut = ln.intersection(vzone)
                if not cut.is_empty:
                    v_paths.append(cut)
            minx, miny, maxx, maxy = region.bounds
            pad = 2.0
            minx, miny, maxx, maxy = minx - pad, miny - pad, maxx + pad, maxy + pad
            W, H = self.width(), self.height()
            top, bottom = 24, 46
            k = min((W - 20) / (maxx - minx), (H - top - bottom) / (maxy - miny))
            x0 = (W - (maxx - minx) * k) / 2
            X = lambda x: x0 + (x - minx) * k
            Y = lambda y: top + (maxy - y) * k

            def lines(geom, path):
                if geom.is_empty:
                    return
                if geom.geom_type in ("LineString", "LinearRing"):
                    c = list(geom.coords)
                    path.moveTo(X(c[0][0]), Y(c[0][1]))
                    for x, y in c[1:]:
                        path.lineTo(X(x), Y(y))
                elif hasattr(geom, "geoms"):
                    for g in geom.geoms:
                        lines(g, path)

            # wood and pocket (light areas, so that the paths are easy to see)
            qp.setPen(self._pen(BASE_LINE, 1))
            qp.setBrush(BASE)
            qp.drawRect(QtCore.QRectF(X(minx), Y(maxy), (maxx - minx) * k, (maxy - miny) * k))
            qp.setPen(QtCore.Qt.NoPen)
            qp.setBrush(VB.lighter(125))
            qp.drawPath(self._qpath(region, X, Y))
            if use and not reached.is_empty:
                qp.setBrush(EM.lighter(130))
                qp.drawPath(self._qpath(reached, X, Y))
            qp.setPen(self._pen(BASE_LINE, 1.2))
            qp.setBrush(QtCore.Qt.NoBrush)
            qp.drawPath(self._qpath(region, X, Y))
            # paths
            pv, pe = QtGui.QPainterPath(), QtGui.QPainterPath()
            for g in v_paths:
                lines(g, pv)
            for g in em_paths:
                lines(g, pe)
            qp.setPen(self._pen(EM_PATH, 1.4))
            qp.drawPath(pe)
            qp.setPen(self._pen(VB_PATH, 0.9))
            qp.drawPath(pv)
            # cutters in position
            hl = self.focus == "clear_d"
            if use and not core.is_empty:
                cx, cy = core.bounds[0], core.bounds[1]
                circ = QtCore.QPointF(X(cx), Y(cy))
                qp.setPen(self._pen(ACCENT if hl else STEEL_LINE, 2 if hl else 1.2))
                qp.setBrush(QtGui.QColor(211, 215, 207, 170))
                qp.drawEllipse(circ, cd / 2 * k, cd / 2 * k)
                qp.setPen(ACCENT if hl else fg)
                qp.drawText(QtCore.QPointF(X(minx) + 4, Y(miny) - 5), translate("VInlay", "End mill Ø {d:g} mm").format(d=cd))
            self._n = (len(em_paths), len(v_paths))
            # labels
            qp.setPen(fg)
            qp.drawText(QtCore.QPointF(X(25), Y(4.6) + 14), translate("VInlay", "Channel 3 mm"))
            qp.drawText(QtCore.QPointF(X(-9.5), Y(1.2) + 14), translate("VInlay", "Channel 2 mm"))
            qp.drawText(QtCore.QPointF(X(10.4), Y(16)), translate("VInlay", "sharp corner"))
            # legend
            y = H - bottom + 16
            items = ([(EM_PATH, 1.4, translate("VInlay", "End mill ({so:.0f} % stepover)").format(so=p['stepover_c']))] if use else []) + \
                    [(VB_PATH, 0.9, translate("VInlay", "V-bit ({so:.0f} % stepover)").format(so=d['stepover_v']))]
            for c, wpen, txt in items:
                qp.setPen(self._pen(c, wpen + 0.6))
                qp.drawLine(QtCore.QPointF(10, y - 4), QtCore.QPointF(26, y - 4))
                qp.setPen(fg)
                qp.drawText(QtCore.QPointF(32, y), txt)
                y += 17
            qp.setPen(fg)
            f = qp.font()
            f.setBold(True)
            qp.setFont(f)
            qp.drawText(QtCore.QPointF(10, 15), translate("VInlay", "V-bit and end mill") if use else translate("VInlay", "V-bit only"))
            f.setBold(False)
            qp.setFont(f)
            qp.end()

    return ClearSketch


# =========================================================================
# Measure and correct the fit (assistant)
# =========================================================================
def _fit_assistant_class():
    from PySide import QtCore, QtGui, QtWidgets

    BLUE, RED = QtGui.QColor(31, 95, 191), QtGui.QColor(192, 57, 43)
    BASE, BASE_L = QtGui.QColor(234, 220, 196), QtGui.QColor(138, 109, 69)
    PLUG, PLUG_L = QtGui.QColor(201, 167, 122), QtGui.QColor(107, 79, 42)
    P = QtCore.QPointF

    def case_pixmap(case):
        """Mini cross-section: base board with pocket, the upside-down plug on it."""
        pm = QtGui.QPixmap(300, 144)
        pm.setDevicePixelRatio(2.0)
        pm.fill(QtCore.Qt.transparent)
        qp = QtGui.QPainter(pm)
        qp.setRenderHint(QtGui.QPainter.Antialiasing)

        def poly(pts, fill, line):
            qp.setPen(QtGui.QPen(line, 1))
            qp.setBrush(fill)
            qp.drawPolygon(QtGui.QPolygonF([P(x, y) for x, y in pts]))
        qp.setPen(QtGui.QPen(BASE_L, 1))
        qp.setBrush(BASE)
        qp.drawRect(QtCore.QRectF(0, 46, 150, 22))
        poly([(45, 46), (105, 46), (95, 62), (55, 62)], QtGui.QColor(255, 255, 255), BASE_L)
        board_y, tooth = {"loose": (30, [(47, 46), (103, 46), (93, 62), (57, 62)]),
                          "gap": (24, [(41, 40), (109, 40), (97.5, 58), (52.5, 58)]),
                          "tight": (16, [(36, 32), (114, 32), (102.5, 50), (47.5, 50)])}[case]
        qp.setPen(QtGui.QPen(PLUG_L, 1))
        qp.setBrush(PLUG)
        qp.drawRect(QtCore.QRectF(20, board_y, 110, 16))
        poly(tooth, PLUG, PLUG_L)
        if case == "loose":
            qp.setPen(QtGui.QPen(RED, 2.5))
            qp.drawLine(P(45, 46), P(55, 62))
            qp.drawLine(P(105, 46), P(95, 62))
        elif case == "gap":
            qp.setPen(QtGui.QPen(BLUE, 1.5))
            qp.drawLine(P(138, 40), P(138, 46))
            qp.drawLine(P(132, 40), P(146, 40))
            qp.drawLine(P(132, 46), P(146, 46))
        else:
            qp.setPen(QtGui.QPen(RED, 2))
            qp.drawLine(P(138, 32), P(138, 46))
        qp.end()
        return pm

    class Card(QtWidgets.QFrame):
        clicked = QtCore.Signal()

        def __init__(self, pm, title, text):
            super().__init__()
            self.setObjectName("fitcard")
            self.setCursor(QtCore.Qt.PointingHandCursor)
            self.setFocusPolicy(QtCore.Qt.StrongFocus)
            v = QtWidgets.QVBoxLayout(self)
            pic = QtWidgets.QLabel()
            pic.setPixmap(pm)
            pic.setAlignment(QtCore.Qt.AlignCenter)
            v.addWidget(pic)
            t = QtWidgets.QLabel("<b>" + title + "</b>")
            d = QtWidgets.QLabel(text)
            d.setWordWrap(True)
            v.addWidget(t)
            v.addWidget(d)
            v.addStretch(1)
            self.set_selected(False)

        def set_selected(self, on):
            self.setStyleSheet("QFrame#fitcard { border: %s; border-radius: 8px; }"
                               % ("2px solid #1f5fbf" if on else "1px solid palette(mid)"))

        def mousePressEvent(self, ev):
            self.clicked.emit()

        def keyPressEvent(self, ev):
            if ev.key() in (QtCore.Qt.Key_Space, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                self.clicked.emit()
            else:
                super().keyPressEvent(ev)

    class GrooveSketch(QtWidgets.QWidget):
        """Cross-section of the test groove (exaggerated)."""

        def __init__(self, depth):
            super().__init__()
            self.depth = depth
            self.setFixedSize(230, 200)

        def paintEvent(self, ev):
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            fg = self.palette().color(QtGui.QPalette.WindowText)
            qp.setPen(QtGui.QPen(BASE_L, 1))
            qp.setBrush(BASE)
            qp.drawRect(QtCore.QRectF(0, 60, 229, 110))
            qp.setBrush(QtGui.QColor(255, 255, 255))
            qp.drawPolygon(QtGui.QPolygonF([P(85, 60), P(145, 60), P(121, 150), P(109, 150)]))
            qp.setPen(QtGui.QPen(BLUE, 1.5))
            qp.drawLine(P(85, 40), P(145, 40))
            qp.drawLine(P(85, 34), P(85, 58))
            qp.drawLine(P(145, 34), P(145, 58))
            qp.drawText(QtCore.QRectF(0, 12, 230, 20), QtCore.Qt.AlignCenter, translate("VInlay", "Width (measure)"))
            qp.setPen(QtGui.QPen(fg, 1))
            qp.drawLine(P(160, 60), P(160, 150))
            qp.drawLine(P(154, 60), P(166, 60))
            qp.drawLine(P(154, 150), P(166, 150))
            qp.drawText(P(168, 110), f"{self.depth:.2f} mm")
            qp.setPen(QtGui.QPen(RED, 2))
            qp.drawLine(P(109, 166), P(121, 166))
            qp.drawText(QtCore.QRectF(0, 172, 230, 20), QtCore.Qt.AlignCenter, translate("VInlay", "Tip"))
            qp.end()

    class MeasureSketch(QtWidgets.QWidget):
        """Top view: push the plug board evenly with two hands, measure in the middle of the edge."""

        def __init__(self):
            super().__init__()
            self.setFixedSize(700, 152)

        @staticmethod
        def _hand(qp, cx, tip, d, thumb=1):
            """Schematic hand, fingers point in direction d (-1 = up, +1 = down), fingertips at tip, thumb on the right (thumb=1) or left (-1)."""
            qp.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1))
            qp.setBrush(QtGui.QColor(236, 214, 196))
            fl = (15, 18, 17, 13)
            for i, L in enumerate(fl):
                x = cx - 10.5 + i * 7
                y0 = tip + (18 - L) if d < 0 else tip - 24
                qp.drawRoundedRect(QtCore.QRectF(x - 3, y0, 6, L + 6), 3, 3)
            py = tip + 14 if d < 0 else tip - 34
            qp.drawRoundedRect(QtCore.QRectF(cx - 14, py, 28, 20), 7, 7)
            ty = py + 4 if d < 0 else py + 6
            qp.drawRoundedRect(QtCore.QRectF(cx + 10 if thumb > 0 else cx - 22, ty, 12, 6), 3, 3)

        @staticmethod
        def _arrow(qp, x, y0, y1, col):
            qp.setPen(QtGui.QPen(col, 2))
            qp.drawLine(P(x, y0), P(x, y1))
            s = 5 if y1 > y0 else -5
            qp.drawLine(P(x, y1), P(x - 4, y1 - s))
            qp.drawLine(P(x, y1), P(x + 4, y1 - s))

        def _panel(self, qp, ox, d, title, tag):
            fg = self.palette().color(QtGui.QPalette.WindowText)
            qp.setPen(fg)
            qp.drawText(QtCore.QRectF(ox, 0, 340, 16), QtCore.Qt.AlignLeft, title)
            top = 22
            qp.setPen(QtGui.QPen(BASE_L, 1))
            qp.setBrush(BASE)
            qp.drawRect(QtCore.QRectF(ox + 5, top, 330, 124))
            py = top + 12 if d < 0 else top + 34
            qp.setPen(QtGui.QPen(PLUG_L, 1))
            qp.setBrush(PLUG)
            qp.drawRect(QtCore.QRectF(ox + 35, py, 270, 56))
            # left hand: thumb on the right, arrow on the left; right hand: thumb on the left, arrow on the right
            for hx, th in ((ox + 70, 1), (ox + 270, -1)):
                ax = hx - 24 * th
                if d < 0:
                    self._hand(qp, hx, py + 56 + 1, -1, th)
                    self._arrow(qp, ax, py + 56 + 30, py + 56 + 6, RED)
                else:
                    self._hand(qp, hx, py - 1, 1, th)
                    self._arrow(qp, ax, py - 30, py - 6, RED)
            mx = ox + 170
            qp.setPen(QtGui.QPen(BLUE, 1.5))
            qp.drawLine(P(mx, top), P(mx, py))
            qp.drawLine(P(mx - 6, top), P(mx + 6, top))
            qp.drawLine(P(mx - 6, py), P(mx + 6, py))
            f = qp.font()
            f.setBold(True)
            qp.setFont(f)
            qp.drawText(QtCore.QRectF(mx + 8, top - 2, 30, py - top + 4), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, tag)
            f.setBold(False)
            qp.setFont(f)

        def paintEvent(self, ev):
            qp = QtGui.QPainter(self)
            qp.setRenderHint(QtGui.QPainter.Antialiasing)
            self._panel(qp, 0, -1, translate("VInlay", "1. Push back evenly, measure a"), "a")
            self._panel(qp, 360, 1, translate("VInlay", "2. Push forward evenly, measure b"), "b")
            qp.end()

    def result_box():
        box = QtWidgets.QFrame()
        box.setObjectName("fitresult")
        box.setStyleSheet("QFrame#fitresult { background: #eef4fc; border: 1px solid #c6d8f3; border-radius: 8px; }"
                          "QFrame#fitresult QLabel { color: #23364f; background: transparent; }")
        return box

    def mm(v):
        return ("\u2212" if v < -5e-4 else "+") + f"{abs(v):.3f} mm"

    class FitAssistant(QtWidgets.QDialog):
        def __init__(self, p, nominal_tip, parent=None):
            super().__init__(parent)
            self.p, self.nominal = p, nominal_tip
            self.T = math.tan(math.radians(p["vbit_angle"]) / 2)
            self.result_fit = self.result_tip = None
            self.only_male = False
            self.case = "loose"
            self.setWindowTitle(translate("VInlay", "V-Inlay - measure and correct the fit"))
            self.resize(780, 780)
            lay = QtWidgets.QVBoxLayout(self)
            self.tabs = QtWidgets.QTabWidget()
            lay.addWidget(self.tabs)
            self.tabs.addTab(self._tab_fit(), translate("VInlay", "How does the plug sit?"))
            self.tabs.addTab(self._tab_tip(), translate("VInlay", "Measure V-bit"))
            foot = QtWidgets.QHBoxLayout()
            self.ck_only = QtWidgets.QCheckBox(translate("VInlay", "Only recompute the plug (the pocket is already milled)"))
            self.ck_only.setChecked(True)
            self.ck_only.setToolTip(translate("VInlay", "The fit adjustment only changes the plug. The pocket job is kept as it is, which saves time. Applies only if nothing else that affects the pocket is changed."))
            foot.addWidget(self.ck_only)
            foot.addStretch(1)
            bc = QtWidgets.QPushButton(translate("VInlay", "Cancel"))
            bc.clicked.connect(self.reject)
            self.bok = QtWidgets.QPushButton()
            self.bok.setDefault(True)
            self.bok.clicked.connect(self._apply)
            foot.addWidget(bc)
            foot.addWidget(self.bok)
            lay.addLayout(foot)
            self.tabs.currentChanged.connect(self._tab_changed)
            self._tab_changed(0)
            self._pick("loose")
            self._update_tip()

        @staticmethod
        def _h(text):
            lab = QtWidgets.QLabel(text)
            f = lab.font()
            f.setBold(True)
            f.setPointSizeF(f.pointSizeF() * 1.1)
            lab.setFont(f)
            return lab

        # ----- How does the plug sit?
        def _tab_fit(self):
            w = QtWidgets.QWidget()
            v = QtWidgets.QVBoxLayout(w)
            v.addWidget(self._h(translate("VInlay", "1. What do you see when you put the plug in?")))
            row = QtWidgets.QHBoxLayout()
            self.cards = {}
            for key, title, text in (
                    ("loose", translate("VInlay", "Rim rests, play"),
                     translate("VInlay", "The plug sinks in all the way and can be moved sideways.")),
                    ("gap", translate("VInlay", "Sits, rim does not rest"),
                     translate("VInlay", "No play. A gap remains between the rim and the base board.")),
                    ("tight", translate("VInlay", "Does not go in all the way"),
                     translate("VInlay", "The plug jams at the top, the rim stands far above."))):
                c = Card(case_pixmap(key), title, text)
                c.clicked.connect(lambda k=key: self._pick(k))
                self.cards[key] = c
                row.addWidget(c, 1)
            v.addLayout(row)
            v.addWidget(self._h(translate("VInlay", "2. Measure")))
            self.stack = QtWidgets.QStackedWidget()
            # play
            pg = QtWidgets.QWidget()
            pl = QtWidgets.QVBoxLayout(pg)
            pl.setContentsMargins(0, 0, 0, 0)
            lab = QtWidgets.QLabel(translate("VInlay", "Total play in X and in Y: push the plug board all the way to one side and to the other and measure the difference. Push it evenly at both ends so that it does not turn, and measure in the middle of the edge."))
            lab.setWordWrap(True)
            pl.addWidget(lab)
            pl.addWidget(MeasureSketch(), 0, QtCore.Qt.AlignLeft)
            cap = QtWidgets.QLabel(translate("VInlay", "Play Y = b - a, measured from the edge of the plug board to the edge of the base board. For X the same way: push at both short sides, measure in the middle of the short edge."))
            cap.setWordWrap(True)
            cap.setEnabled(False)
            pl.addWidget(cap)
            prow = QtWidgets.QHBoxLayout()
            self.sp_play_x, self.sp_play_y = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
            for axis, sp in (("X", self.sp_play_x), ("Y", self.sp_play_y)):
                sp.setRange(0, 5)
                sp.setDecimals(2)
                sp.setSingleStep(0.01)
                sp.setSuffix(" mm")
                sp.valueChanged.connect(self._update)
                prow.addWidget(QtWidgets.QLabel(axis))
                prow.addWidget(sp)
            prow.addStretch(1)
            pl.addLayout(prow)
            pl.addStretch(1)
            self.stack.addWidget(pg)
            # gap at the rim
            pg = QtWidgets.QWidget()
            pl = QtWidgets.QVBoxLayout(pg)
            pl.setContentsMargins(0, 0, 0, 0)
            lab = QtWidgets.QLabel(translate("VInlay", "Gap between the milled rim of the plug board and the base board (feeler gauge). Planned: {s:.2f} mm.").format(s=self.p["surface_gap"]))
            lab.setWordWrap(True)
            pl.addWidget(lab)
            self.sp_gap = QtWidgets.QDoubleSpinBox()
            self.sp_gap.setRange(0, 10)
            self.sp_gap.setDecimals(2)
            self.sp_gap.setSingleStep(0.05)
            self.sp_gap.setSuffix(" mm")
            self.sp_gap.setValue(self.p["surface_gap"])
            self.sp_gap.valueChanged.connect(self._update)
            pl.addWidget(self.sp_gap, 0, QtCore.Qt.AlignLeft)
            pl.addStretch(1)
            self.stack.addWidget(pg)
            # jams
            lab = QtWidgets.QLabel(translate("VInlay", "Nothing to measure. The plug is made smaller in small steps: +{st:.2f} mm per try. Tip: first check the tip under \"Measure V-bit\".").format(st=FIT_STEP))
            lab.setWordWrap(True)
            lab.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
            self.stack.addWidget(lab)
            self.stack.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum)
            v.addWidget(self.stack)
            box = result_box()
            bl = QtWidgets.QHBoxLayout(box)
            left = QtWidgets.QVBoxLayout()
            left.addWidget(QtWidgets.QLabel(translate("VInlay", "New fit adjustment")))
            self.lb_fit = QtWidgets.QLabel()
            f = self.lb_fit.font()
            f.setPointSizeF(f.pointSizeF() * 2.0)
            f.setBold(True)
            self.lb_fit.setFont(f)
            left.addWidget(self.lb_fit)
            left.addWidget(QtWidgets.QLabel(translate("VInlay", "previously {v}").format(v=mm(self.p["fit_adjust"]))))
            bl.addLayout(left)
            right = QtWidgets.QVBoxLayout()
            self.lb_e1, self.lb_e2, self.lb_fx = QtWidgets.QLabel(), QtWidgets.QLabel(), QtWidgets.QLabel()
            self.lb_warn = QtWidgets.QLabel()
            self.lb_warn.setWordWrap(True)
            self.lb_warn.setStyleSheet("color: #a33a00;")
            for lab in (self.lb_e1, self.lb_e2, self.lb_fx):
                lab.setWordWrap(True)
                lab.setMinimumHeight(lab.fontMetrics().lineSpacing() * 2)
                right.addWidget(lab)
            right.addWidget(self.lb_warn)
            bl.addLayout(right, 1)
            v.addWidget(box)
            v.addStretch(1)
            return w

        def _pick(self, case):
            self.case = case
            for k, c in self.cards.items():
                c.set_selected(k == case)
            self.stack.setCurrentIndex(("loose", "gap", "tight").index(case))
            self._update()

        def _update(self, *_):
            p, T = self.p, self.T
            old, a2 = p["fit_adjust"], p["vbit_angle"] / 2
            if self.case == "loose":
                fit = fit_from_play(p, min(self.sp_play_x.value(), self.sp_play_y.value()))
                e1 = translate("VInlay", "The plug becomes {v:.3f} mm larger per side.").format(v=old - fit)
                e2 = translate("VInlay", "It then sits at about the planned depth, the rim about {s:.2f} mm above the base board.").format(s=p["surface_gap"])
                fx = translate("VInlay", "Calculation: previous - (smaller play/2 + {r:.2f} x tan {a:g}° + {res:.2f})").format(
                    r=min(p["surface_gap"], p["glue_gap"]), a=a2, res=FIT_RESERVE)
            elif self.case == "gap":
                fit = fit_from_gap(p, self.sp_gap.value())
                e = fit - old
                e1 = (translate("VInlay", "The plug becomes {v:.3f} mm larger per side.") if e < 0 else
                      translate("VInlay", "The plug becomes {v:.3f} mm smaller per side.")).format(v=abs(e))
                e2 = translate("VInlay", "The rim then sits {s:.2f} mm above the base board, as planned.").format(s=p["surface_gap"])
                fx = translate("VInlay", "Calculation: previous + (measured gap - {s:.2f}) x tan {a:g}°").format(s=p["surface_gap"], a=a2)
            else:
                fit = old + FIT_STEP
                e1 = translate("VInlay", "The plug becomes {v:.3f} mm smaller per side.").format(v=FIT_STEP)
                e2 = translate("VInlay", "It sinks about {z:.2f} mm deeper.").format(z=FIT_STEP / T)
                fx = translate("VInlay", "Calculation: previous + {st:.2f} (one step)").format(st=FIT_STEP)
            warn = ""
            if self.case == "loose":
                px, py = self.sp_play_x.value(), self.sp_play_y.value()
                if abs(px - py) > 0.15:
                    warn = translate("VInlay", "X and Y differ a lot. The calculation uses the smaller value, so that the plug goes in in both directions. Measure again without turning the board; if the difference stays, check the axis with the larger play (backlash, lost steps).")
                elif min(px, py) > 0.3:
                    warn = translate("VInlay", "Very large play: a wrong tip alone hardly explains this. Before milling a new plug, check the backlash of the axes, lost steps, and whether pocket and plug were milled with the same settings.")
            self.lb_warn.setText(warn)
            self.lb_warn.setVisible(bool(warn))
            self.new_fit = max(-1.0, min(1.0, fit))
            self.lb_fit.setText(mm(self.new_fit))
            self.lb_e1.setText(e1)
            self.lb_e2.setText(e2)
            self.lb_fx.setText(fx)

        # ----- Measure the V-bit
        def _tab_tip(self):
            w = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(w)
            v = QtWidgets.QVBoxLayout()
            h.addLayout(v, 1)
            v.addWidget(self._h(translate("VInlay", "1. Mill a test groove")))
            lab = QtWidgets.QLabel(translate("VInlay", "A straight groove, {l:g} mm long and exactly {d:.2f} mm deep, with the V-bit of the inlay. On a scrap piece: origin at its front left corner, Z0 on the surface, set the same way as for the inlay.").format(l=GROOVE_LEN, d=GROOVE_DEPTH))
            lab.setWordWrap(True)
            v.addWidget(lab)
            b = QtWidgets.QPushButton(translate("VInlay", "Create test job \"V-bit test groove\""))
            b.clicked.connect(self._make_job)
            v.addWidget(b, 0, QtCore.Qt.AlignLeft)
            v.addWidget(self._h(translate("VInlay", "2. Measure the width at the top")))
            lab = QtWidgets.QLabel(translate("VInlay", "Width of the groove at the surface, with a caliper or a loupe with a scale."))
            lab.setWordWrap(True)
            v.addWidget(lab)
            row = QtWidgets.QHBoxLayout()
            self.sp_w = QtWidgets.QDoubleSpinBox()
            self.sp_w.setRange(0, 20)
            self.sp_w.setDecimals(2)
            self.sp_w.setSingleStep(0.01)
            self.sp_w.setSuffix(" mm")
            w0 = self.nominal + 2 * GROOVE_DEPTH * self.T
            self.sp_w.setValue(round(w0, 2))
            self.sp_w.valueChanged.connect(self._update_tip)
            row.addWidget(self.sp_w)
            hint = QtWidgets.QLabel(translate("VInlay", "calculated with a {t:.2f} mm tip: {w:.2f} mm").format(t=self.nominal, w=w0))
            hint.setEnabled(False)
            row.addWidget(hint)
            row.addStretch(1)
            v.addLayout(row)
            box = result_box()
            bl = QtWidgets.QVBoxLayout(box)
            bl.addWidget(QtWidgets.QLabel(translate("VInlay", "Effective tip (incl. runout)")))
            self.lb_tip = QtWidgets.QLabel()
            f = self.lb_tip.font()
            f.setPointSizeF(f.pointSizeF() * 2.0)
            f.setBold(True)
            self.lb_tip.setFont(f)
            bl.addWidget(self.lb_tip)
            bl.addWidget(QtWidgets.QLabel(translate("VInlay", "previously {t:.2f} mm, calculation: width - 2 x {d:.2f} x tan {a:g}°").format(
                t=self.nominal, d=GROOVE_DEPTH, a=self.p["vbit_angle"] / 2)))
            self.lb_tip_e = QtWidgets.QLabel()
            self.lb_tip_e.setWordWrap(True)
            self.lb_tip_e.setMinimumHeight(self.lb_tip_e.fontMetrics().lineSpacing() * 3)
            bl.addWidget(self.lb_tip_e)
            v.addWidget(box)
            v.addStretch(1)
            side = QtWidgets.QVBoxLayout()
            side.addWidget(GrooveSketch(GROOVE_DEPTH))
            note = QtWidgets.QLabel(translate("VInlay", "The sketch is exaggerated. With a narrow V-bit the groove is only about half a millimetre wide."))
            note.setWordWrap(True)
            note.setFixedWidth(230)
            side.addWidget(note)
            side.addStretch(1)
            h.addLayout(side)
            return w

        def _update_tip(self, *_):
            tip = tip_from_groove(self.p, self.sp_w.value())
            self.new_tip = tip
            self.lb_tip.setText(f"{tip:.2f} mm")
            dt = tip - self.nominal
            if dt > 0.005:
                t = translate("VInlay", "The tip is {d:.2f} mm wider. Both boards are milled correctly with it from now on; without it the plug would sink {z:.2f} mm too deep.").format(d=dt, z=dt / self.T)
            elif dt < -0.005:
                t = translate("VInlay", "The tip is {d:.2f} mm narrower. Without the correction the plug would sit {z:.2f} mm too high.").format(d=-dt, z=-dt / self.T)
            else:
                t = translate("VInlay", "Matches the specification, nothing to change.")
            self.lb_tip_e.setText(t)

        def _make_job(self):
            doc = App.ActiveDocument or App.newDocument("Inlay")
            doc.openTransaction("V-Inlay test groove")
            try:
                job = make_groove_job(doc, self.p)
            except Exception as e:
                doc.abortTransaction()
                QtWidgets.QMessageBox.critical(self, "V-Inlay", translate("VInlay", "Error: {e}").format(e=e))
                return
            doc.commitTransaction()
            QtWidgets.QMessageBox.information(self, "V-Inlay", translate("VInlay", "The job \"{job}\" was created. Post-process it like the inlay jobs. Origin: front left corner of the scrap piece, Z0 on its surface.").format(job=job.Label))

        # ----- Buttons
        def _tab_changed(self, i):
            self.ck_only.setVisible(i == 0)
            self.bok.setText(translate("VInlay", "Apply") if i == 0 else translate("VInlay", "Apply tip"))

        def _apply(self):
            if self.tabs.currentIndex() == 0:
                self.result_fit = round(self.new_fit, 3)
                self.only_male = self.ck_only.isChecked()
            else:
                self.result_tip = round(self.new_tip, 3)
            self.accept()

    return FitAssistant


def short_info(p, d):
    warn = (translate("VInlay", "\nNote: corner radius smaller than the V-bit allows - {r:.2f} mm is used.").format(r=d['corner_r'])
            if d.get("corner_r_clamped") else "")
    return warn.lstrip("\n") + ("\n" if warn else "") + (translate("VInlay", "V-bit width at top: pocket {wd:.3f} mm, plug {wh:.3f} mm   |   corner radius {r:.2f} mm\nV-bit stepover {so:.0f} % (auto {sa} %), max. ridge {rg:.2f} mm").format(wd=d['wD'], wh=d['wH'], r=d['corner_r'], so=d['stepover_v'], sa=d['stepover_v_auto'], rg=max(d['ridge_f'], d['ridge_m'])))


def load_prefs():
    try:
        v = json.loads(App.ParamGet(PREF_PATH).GetString("last", "{}"))
    except Exception:
        v = {}
    p = dict(DEFAULTS)
    p.update({k: v[k] for k in v if k in DEFAULTS})
    if not p.get("vbit_tip_measured_for"):
        p["vbit_tip_measured"] = 0.0    # saved by 0.3.1 or older: not known which V-bit it was measured with
    return p


def save_prefs(p):
    App.ParamGet(PREF_PATH).SetString("last", json.dumps({k: p[k] for k in DEFAULTS if k in p}))


def make_dialog(params=None, update=False, svg_fallback=None):
    """svg_fallback: copy of the SVG stored in the document, shown when the original file is missing."""
    from PySide import QtCore, QtWidgets

    class VInlayDialog(QtWidgets.QDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle(translate("VInlay", "Edit V-Inlay") if update else translate("VInlay", "Create V-Inlay"))
            self.p = dict(params) if params else load_prefs()
            self.vlib = library_tools("vbit")
            self.elib = library_tools("endmill")
            self.chip, self.chip_hint, self._chip_busy = {}, {}, False
            self.chip_target = {}      # sfx -> (chip load, from the library?)
            self.w = {}
            lay = QtWidgets.QVBoxLayout(self)
            top = QtWidgets.QHBoxLayout()
            lay.addLayout(top)
            tabs = QtWidgets.QTabWidget()
            top.addWidget(tabs)
            right = QtWidgets.QVBoxLayout()
            top.addLayout(right)
            self.sketch = _sketch_class()()
            self._focus_key = None
            self.mirror = {}
            self.derived = {}
            self.legend_rows = []
            ttl = QtWidgets.QLabel(translate("VInlay", "Inlay settings"))
            ft = ttl.font()
            ft.setBold(True)
            ft.setPointSizeF(ft.pointSizeF() * 1.25)
            ttl.setFont(ft)
            right.addWidget(ttl)
            panel = QtWidgets.QHBoxLayout()
            panel.addWidget(self.sketch, 1)
            panel.addWidget(self._legend())
            right.addLayout(panel, 1)
            tabs.addTab(self._tab_inlay(), translate("VInlay", "Logo and inlay"))
            tabs.addTab(self._tab_tools(), translate("VInlay", "Tools"))
            tabs.addTab(self._tab_boards(), translate("VInlay", "Boards and holes"))
            tabs.addTab(self._tab_out(), translate("VInlay", "Output"))
            self.info = QtWidgets.QLabel()
            self.info.setWordWrap(True)
            right.addWidget(self.info)
            bb = QtWidgets.QDialogButtonBox()
            self.btn_ok = bb.addButton(translate("VInlay", "Update") if update else translate("VInlay", "Create"), QtWidgets.QDialogButtonBox.AcceptRole)
            bb.addButton(translate("VInlay", "Cancel"), QtWidgets.QDialogButtonBox.RejectRole)
            btn_def = bb.addButton(translate("VInlay", "Defaults"), QtWidgets.QDialogButtonBox.ResetRole)
            bb.accepted.connect(self.accept)
            bb.rejected.connect(self.reject)
            btn_def.clicked.connect(self.reset)
            lay.addWidget(bb)
            self.resize(1280, 720)
            if params or App.ParamGet(PREF_PATH).GetString("last", ""):
                self.set_values(self.p)
            else:
                self.reset()

        def _legend(self):
            """Input fields right at the dimensions of the sketch, computed values next to it on the right."""
            inputs = [
                ("D", "depth", (0.2, 20, 2, 0.1, "mm"), False, ""),
                ("s", "surface_gap", (0, 10, 2, 0.05, "mm"), False, ""),
                ("g", "glue_gap", (0, 10, 2, 0.05, "mm"), False, translate("VInlay", "g  glue gap")),
                ("fit", "fit_adjust", (-1, 1, 3, 0.01, "mm"), False, translate("VInlay", "Fit adjustment")),
                ("a", "vbit_angle", (5, 150, 1, 5, "\u00b0"), True, translate("VInlay", "α  V-bit angle")),
                ("tip", "vbit_tip", (0, 5, 3, 0.05, "mm"), True, translate("VInlay", "V-bit tip")),
            ]
            tips = {"g": translate("VInlay", "Glue gap: distance plug tip - pocket floor"),
                    "s": translate("VInlay", "Surface gap: distance plug board - base board"),
                    "D": translate("VInlay", "Depth of the pocket in the base board"),
                    "fit": translate("VInlay", "+ = plug smaller all round (looser), - = tighter"),
                    "a": translate("VInlay", "Tip angle of the V-bit (also in the Tools tab)"),
                    "tip": translate("VInlay", "Width of the V-bit tip (also in the Tools tab)")}
            for tag, key, spec, mirror, label in inputs:
                lo, hi, dec, step, suf = spec
                if mirror:
                    val = QtWidgets.QDoubleSpinBox()
                    val.setRange(lo, hi)
                    val.setDecimals(dec)
                    val.setSingleStep(step)
                    val.setSuffix(" " + suf)
                    val.setProperty("vinlay_key", key)
                    val.installEventFilter(self)
                    if val.lineEdit():
                        val.lineEdit().setProperty("vinlay_key", key)
                        val.lineEdit().installEventFilter(self)
                    self.mirror[key] = val
                    val.valueChanged.connect(lambda v, k=key: self._mirror_changed(k, v))
                else:
                    val = self._spin(key, *spec)
                val.setToolTip(tips.get(tag, ""))
                self.sketch.add_input(tag, val, label)
            self.btn_fit = QtWidgets.QPushButton(translate("VInlay", "Measure and correct ..."))
            self.btn_fit.setToolTip(translate("VInlay", "Plug too loose or too tight? Measure it and let the add-on compute the fit adjustment. The tip of the V-bit can be measured there as well."))
            self.btn_fit.clicked.connect(self._open_fit_assistant)
            self.sketch.add_side("fit", self.btn_fit)
            # computed values
            box = QtWidgets.QWidget()
            box.setFixedWidth(250)
            outer = QtWidgets.QVBoxLayout(box)
            outer.addStretch(1)
            title = QtWidgets.QLabel(translate("VInlay", "<b>Calculated</b>"))
            outer.addWidget(title)
            g = QtWidgets.QGridLayout()
            outer.addLayout(g)
            outer.addStretch(1)
            g.setColumnStretch(1, 1)
            rows = [("t", translate("VInlay", "Insertion depth = D - g")), ("h", translate("VInlay", "Plug height = t + s")), ("o", translate("VInlay", "Plug smaller per side"))]
            for r, (tag, text) in enumerate(rows):
                lt = QtWidgets.QLabel(tag)
                f = lt.font()
                f.setItalic(True)
                f.setPointSizeF(f.pointSizeF() * 1.15)
                lt.setFont(f)
                lt.setFixedWidth(18)
                ln = QtWidgets.QLabel(text)
                val = QtWidgets.QLabel("-")
                val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                g.addWidget(lt, r, 0)
                g.addWidget(ln, r, 1)
                g.addWidget(val, r, 2)
                self.derived[tag] = val
                self.legend_rows.append((tag, lt, ln, val))
                self.derived_text = getattr(self, "derived_text", {})
                self.derived_text[tag] = ln
            return box

        def _mirror_changed(self, key, v):
            w = self.w.get(key)
            if w is not None and abs(w.value() - v) > 1e-9:
                w.setValue(v)

        def _sync_mirrors(self):
            for key, m in self.mirror.items():
                w = self.w.get(key)
                if w is None:
                    continue
                m.blockSignals(True)
                m.setValue(w.value())
                m.blockSignals(False)
                m.setEnabled(w.isEnabled())

        def _highlight(self, key):
            tags = SKETCH_AFFECTS.get(key, set())
            for tag, lt, ln, val in self.legend_rows:
                on = tag in tags
                st = "color: rgb(232,89,12); font-weight: bold;" if on else ""
                lt.setStyleSheet(st)
                ln.setStyleSheet(st)
                if isinstance(val, QtWidgets.QLabel):
                    val.setStyleSheet(st)

        # ---------- Building blocks
        def _spin(self, key, lo, hi, dec, step, suffix="", special=None):
            s = QtWidgets.QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setDecimals(dec)
            s.setSingleStep(step)
            if suffix:
                s.setSuffix(" " + suffix)
            if special:
                s.setSpecialValueText(special)
            s.valueChanged.connect(self.update_info)
            s.valueChanged.connect(lambda _=None, k=key: self._set_focus(k))
            s.setProperty("vinlay_key", key)
            s.installEventFilter(self)
            if s.lineEdit():
                s.lineEdit().setProperty("vinlay_key", key)
                s.lineEdit().installEventFilter(self)
            self.w[key] = s
            return s

        def _set_focus(self, key):
            self._focus_key = key
            if hasattr(self, "top"):
                self.top.set_focus(key)
            if hasattr(self, "stock"):
                self.stock.set_focus(key)
            if hasattr(self, "clear_sketch"):
                self.clear_sketch.set_focus(key)
            if hasattr(self, "sketch"):
                self.sketch.set_focus(key)
            if hasattr(self, "legend_rows"):
                self._highlight(key)

        def eventFilter(self, obj, ev):
            key = obj.property("vinlay_key")
            if key:
                et = ev.type()
                if et == QtCore.QEvent.FocusIn:
                    self._set_focus(key)
                elif et == QtCore.QEvent.Enter and hasattr(self, "sketch"):
                    self.sketch.set_focus(key)
                    if hasattr(self, "top"):
                        self.top.set_focus(key)
                    if hasattr(self, "stock"):
                        self.stock.set_focus(key)
                    self._highlight(key)
                elif et == QtCore.QEvent.Leave and hasattr(self, "sketch"):
                    self.sketch.set_focus(self._focus_key)
                    if hasattr(self, "top"):
                        self.top.set_focus(self._focus_key)
                    if hasattr(self, "stock"):
                        self.stock.set_focus(self._focus_key)
                    self._highlight(self._focus_key)
            return False

        def _tab_inlay(self):
            w = QtWidgets.QWidget()
            f = QtWidgets.QFormLayout(w)
            self.rb_svg = QtWidgets.QRadioButton(translate("VInlay", "SVG file"))
            self.rb_sel = QtWidgets.QRadioButton(translate("VInlay", "Selected objects"))
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.rb_svg)
            row.addWidget(self.rb_sel)
            f.addRow(translate("VInlay", "Source"), row)
            self.ed_svg = QtWidgets.QLineEdit()
            b = QtWidgets.QPushButton("...")
            b.clicked.connect(self.pick_svg)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.ed_svg)
            row.addWidget(b)
            f.addRow("SVG", row)
            self.lb_size = QtWidgets.QLabel("")
            f.addRow("", self.lb_size)
            sp = self._spin("scale_pct", 1, 2000, 2, 1, "%")
            sp.setToolTip(translate("VInlay", "Size of the logo in percent of the original size in the SVG file. On the right you see how large the logo becomes."))
            self.lb_result = QtWidgets.QLabel("")
            row = QtWidgets.QHBoxLayout()
            row.addWidget(sp)
            row.addWidget(self.lb_result, 1)
            f.addRow(translate("VInlay", "Logo size"), row)
            self.top = _top_sketch_class()()
            sr = self._spin("corner_r", 0, 10, 2, 0.05, "mm", translate("VInlay", "as V-bit"))
            sr.setToolTip(translate("VInlay", "Rounding of all corners in the logo. It cannot be smaller than the V-bit allows (half the V-bit width at the surface). Larger values round the logo further: softer shapes, more robust fit, fewer fine details."))
            self.top.add_input("r", sr)
            f.addRow(self.top)
            self.lb_detail = QtWidgets.QLabel("")
            self.lb_detail.setWordWrap(True)
            f.addRow(self.lb_detail)
            return w

        # tool groups: kind -> (combo key, diameter key, suffix of the cutting values)
        TOOL_KEYS = {"vbit": ("vbit_combo", None, "v"), "endmill": ("clear_combo", "clear_d", "c"),
                     "endmill_m": ("clear_m_combo", "clear_d_m", "cm")}

        def _tool_group(self, title, kind, lib):
            combo_key, diam_key, sfx = self.TOOL_KEYS[kind]
            g = QtWidgets.QGroupBox(title)
            f = QtWidgets.QFormLayout(g)
            cb = QtWidgets.QComboBox()
            cb.addItem(translate("VInlay", "Custom values"), "")
            for i, lab, pr in lib:
                cb.addItem(lab, i)
            cb.currentIndexChanged.connect(lambda _=None, k=kind: self.tool_changed(k))
            self.w[combo_key] = cb
            f.addRow(translate("VInlay", "Tool"), cb)
            if kind == "vbit":
                f.addRow(translate("VInlay", "Tip angle"), self._spin("vbit_angle", 5, 150, 1, 5, "\u00b0"))
                f.addRow(translate("VInlay", "Tip width"), self._spin("vbit_tip", 0, 5, 3, 0.05, "mm"))
                tm = self._spin("vbit_tip_measured", 0, 5, 3, 0.01, "mm", translate("VInlay", "not measured"))
                tm.setToolTip(translate("VInlay", "Effective tip from the test groove (Measure and correct ... > Measure V-bit). Replaces the tip width in the calculation, also for tools from the library. It belongs to this V-bit: choosing another one or changing its values resets it. 0 = not measured."))
                tm.valueChanged.connect(self._measured_changed)
                f.addRow(translate("VInlay", "Measured tip"), tm)
                f.addRow(translate("VInlay", "Shank diameter"), self._spin("vbit_shank", 0.5, 25, 3, 0.1, "mm"))
                for k in ("vbit_angle", "vbit_tip", "vbit_shank"):
                    self.w[k].valueChanged.connect(self._check_measured)
            else:
                f.addRow(translate("VInlay", "Diameter"), self._spin(diam_key, 0.5, 50, 2, 0.5, "mm"))
            fl = self._spin("flutes_" + sfx, 1, 8, 0, 1, "")
            fl.setToolTip(translate("VInlay", "Number of cutting edges. Comes from the tool library if it is stored there."))
            fl.valueChanged.connect(lambda _=None, x=sfx: self._apply_chip_target(x))
            f.addRow(translate("VInlay", "Flutes"), fl)
            rp = self._spin("rpm_" + sfx, 0, 60000, 0, 1000, translate("VInlay", "rpm"))
            rp.valueChanged.connect(lambda _=None, x=sfx: self._apply_chip_target(x))
            f.addRow(translate("VInlay", "Spindle speed"), rp)
            fd = self._spin("feed_" + sfx, 1, 20000, 0, 50, "mm/min")
            fd.valueChanged.connect(lambda _=None, x=sfx: self._feed_edited(x))
            f.addRow(translate("VInlay", "Feed rate"), fd)
            # chip load: computed from the feed; entering it sets the feed
            ch = QtWidgets.QDoubleSpinBox()
            ch.setRange(0, 2)
            ch.setDecimals(3)
            ch.setSingleStep(0.005)
            ch.setSuffix(" " + translate("VInlay", "mm/tooth"))
            ch.setToolTip(translate("VInlay", "Chip load = feed rate / (spindle speed x flutes). Entering a value "
                                              "sets the feed rate. Too small a chip load burns the wood and dulls "
                                              "the cutter, too large a chip load breaks it."))
            ch.valueChanged.connect(lambda v, x=sfx: self._chip_edited(x, v))
            self.chip[sfx] = ch
            hint = QtWidgets.QLabel("")
            hint.setStyleSheet("color: gray;")
            self.chip_hint[sfx] = hint
            row = QtWidgets.QHBoxLayout()
            row.addWidget(ch)
            row.addWidget(hint, 1)
            f.addRow(translate("VInlay", "Chip load"), row)
            f.addRow(translate("VInlay", "Plunge rate"), self._spin("plunge_" + sfx, 1, 5000, 0, 10, "mm/min"))
            f.addRow(translate("VInlay", "Step down"), self._spin("stepdown_" + sfx, 0.05, 20, 2, 0.1, "mm"))
            f.addRow(translate("VInlay", "Stepover"), self._spin("stepover_" + sfx, 0, 100, 0, 1, "%", translate("VInlay", "automatic") if kind == "vbit" else None))
            return g

        def _chip_edited(self, sfx, v):
            """Chip load entered: stays fixed, the feed follows spindle speed and flutes."""
            if self._chip_busy or v <= 0:
                return
            self.chip_target[sfx] = (v, False)
            self._apply_chip_target(sfx)

        def _apply_chip_target(self, sfx):
            if self._chip_busy or getattr(self, "_auto_feed", False) or getattr(self, "_loading", False) \
                    or sfx not in self.chip_target:
                return
            feed = self.chip_target[sfx][0] * self.w["rpm_" + sfx].value() * self.w["flutes_" + sfx].value()
            if feed > 0:
                self._auto_feed = True
                try:
                    self.w["feed_" + sfx].setValue(feed)
                finally:
                    self._auto_feed = False
                self.update_info()

        def _feed_edited(self, sfx):
            # feed changed by hand: then it counts, no longer the fixed chip load
            if not getattr(self, "_auto_feed", False) and not getattr(self, "_loading", False):
                self.chip_target.pop(sfx, None)

        def _update_chips(self):
            self._chip_busy = True
            try:
                for sfx, ch in self.chip.items():
                    c = chipload(self.w["feed_" + sfx].value(), self.w["rpm_" + sfx].value(), self.w["flutes_" + sfx].value())
                    if not ch.hasFocus():
                        ch.setValue(c)
                    hint = self.chip_hint[sfx]
                    lib = sfx in self.chip_target and self.chip_target[sfx][1]
                    if sfx == "v":
                        hint.setText(translate("VInlay", "from tool library") if lib else "")
                        continue
                    lo, hi = chipload_range(self.w["clear_d" if sfx == "c" else "clear_d_m"].value())
                    txt = translate("VInlay", "usual in wood: {a:.2f}-{b:.2f}").format(a=lo, b=hi)
                    if lib:
                        txt = translate("VInlay", "from tool library") + ", " + txt
                    if c < lo * 0.7:
                        txt += "  " + translate("VInlay", "(low: risk of burning)")
                    elif c > hi * 1.3:
                        txt += "  " + translate("VInlay", "(high)")
                    hint.setText(txt)
            finally:
                self._chip_busy = False

        def _tab_tools(self):
            w = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(w)
            lay.addWidget(self._tool_group(translate("VInlay", "V-bit (walls and remaining areas)"), "vbit", self.vlib))
            chk = QtWidgets.QCheckBox(translate("VInlay", "Also use a clearing tool"))
            chk.setToolTip(translate("VInlay", "An end mill clears large areas quickly, the V-bit then only cuts the walls and the narrow spots."))
            self.w["use_clear"] = chk
            lay.addWidget(chk)
            self.clear_sketch = _clear_sketch_class()()
            lay.addWidget(self._est_box())
            self.clear_sketch.setFixedHeight(300)
            lay.addWidget(self.clear_sketch)
            grp = self._tool_group(translate("VInlay", "Clearing tool (end mill)"), "endmill", self.elib)
            lay.addWidget(grp)
            same = QtWidgets.QCheckBox(translate("VInlay", "Same clearing tool for pocket and plug"))
            same.setToolTip(translate("VInlay", "Uncheck to use a different end mill for the plug, e.g. a larger one "
                                                "for the large area around the logo."))
            self.w["clear_same"] = same
            lay.addWidget(same)
            grp_m = self._tool_group(translate("VInlay", "Clearing tool for the plug (end mill)"), "endmill_m", self.elib)
            lay.addWidget(grp_m)
            lay.addStretch(1)
            chk.toggled.connect(self._clear_visibility)
            same.toggled.connect(self._clear_visibility)
            chk.toggled.connect(self.update_info)
            same.toggled.connect(self.update_info)
            self.clear_group, self.clear_group_m = grp, grp_m
            self._clear_visibility()
            sa = QtWidgets.QScrollArea()
            sa.setWidgetResizable(True)
            sa.setFrameShape(QtWidgets.QFrame.NoFrame)
            sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            sa.setWidget(w)
            return sa

        def _clear_visibility(self, *_):
            use = self.w["use_clear"].isChecked()
            same = self.w["clear_same"].isChecked()
            self.clear_group.setVisible(use)
            self.w["clear_same"].setVisible(use)
            self.clear_group_m.setVisible(use and not same)
            self.clear_group.setTitle(translate("VInlay", "Clearing tool (end mill)") if same else
                                      translate("VInlay", "Clearing tool for the pocket (end mill)"))

        def _est_box(self):
            g = QtWidgets.QGroupBox(translate("VInlay", "Estimated machining time (approx.)"))
            gl = QtWidgets.QGridLayout(g)
            for c, txt in enumerate(("", translate("VInlay", "Pocket"), translate("VInlay", "Plug"), translate("VInlay", "Total"))):
                lb = QtWidgets.QLabel(f"<b>{txt}</b>" if txt else "")
                lb.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                gl.addWidget(lb, 0, c)
            self.est = {}
            for r, (uc, txt) in enumerate(((True, translate("VInlay", "With end mill")), (False, translate("VInlay", "V-bit only"))), 1):
                row = [QtWidgets.QLabel(txt)] + [QtWidgets.QLabel("-") for _ in range(3)]
                for c, lb in enumerate(row):
                    if c:
                        lb.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                    gl.addWidget(lb, r, c)
                self.est[uc] = row
            self.est_note = QtWidgets.QLabel("")
            self.est_note.setWordWrap(True)
            self.est_note.setStyleSheet("color: gray;")
            gl.addWidget(self.est_note, 3, 0, 1, 4)
            gl.setColumnStretch(0, 1)
            self._est_cache = (None, None)
            self._est_timer = QtCore.QTimer(self)
            self._est_timer.setSingleShot(True)
            self._est_timer.timeout.connect(self._run_estimate)
            return g

        @staticmethod
        def _fmt_min(m):
            m = int(round(m / 5.0) * 5) if m >= 15 else max(1, int(round(m)))
            return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"

        def _est_geom(self):
            if self.rb_sel.isChecked():
                return None
            g = getattr(self.top, "geom", None) if hasattr(self, "top") else None
            return None if g is None or g.is_empty else g

        def _run_details(self):
            if not hasattr(self, "lb_detail"):
                return
            g = self._est_geom()
            if g is None:
                self.top.set_changes([], [])
                self.lb_detail.setText("")
                return
            try:
                p = effective(self.values())
                d = derive(p)
                key = (geom_key(g), round(p["width"], 3), round(d["corner_r"], 4), round(p["vbit_tip"], 4),
                       round(p["depth"], 4), round(d["h"], 4))
                if getattr(self, "_detail_key", None) != key:
                    self._detail_key = key
                    self._detail = detail_changes(g, p, d)
                    self._hint = None
                    if self._detail[0] or self._detail[1]:
                        self._start_hint(key, g, p, d)
            except Exception:
                return
            self._show_details()

        def _start_hint(self, key, g, p, d):
            """Searches the required size / V-bit in the background (takes a few seconds)."""
            import threading
            box_ = {}

            def work():
                try:
                    box_["res"] = detail_hints(g, p, d)
                except Exception:
                    box_["res"] = (None, None, None)
            th = threading.Thread(target=work, daemon=True)
            th.start()

            def poll():
                if getattr(self, "_closed", False):
                    return
                if th.is_alive():
                    QtCore.QTimer.singleShot(200, poll)
                elif getattr(self, "_detail_key", None) == key:
                    self._hint = box_.get("res", (None, None, None))
                    self._show_details()
            QtCore.QTimer.singleShot(200, poll)

        def _show_details(self):
            cut, fill = self._detail
            self.top.set_changes(cut, fill)
            if not cut and not fill:
                self.lb_detail.setStyleSheet("color: #2e7d32;")
                self.lb_detail.setText(translate("VInlay", "All details of the graphic can be cut with this V-bit."))
                return
            parts = []
            if cut:
                parts.append(translate("VInlay", "{n} spot(s) are too fine for the V-bit and are cut away (red, {a:.1f} mm²).").format(
                    n=len(cut), a=sum(q.area for q in cut)))
            if fill:
                parts.append(translate("VInlay", "{n} gap(s) are narrower than the V-bit and are filled (blue, {a:.1f} mm²).").format(
                    n=len(fill), a=sum(q.area for q in fill)))
            text = "\u26a0 " + " ".join(parts)
            if self._hint is None:
                text += "\n" + translate("VInlay", "Searching for the size without loss of detail ...")
            else:
                width, angle, r_ok = self._hint
                p = effective(self.values())
                d = derive(p)
                tips = []
                if p["corner_r"] > d["corner_r_min"] + 1e-9 and r_ok and r_ok >= d["corner_r_min"]:
                    tips.append(translate("VInlay", "set the corner radius back to \"as V-bit\""))
                    angle = None
                if width:
                    orig = self._orig()
                    if orig:
                        tips.append(translate("VInlay", "make the logo at least {w:.0f} mm wide ({pct:.0f} %)").format(
                            w=math.ceil(width), pct=math.ceil(width / orig[0] * 100)))
                    else:
                        tips.append(translate("VInlay", "make the logo at least {w:.0f} mm wide").format(w=math.ceil(width)))
                if angle and angle >= 10:
                    tips.append(translate("VInlay", "use a V-bit of at most {a:.0f}° (same tip)").format(a=math.floor(angle)))
                if tips:
                    text += "\n" + translate("VInlay", "Tip: to keep all details, {tips}.").format(
                        tips=translate("VInlay", " or ").join(tips))
                else:
                    text += "\n" + translate("VInlay", "Even at eight times the size details would be lost.")
            self.lb_detail.setStyleSheet("color: #c62828;")
            self.lb_detail.setText(text)

        def _run_estimate(self):
            self._run_details()
            try:
                p = effective(self.values())
                g = self._est_geom()
                if g is None:
                    self._est_cache = (None, None)
                    self._show_estimate()
                    return
                keys = ("width", "depth", "glue_gap", "surface_gap", "fit_adjust", "vbit_angle", "vbit_tip",
                        "corner_r", "male_margin", "clear_d", "feed_c", "stepover_c", "stepdown_c", "clear_same",
                        "clear_d_m", "feed_cm", "stepover_cm", "stepdown_cm",
                        "feed_v", "stepover_v", "stepdown_v")
                key = (geom_key(g),) + tuple(round(float(p[k]), 4) for k in keys)
                if self._est_cache[0] != key:
                    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                    try:
                        self._est_cache = (key, estimate_times(g, p))
                    finally:
                        QtWidgets.QApplication.restoreOverrideCursor()
            except Exception as e:
                self._est_cache = (None, None)
                self.est_note.setText(translate("VInlay", "No estimate possible: {e}").format(e=e))
                return
            self._show_estimate()

        def _show_estimate(self):
            if not hasattr(self, "est"):
                return
            res = self._est_cache[1]
            use = self.w["use_clear"].isChecked()
            for uc, row in self.est.items():
                st = "font-weight: bold;" if uc == use else "color: gray;"
                for c, lb in enumerate(row):
                    lb.setStyleSheet(st)
                if res is None:
                    for lb in row[1:]:
                        lb.setText("-")
                    continue
                f, m = sum(res[uc]["female"]), sum(res[uc]["male"])
                for lb, v in zip(row[1:], (f, m, f + m)):
                    lb.setText(self._fmt_min(v))
            if res is None:
                self.est_note.setText(translate("VInlay", "Load an SVG file first for the estimate. FreeCAD shows the exact time in the operations after creation (cycle time)."))
            else:
                self.est_note.setText(translate("VInlay", "Estimated from area, stepover, step down and feed rate. FreeCAD shows the exact time in the operations after creation (cycle time)."))

        def _machine_changed(self, *_):
            if self.cb_machine is not None:
                self.cb_post.setEnabled(not self.cb_machine.currentData())

        def _tab_out(self):
            w = QtWidgets.QWidget()
            f = QtWidgets.QFormLayout(w)
            self.ed_name = QtWidgets.QLineEdit()
            f.addRow(translate("VInlay", "Name of the inlay"), self.ed_name)
            self.cb_post = QtWidgets.QComboBox()
            for n in available_posts():
                self.cb_post.addItem(n)
            f.addRow(translate("VInlay", "Post processor of the jobs"), self.cb_post)
            self.cb_machine = None
            machines = available_machines()
            if machines:
                self.cb_machine = QtWidgets.QComboBox()
                for n in machines:
                    self.cb_machine.addItem(n, n)
                self.cb_machine.addItem(translate("VInlay", "(none - use the post processor above)"), "")
                self.cb_machine.setToolTip(translate("VInlay", "Machine from the CAM machine settings. It supplies the post processor and the rapid speeds and axis limits for feeds and cycle time."))
                self.cb_machine.currentIndexChanged.connect(self._machine_changed)
                f.addRow(translate("VInlay", "Machine"), self.cb_machine)
            self.ck_f = QtWidgets.QCheckBox(translate("VInlay", "Create job for the pocket (base board)"))
            self.ck_m = QtWidgets.QCheckBox(translate("VInlay", "Create job for the plug"))
            self.ck_c = QtWidgets.QCheckBox(translate("VInlay", "Check toolpaths after computing"))
            for c in (self.ck_f, self.ck_m, self.ck_c):
                f.addRow(c)
            self.ck_x = QtWidgets.QCheckBox(translate("VInlay", "Also write G-code right away (one file per operation)"))
            self.ck_x.toggled.connect(self._export_toggled)
            f.addRow(self.ck_x)
            self.ed_out = QtWidgets.QLineEdit()
            self.ed_out.setPlaceholderText(translate("VInlay", "Folder of the SVG file"))
            b = QtWidgets.QPushButton("...")
            b.clicked.connect(self.pick_out)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.ed_out)
            row.addWidget(b)
            self.row_out = QtWidgets.QWidget()
            self.row_out.setLayout(row)
            f.addRow(translate("VInlay", "Output folder"), self.row_out)
            self.ed_prefix = QtWidgets.QLineEdit()
            self.ed_prefix.setPlaceholderText(translate("VInlay", "Name of the job"))
            f.addRow(translate("VInlay", "File name prefix"), self.ed_prefix)
            return w

        def _tab_boards(self):
            """Cut sizes of the boards, origin, saw zone and positioning holes."""
            w = QtWidgets.QWidget()
            f = QtWidgets.QFormLayout(w)
            self.cb_origin = QtWidgets.QComboBox()
            self.cb_origin.addItem(translate("VInlay", "Board center (= center of the logo)"), "center")
            self.cb_origin.addItem(translate("VInlay", "Front left corner"), "corner")
            self.cb_origin.setToolTip(translate("VInlay", "This is where you set X0/Y0 on the machine. Z0 is always the top surface of the board. Applies to both boards, marked with a cross in the sketch below."))
            self.cb_origin.currentIndexChanged.connect(self.update_info)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.cb_origin)
            row.addWidget(QtWidgets.QLabel(translate("VInlay", "Z0 = top surface of the board")), 1)
            f.addRow(translate("VInlay", "Origin X/Y"), row)
            f.addRow(QtWidgets.QLabel(translate("VInlay", "<b>Stock</b> (cut size of the boards, for model, stock and simulation):")))
            self.stock = _stock_sketch_class()()
            tips = {"female_board_margin": translate("VInlay", "Wood around the logo on the base board."),
                    "male_margin": translate("VInlay", "Around the logo the plug board is milled down to plug height. In the middle of this zone you saw off the clamping margin before gluing. It must be wider than the saw blade plus some clearance."),
                    "male_board_margin": translate("VInlay", "Outer margin that stays for clamping on the machine. It is sawn off before gluing.")}
            for tag, key, lo, hi in (("fm", "female_board_margin", 0, 500), ("ft", "female_board_thickness", 1, 200),
                                     ("sz", "male_margin", 2, 200), ("mm", "male_board_margin", 0, 500),
                                     ("mt", "male_board_thickness", 1, 200)):
                sp = self._spin(key, lo, hi, 1, 1 if key in ("male_margin",) or "thickness" in key else 5, "mm")
                if key in tips:
                    sp.setToolTip(tips[key])
                self.stock.add_input(tag, sp)
            f.addRow(self.stock)
            # positioning holes
            f.addRow(QtWidgets.QLabel(translate("VInlay", "<b>Positioning holes</b>")))
            self.ck_pins = QtWidgets.QCheckBox(translate("VInlay", "Mill two positioning holes (for aligning when gluing, e.g. with dowels or drill bits)"))
            self.ck_pins.setToolTip(translate("VInlay", "Two holes diagonally outside the logo corners, on the base board and mirrored on the plug board. On the plug board they lie in the milled-down saw zone: saw off the clamping margin outside the holes."))
            self.ck_pins.toggled.connect(self._pins_toggled)
            f.addRow(self.ck_pins)
            self.cb_pins = QtWidgets.QComboBox()
            self.cb_pins.addItem(translate("VInlay", "Diagonal: front left + back right"), "fl_br")
            self.cb_pins.addItem(translate("VInlay", "Diagonal: front right + back left"), "fr_bl")
            self.cb_pins.setToolTip(translate("VInlay", "Seen on the base board. On the plug board the holes are mirrored."))
            self.cb_pins.currentIndexChanged.connect(self.update_info)
            sp_d = self._spin("pin_d", 1, 30, 1, 0.5, "mm")
            sp_d.setToolTip(translate("VInlay", "Hole diameter. Must not be smaller than the end mill for clearing; equal = plunged, larger = helix."))
            sp_t = self._spin("pin_depth", 0.5, 50, 1, 0.5, "mm")
            sp_t.setToolTip(translate("VInlay", "Depth in each board. On the plug board measured from the milled-down floor. Dowel length = 2 x depth + surface gap."))
            sp_o = self._spin("pin_offset", 0, 100, 1, 0.5, "mm", translate("VInlay", "auto"))
            sp_o.setToolTip(translate("VInlay", "Centre of the hole from the corner of the logo, in X and in Y. Auto = middle of the saw zone."))
            g = QtWidgets.QGridLayout()
            g.addWidget(QtWidgets.QLabel(translate("VInlay", "Position")), 0, 0)
            g.addWidget(self.cb_pins, 0, 1, 1, 5)
            for col, (lab, sp) in enumerate(((translate("VInlay", "Diameter"), sp_d), (translate("VInlay", "Depth"), sp_t),
                                             (translate("VInlay", "Distance from logo corner"), sp_o))):
                g.addWidget(QtWidgets.QLabel(lab), 1, 2 * col)
                g.addWidget(sp, 1, 2 * col + 1)
            tip = QtWidgets.QLabel(translate("VInlay", "Tip: instead of dowels you can put two drill bits with the hole diameter, shank first, into the holes of the base board as guide pins. Pull them out before planing."))
            tip.setWordWrap(True)
            tip.setStyleSheet("color: gray;")
            g.addWidget(tip, 2, 0, 1, 6)
            self.pin_box = QtWidgets.QWidget()
            self.pin_box.setLayout(g)
            f.addRow(self.pin_box)
            return w

        def _pins_toggled(self, on):
            self.pin_box.setEnabled(on)
            self.update_info()

        def _export_toggled(self, on):
            self.row_out.setEnabled(on)
            self.ed_prefix.setEnabled(on)

        # ---------- Logic
        def _measured_changed(self, value):
            """A measured tip belongs to the V-bit that is set when it is entered."""
            if not getattr(self, "_loading", False):
                self.p["vbit_tip_measured_for"] = vbit_key(self._values_raw()) if value > 0 else ""

        def _check_measured(self, *_):
            """Another V-bit or changed values: the measured tip no longer applies (review finding A)."""
            if getattr(self, "_loading", False) or "vbit_tip_measured" not in self.w:
                return
            tm = self.w["vbit_tip_measured"]
            if tm.value() > 0 and measured_tip(self._values_raw()) == 0:
                tm.setValue(0)
                App.Console.PrintMessage(translate("VInlay", "V-Inlay: the measured tip belongs to another V-bit and was reset.") + "\n")

        def tool_changed(self, kind):
            combo_key, diam_key, sfx = self.TOOL_KEYS[kind]
            if not getattr(self, "_loading", False) and getattr(self, "missing_tools", None):
                gone = {"vbit": translate("VInlay", "V-bit"), "endmill": translate("VInlay", "clearing tool"),
                        "endmill_m": translate("VInlay", "plug clearing tool")}[kind]
                if gone in self.missing_tools:          # the user chose a tool for it
                    self.missing_tools.remove(gone)
            lib = self.vlib if kind == "vbit" else self.elib
            i = self.w[combo_key].currentData()
            pr = {k: p for k, _, p in lib}.get(i)
            if kind == "vbit":
                for k in ("vbit_angle", "vbit_tip", "vbit_shank"):
                    self.w[k].setEnabled(not i)
                if pr:
                    if pr.get("CuttingEdgeAngle"):
                        self.w["vbit_angle"].setValue(pr["CuttingEdgeAngle"])
                    if pr.get("TipDiameter") is not None:
                        self.w["vbit_tip"].setValue(pr["TipDiameter"])
                    if pr.get("Diameter"):
                        self.w["vbit_shank"].setValue(pr["Diameter"])
            else:
                self.w[diam_key].setEnabled(not i)
                if pr and pr.get("Diameter"):
                    self.w[diam_key].setValue(pr["Diameter"])
            has_fl = bool(pr and pr.get("Flutes"))
            self._auto_feed = True     # number of flutes from the library: do not adjust the feed yet
            try:
                if has_fl:
                    self.w["flutes_" + sfx].setValue(pr["Flutes"])
            finally:
                self._auto_feed = False
            self.w["flutes_" + sfx].setEnabled(not has_fl)
            if pr and pr.get("Chipload") and not getattr(self, "_loading", False):
                # chip load from the tool library: feed = chip load x spindle speed x flutes
                self.chip_target[sfx] = (pr["Chipload"], True)
                self._apply_chip_target(sfx)
            elif self.chip_target.get(sfx, (0, False))[1]:
                self.chip_target.pop(sfx, None)
            if kind == "vbit":
                self._check_measured()
            self.update_info()

        def pick_svg(self):
            fn, _ = QtWidgets.QFileDialog.getOpenFileName(self, translate("VInlay", "Choose SVG"), self.ed_svg.text() or os.path.expanduser("~"), "SVG (*.svg)")
            if fn:
                self.ed_svg.setText(fn)
                self.rb_svg.setChecked(True)
                self.show_size()

        def pick_out(self):
            d = QtWidgets.QFileDialog.getExistingDirectory(self, translate("VInlay", "Output folder"), self.ed_out.text() or os.path.expanduser("~"))
            if d:
                self.ed_out.setText(d)

        def svg_file(self):
            """The SVG to read: the chosen file, or the copy in the document if the file is missing."""
            f = self.ed_svg.text().strip()
            if not os.path.isfile(f) and svg_fallback and os.path.isfile(svg_fallback):
                return svg_fallback
            return f

        def show_size(self):
            try:
                S, _ = read_svg(self.svg_file())
                if hasattr(self, "top"):
                    self.top.set_geometry(S)
                if hasattr(self, "stock"):
                    self.stock.set_geometry(S)
                x0, y0, x1, y1 = S.bounds
                self.orig = (x1 - x0, y1 - y0)
                self.lb_size.setText(translate("VInlay", "Original size {w:.1f} x {h:.1f} mm").format(w=x1 - x0, h=y1 - y0)
                                     + (translate("VInlay", " (file missing, copy from the document)")
                                        if self.svg_file() != self.ed_svg.text().strip() else ""))
            except Exception as e:
                self.orig = None
                self.lb_size.setText(translate("VInlay", "SVG not readable: {e}").format(e=e))
            self.update_info()

        def _orig(self):
            """Original size (width, height) of the SVG, if known and chosen as the source."""
            if hasattr(self, "rb_sel") and self.rb_sel.isChecked():
                return None
            return getattr(self, "orig", None)

        def values(self):
            p = self._values_raw()
            if getattr(self, "_only_male", False):
                p["_only_male"] = True
            return p

        def _open_fit_assistant(self):
            p = effective(self.values())
            nominal = self.w["vbit_tip"].value()
            dlg = _fit_assistant_class()(p, nominal, self)
            if not dlg.exec_():
                return
            if dlg.result_fit is not None:
                self.w["fit_adjust"].setValue(dlg.result_fit)
                self._only_male = dlg.only_male
            if dlg.result_tip is not None:
                self.w["vbit_tip_measured"].setValue(dlg.result_tip)
                self._only_male = False
            self.update_info()

        def _values_raw(self):
            p = dict(self.p)
            for k, s in self.w.items():
                if isinstance(s, QtWidgets.QDoubleSpinBox):
                    p[k] = s.value()
            orig = self._orig()
            pct = self.w["scale_pct"].value()
            if orig:
                p["width"] = orig[0] * pct / 100.0
            elif abs(pct - 100.0) < 1e-9:
                p["width"] = 0.0          # original size (e.g. for selected objects)
            p["use_clear"] = self.w["use_clear"].isChecked()
            p["vbit_id"] = self.w["vbit_combo"].currentData() or ""
            p["clear_id"] = self.w["clear_combo"].currentData() or ""
            p["clear_id_m"] = self.w["clear_m_combo"].currentData() or ""
            p["clear_same"] = self.w["clear_same"].isChecked()
            p["source"] = "selection" if self.rb_sel.isChecked() else "svg"
            p["svg_path"] = self.ed_svg.text().strip()
            p["outdir"] = self.ed_out.text().strip()
            p["prefix"] = self.ed_prefix.text().strip()
            p["post"] = self.cb_post.currentText()
            if self.cb_machine is not None:
                p["machine"] = self.cb_machine.currentData()
            p["name"] = self.ed_name.text().strip() or "Inlay"
            p["export"] = self.ck_x.isChecked()
            p["make_female"] = self.ck_f.isChecked()
            p["make_male"] = self.ck_m.isChecked()
            p["check"] = self.ck_c.isChecked()
            if hasattr(self, "cb_origin"):
                p["origin"] = self.cb_origin.currentData() or "center"
            if hasattr(self, "ck_pins"):
                p["pins"] = self.ck_pins.isChecked()
                p["pin_layout"] = self.cb_pins.currentData() or "fl_br"
            return p

        def set_values(self, p):
            self.p["vbit_tip_measured_for"] = p.get("vbit_tip_measured_for", "")
            self._loading = True
            try:
                self._set_values(p)
            finally:
                self._loading = False
            if self.p.get("vbit_tip_measured", 0) > 0 and not self.p.get("vbit_tip_measured_for"):
                # document of 0.3.1 or older: the measurement belongs to the V-bit stored with it
                self.p["vbit_tip_measured_for"] = vbit_key(self._values_raw())
            self._check_measured()          # the field shows what the calculation uses (re-review finding E)
            self.update_info()

        def _set_values(self, p):
            for k, s in self.w.items():
                if isinstance(s, QtWidgets.QDoubleSpinBox) and k in p:
                    s.setValue(float(p[k]))
            self.w["use_clear"].setChecked(bool(p["use_clear"]))
            self.w["clear_same"].setChecked(bool(p.get("clear_same", True)))
            self._clear_visibility()
            self.missing_tools = []
            names = {"vbit_id": translate("VInlay", "V-bit"), "clear_id": translate("VInlay", "clearing tool"),
                     "clear_id_m": translate("VInlay", "plug clearing tool")}
            for key, lib_key in (("vbit_combo", "vbit_id"), ("clear_combo", "clear_id"), ("clear_m_combo", "clear_id_m")):
                cb = self.w[key]
                idx = cb.findData(p[lib_key]) if p[lib_key] else 0
                if p[lib_key] and idx < 0:
                    self.missing_tools.append(names[lib_key])   # e.g. opened on another computer
                cb.setCurrentIndex(max(0, idx))
            (self.rb_sel if p["source"] == "selection" else self.rb_svg).setChecked(True)
            self.ed_svg.setText(p["svg_path"])
            self.ed_out.setText(p["outdir"])
            self.ed_prefix.setText(p["prefix"])
            i = self.cb_post.findText(p["post"])
            self.cb_post.setCurrentIndex(max(0, i))
            if self.cb_machine is not None:
                m = p.get("machine", "auto")
                i = 0 if m == "auto" else self.cb_machine.findData(m)
                self.cb_machine.setCurrentIndex(i if i >= 0 else 0)
                self._machine_changed()
            self.ck_f.setChecked(bool(p["make_female"]))
            self.ck_m.setChecked(bool(p["make_male"]))
            self.ck_c.setChecked(bool(p["check"]))
            if hasattr(self, "cb_origin"):
                self.cb_origin.setCurrentIndex(max(0, self.cb_origin.findData(p.get("origin", "center"))))
            if hasattr(self, "ck_pins"):
                self.ck_pins.setChecked(bool(p.get("pins", False)))
                self.cb_pins.setCurrentIndex(max(0, self.cb_pins.findData(p.get("pin_layout", "fl_br"))))
                self.pin_box.setEnabled(bool(p.get("pins", False)))
            self.ed_name.setText(p.get("name", "Inlay"))
            self.ck_x.setChecked(bool(p.get("export", False)))
            self._export_toggled(bool(p.get("export", False)))
            self.tool_changed("vbit")
            self.tool_changed("endmill")
            if p["svg_path"]:
                self.show_size()
            orig = self._orig()
            w = float(p.get("width") or 0)
            self.w["scale_pct"].setValue(w / orig[0] * 100.0 if (orig and w > 0) else
                                         float(p.get("scale_pct") or 100.0) if not orig else 100.0)
            self.update_info()

        def reset(self):
            p = dict(DEFAULTS, svg_path=self.ed_svg.text() if hasattr(self, "ed_svg") else "",
                     outdir=self.ed_out.text() if hasattr(self, "ed_out") else "",
                     name=self.ed_name.text() if hasattr(self, "ed_name") else "Inlay")
            # default clearing tool: library tool with 4 mm, preferably "Holz" (wood)
            cands = [t for t in self.elib if t[2].get("Diameter") and abs(t[2]["Diameter"] - 4.0) < 0.01]
            cands.sort(key=lambda t: ("holz" not in t[1].lower(), t[1]))
            if cands:
                p["clear_id"] = cands[0][0]
            self.set_values(p)

        def update_info(self, *a):
            if not hasattr(self, "info") or "use_clear" not in self.w or "clear_d" not in self.w:
                return
            try:
                p = effective(self.values())
                d = derive(p)
                bprobs = board_problems(p, d)
                probs = bprobs + pin_problems(p, d)
                pprobs = probs[len(bprobs):]
                notes = bprobs + depth_notes(p, d)
                if getattr(self, "missing_tools", None):
                    notes.append(translate("VInlay", "Not in the tool library: {tools}. The stored values are used as a custom tool; a measured tip of a missing V-bit no longer applies.").format(
                        tools=", ".join(self.missing_tools)))
                self.info.setText(short_info(p, d)
                                  + "".join("\n" + translate("VInlay", "Note: ") + n for n in notes)
                                  + ("\n" + translate("VInlay", "Positioning holes: ") + " ".join(pprobs) if pprobs else ""))
                if hasattr(self, "lb_result"):
                    orig = self._orig()
                    self.lb_result.setText(f"= {p['width']:.1f} x {orig[1] * p['width'] / orig[0]:.1f} mm"
                                           if orig else "")
                if hasattr(self, "sketch"):
                    self.sketch.set_values(p, d)
                if hasattr(self, "top"):
                    self.top.set_values(p, d)
                if hasattr(self, "stock"):
                    self.stock.set_values(p, d)
                if hasattr(self, "clear_sketch"):
                    self.clear_sketch.set_values(p, d)
                if hasattr(self, "_est_timer"):
                    self._show_estimate()
                    self._est_timer.start(500)
                if getattr(self, "chip", None):
                    self._update_chips()
                if getattr(self, "derived", None):
                    self.derived["t"].setText(f"{d['t']:.2f} mm")
                    self.derived["h"].setText(f"{d['h']:.2f} mm")
                    self.derived["o"].setText(f"{abs(d['offset']):.3f} mm")
                    self.derived_text["o"].setText(translate("VInlay", "Plug larger per side") if d["offset"] < 0
                                                   else translate("VInlay", "Plug smaller per side"))
                self._sync_mirrors()
                self.btn_ok.setEnabled(not probs)
            except Exception as e:
                self.info.setText(translate("VInlay", "Error: {e}").format(e=e))
                if hasattr(self, "sketch"):
                    self.sketch.set_values(None, None)
                for v in getattr(self, "derived", {}).values():
                    v.setText("-")
                self.btn_ok.setEnabled(False)

    parent = Gui.getMainWindow() if Gui else None
    return VInlayDialog(parent)




def _run(params, setup=None):
    from PySide import QtCore, QtGui, QtWidgets
    save_prefs(params)
    QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WaitCursor))
    # the transaction belongs to the document that is changed, which need not be the active one
    doc = setup.Document if setup else App.ActiveDocument
    if doc:
        doc.openTransaction("V-Inlay")
    try:
        res = create_or_update(params, setup=setup, doc=doc)
    except Exception as e:
        QtWidgets.QApplication.restoreOverrideCursor()
        import traceback
        App.Console.PrintError(traceback.format_exc())
        if doc:
            doc.abortTransaction()
        QtWidgets.QMessageBox.critical(Gui.getMainWindow(), "V-Inlay", translate("VInlay", "Error: {e}").format(e=e))
        return None
    if doc:
        doc.commitTransaction()
    QtWidgets.QApplication.restoreOverrideCursor()
    pending = res.get("export_pending")
    if pending:
        res["files"] = _confirm_export(pending, res)
    text = (translate("VInlay", "Logo {w:.1f} x {h:.1f} mm, computed in {s:.0f} s\n\n").format(w=res['size'][0], h=res['size'][1], s=res['seconds'])
            + summary_text(params, res["derived"]) + "\n\n" + "\n".join(res["report"])
            + (translate("VInlay", "\n\nNotes:\n") + "\n".join(res["warnings"]) if res["warnings"] else "")
            + ("\n\nG-Code:\n" + "\n".join(os.path.basename(f) for f in res["files"]) if res["files"] else "")
            + translate("VInlay", "\n\nYou find the jobs in the tree under the inlay object. Origin, stock, tools and feed rates can be set there as usual - they are kept when updating. Create G-code as usual with Post Process."))
    QtWidgets.QMessageBox.information(Gui.getMainWindow(), "V-Inlay", text)
    return res


def _confirm_export(pending, res):
    """Asks before G-code is written although the check found problems or files would be replaced."""
    from PySide import QtWidgets
    parts = []
    if pending["check_bad"]:
        parts.append(translate("VInlay", "The toolpath check found problems in: {jobs}").format(jobs=", ".join(pending["check_bad"])))
    if pending["existing"]:
        parts.append(translate("VInlay", "These files already exist and would be replaced:") + "\n"
                     + "\n".join(os.path.basename(f) for f in pending["existing"]))
    msg = "\n\n".join(parts) + "\n\n" + translate("VInlay", "Write the G-code anyway?")
    ans = QtWidgets.QMessageBox.question(Gui.getMainWindow(), "V-Inlay", msg,
                                         QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
    if ans == QtWidgets.QMessageBox.Yes:
        try:
            return finish_export(pending)
        except Exception as e:
            App.Console.PrintError(traceback.format_exc())
            msg = translate("VInlay", "G-code could not be written: {e}. The jobs are kept; create the G-code with Post Process.").format(e=e)
            res["warnings"].append(msg)
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "V-Inlay", msg)
            return []
    discard_export(pending)
    res["warnings"].append(translate("VInlay", "G-code was not written."))
    return []


def _close_dialog(dlg):
    dlg._closed = True
    dlg.deleteLater()


def edit(setup):
    from PySide import QtWidgets
    if params_damaged(setup):
        QtWidgets.QMessageBox.warning(Gui.getMainWindow(), "V-Inlay",
                                      translate("VInlay", "The stored settings of this inlay cannot be read. The dialog shows the defaults; updating saves them."))
    dlg = make_dialog(get_params(setup), update=True, svg_fallback=getattr(setup, "SvgFile", "") or None)
    try:
        values = dlg.values() if dlg.exec_() else None
    finally:
        _close_dialog(dlg)
    return _run(values, setup) if values is not None else None


class ViewProviderVInlay:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object
        # older inlays: add the CAM display of the jobs (after the document has loaded)
        from PySide import QtCore
        QtCore.QTimer.singleShot(500, self._fix_jobs)

    def _fix_jobs(self):
        try:
            from .core import attach_gui
            for job in list(getattr(self.Object, "Jobs", []) or []):
                if job and job.Document:
                    attach_gui(job)
        except Exception as e:  # noqa: BLE001 - optional step, keep going
            _log_ignored("CAM display of the jobs", e)

    def getIcon(self):
        return ICON

    def doubleClicked(self, vobj):
        edit(vobj.Object)
        return True

    def setupContextMenu(self, vobj, menu):
        a = menu.addAction(translate("VInlay", "Edit V-Inlay ..."))
        a.triggered.connect(lambda: edit(vobj.Object))

    def claimChildren(self):
        o = getattr(self, "Object", None)
        return list(o.Group) if o else []

    def onDelete(self, vobj, subelements):
        from .core import delete_job
        o = vobj.Object
        doc = o.Document
        for job in list(o.Jobs):
            delete_job(doc, job)
        geo = getattr(o, "GeometryGroup", None)
        if geo is not None and geo.Document:
            for c in list(geo.Group):
                doc.removeObject(c.Name)
            doc.removeObject(geo.Name)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def run_create():
    """Command "V-Inlay ...": shows the dialog and creates the inlay (creates the document only after OK)."""
    p = load_prefs()
    if Gui.Selection.getSelection():
        p["source"] = "selection"
    dlg = make_dialog(p)
    try:
        values = dlg.values() if dlg.exec_() else None
    finally:
        _close_dialog(dlg)
    if values is not None:
        if App.ActiveDocument is None:
            App.newDocument("Inlay")
        _run(values)
