# -*- coding: utf-8 -*-
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright (c) 2026 Dorian Gaensslen
"""V-Inlay: registers the command "V-Inlay ..." in the CAM workbench.

Runs at every FreeCAD start, so it stays small: the dialog, shapely and the CAM code are only
imported when the command is used."""
import os

import FreeCAD as App
import FreeCADGui as Gui

translate = App.Qt.translate
QT_TRANSLATE_NOOP = App.Qt.QT_TRANSLATE_NOOP

RESOURCES = os.path.join(os.path.dirname(__file__), "resources")
ICON = os.path.join(RESOURCES, "icons", "VInlay.svg")


class CommandCreate:
    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": QT_TRANSLATE_NOOP("VInlay_Create", "V-Inlay ..."),
                "ToolTip": QT_TRANSLATE_NOOP("VInlay_Create", "V-carve inlay: creates an inlay object with one CAM job each for pocket and plug"),
                "CmdType": "AlterDoc"}

    def IsActive(self):
        return True

    def Activated(self):
        try:
            from . import gui
        except ImportError as e:
            from PySide import QtWidgets
            missing = getattr(e, "name", "") or ""
            if missing.split(".")[0] == "shapely":
                text = translate("VInlay", "V-Inlay needs the Python package \"shapely\", which is not installed.\n\n"
                                           "Install it with the Addon Manager (reinstall V-Inlay) or with pip into the Python of FreeCAD, then restart FreeCAD.")
            else:
                text = translate("VInlay", "V-Inlay could not be loaded: {e}").format(e=e)
            App.Console.PrintError("[V-Inlay] {}\n".format(e))
            QtWidgets.QMessageBox.critical(Gui.getMainWindow(), "V-Inlay", text)
            return
        gui.run_create()


class Manipulator:
    """Puts V-Inlay into the CAM workbench next to "Post Process" (menu and toolbar)."""

    def modifyMenuBar(self):
        return [{"insert": "VInlay_Create", "menuItem": "CAM_Post"}]

    def modifyToolBars(self):
        # FreeCAD 26.x groups the post processor commands under CAM_PostTools
        anchor = "CAM_PostTools" if "CAM_PostTools" in Gui.listCommands() else "CAM_Post"
        return [{"insert": "VInlay_Create", "toolItem": anchor}]


def _register():
    try:
        Gui.addLanguagePath(os.path.join(RESOURCES, "translations"))
        Gui.updateLocale()
    except Exception as e:
        App.Console.PrintLog("[V-Inlay] translations not loaded: {}\n".format(e))
    if "VInlay_Create" not in Gui.listCommands():
        Gui.addCommand("VInlay_Create", CommandCreate())
    if not getattr(Gui, "_vinlay_manipulator", None):
        Gui._vinlay_manipulator = Manipulator()
        Gui.addWorkbenchManipulator(Gui._vinlay_manipulator)


_register()
