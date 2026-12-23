#!/bin/sh
# Updates the translation files after texts in the code have changed.
# Needs pyside6-lupdate / pyside6-lrelease (pip install PySide6) or lupdate / lrelease from Qt.
set -e
cd "$(dirname "$0")/.."
SRC="freecad/VInlay/init_gui.py freecad/VInlay/gui.py freecad/VInlay/core.py freecad/VInlay/params.py freecad/VInlay/svg.py freecad/VInlay/pins.py"
TS=freecad/VInlay/resources/translations
pyside6-lupdate -no-obsolete $SRC -ts $TS/VInlay.ts
for f in $TS/VInlay_*.ts; do
    pyside6-lupdate -no-obsolete $SRC -ts "$f"
    pyside6-lrelease "$f" -qm "${f%.ts}.qm"
done
