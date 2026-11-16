# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
# V-Inlay add-on: registers the "V-Inlay ..." command in the CAM workbench
import FreeCAD

try:
    import VInlayGui
    VInlayGui.register()
except Exception as e:
    FreeCAD.Console.PrintError("V-Inlay could not be loaded: {}\n".format(e))
