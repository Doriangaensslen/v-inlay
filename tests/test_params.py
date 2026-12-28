# SPDX-License-Identifier: LGPL-2.1-or-later
"""Derived values and fit corrections (15° V-bit, 0.5 mm gaps as in the README example)."""
import math

import pytest


@pytest.fixture
def p(params):
    return dict(params.DEFAULTS, vbit_angle=15.0, vbit_tip=0.3, depth=2.0, glue_gap=0.5, surface_gap=0.5, fit_adjust=0.0)


T15 = math.tan(math.radians(7.5))


def test_derive(params, p):
    d = params.derive(p)
    assert d["t"] == pytest.approx(1.5)
    assert d["h"] == pytest.approx(2.0)
    assert d["offset"] == pytest.approx(1.5 * T15)
    assert d["wD"] == pytest.approx(0.3 + 2 * 2.0 * T15)


@pytest.mark.parametrize("bad", [dict(vbit_angle=2), dict(depth=0), dict(glue_gap=-1), dict(glue_gap=2.0)])
def test_derive_rejects_nonsense(params, p, bad):
    with pytest.raises(ValueError):
        params.derive(dict(p, **bad))


def test_fit_from_play(params, p):
    # 0.4 mm play: half of it per side, plus the reserve the resting plug has used up
    assert params.fit_from_play(p, 0.4) == pytest.approx(-(0.2 + 0.5 * T15 + params.FIT_RESERVE))
    assert params.fit_from_play(dict(p, fit_adjust=-0.1), 0.0) == pytest.approx(-0.1 - 0.5 * T15 - params.FIT_RESERVE)


def test_fit_from_gap(params, p):
    assert params.fit_from_gap(p, 1.0) == pytest.approx(0.5 * T15)
    assert params.fit_from_gap(p, 0.5) == pytest.approx(0.0)


def test_tip_from_groove(params, p):
    w = 0.25 + 2 * params.GROOVE_DEPTH * T15
    assert params.tip_from_groove(p, w) == pytest.approx(0.25)
    assert params.tip_from_groove(p, 0.0) == 0.0


def test_effective_uses_measured_tip(params, p):
    assert params.effective(p)["vbit_tip"] == 0.3
    assert params.effective(dict(p, vbit_tip_measured=0.21))["vbit_tip"] == 0.21
    # comparing effective with effective: no change after measuring (review finding 6)
    old = dict(p, vbit_tip_measured=0.21)
    assert params.effective(old)["vbit_tip"] == params.effective(dict(old))["vbit_tip"]


def test_plug_clear_keys(params, p):
    q = params.side_params(dict(p, clear_same=False, clear_d=4.0, clear_d_m=6.0), "Stempel")
    assert q["clear_d"] == 6.0
    assert params.side_params(dict(p, clear_d=4.0), "Stempel")["clear_d"] == 4.0


def test_measured_tip_belongs_to_its_vbit(params, p):
    """Review finding A: a tip measured with one V-bit must not be applied to another."""
    lib = dict(p, vbit_id="abc", vbit_tip_measured=0.21)
    lib["vbit_tip_measured_for"] = params.vbit_key(lib)
    assert params.effective(lib)["vbit_tip"] == 0.21
    assert params.effective(dict(lib, vbit_id="other"))["vbit_tip"] == p["vbit_tip"]
    custom = dict(p, vbit_id="", vbit_tip_measured=0.21)
    custom["vbit_tip_measured_for"] = params.vbit_key(custom)
    assert params.effective(custom)["vbit_tip"] == 0.21
    assert params.measured_tip(dict(custom, vbit_tip=0.1)) == 0.0          # stated tip changed
    assert params.measured_tip(dict(custom, vbit_angle=60.0)) == 0.0       # angle changed
    # documents of 0.3.1 and older have no owner: the measurement still applies there
    assert params.measured_tip(dict(p, vbit_tip_measured=0.21)) == 0.21
