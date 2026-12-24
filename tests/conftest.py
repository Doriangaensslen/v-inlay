# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tested modules need no FreeCAD: load them straight from freecad/VInlay/."""
import importlib.util
import os
import sys

import pytest

PKG = os.path.join(os.path.dirname(__file__), "..", "freecad", "VInlay")
DATA = os.path.join(os.path.dirname(__file__), "data")


def _load(name):
    spec = importlib.util.spec_from_file_location("vinlay_" + name, os.path.join(PKG, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def svg():
    return _load("svg")


@pytest.fixture(scope="session")
def pins():
    return _load("pins")


@pytest.fixture(scope="session")
def params():
    return _load("params")


@pytest.fixture
def data():
    return lambda name: os.path.join(DATA, name)
