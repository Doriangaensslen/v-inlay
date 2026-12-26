# SPDX-License-Identifier: LGPL-2.1-or-later
"""package.xml and pyproject.toml must agree; licence files and icon must exist."""
import os
import re
import xml.etree.ElementTree as ET  # nosec B405  # parses the repository's own package.xml

ROOT = os.path.join(os.path.dirname(__file__), "..")
NS = {"p": "https://wiki.freecad.org/Package_Metadata"}


def _pkg():
    return ET.parse(os.path.join(ROOT, "package.xml")).getroot()  # nosec B314  # own file


def test_versions_agree():
    v_xml = _pkg().find("p:version", NS).text
    v_toml = re.search(r'^version\s*=\s*"([^"]+)"', open(os.path.join(ROOT, "pyproject.toml")).read(), re.M).group(1)
    assert v_xml == v_toml


def test_python_minimum_agrees():
    py_xml = _pkg().find("p:pythonmin", NS).text
    req = re.search(r'^requires-python\s*=\s*">=([^"]+)"', open(os.path.join(ROOT, "pyproject.toml")).read(), re.M).group(1)
    assert py_xml == req


def test_licence_files_and_icon_exist():
    pkg = _pkg()
    for lic in pkg.findall("p:license", NS):
        assert os.path.isfile(os.path.join(ROOT, lic.get("file")))
    assert os.path.isfile(os.path.join(ROOT, pkg.find("p:icon", NS).text))
    for item in pkg.find("p:content", NS):
        icon = item.find("p:icon", NS)
        if icon is not None:
            assert os.path.isfile(os.path.join(ROOT, icon.text))


def test_python_dependencies_are_importable_in_tests():
    for dep in _pkg().findall("p:depend", NS):
        if dep.get("type") == "python":
            __import__(dep.text)
