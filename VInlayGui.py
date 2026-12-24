# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
"""Compatibility module: documents saved with V-Inlay 0.2.x refer to VInlayGui.ViewProviderVInlay.
The code lives in freecad/VInlay/; this module is only imported when such a document is opened."""
from freecad.VInlay.gui import ViewProviderVInlay  # noqa: F401
