#!/bin/sh
# Updates the translation files after texts in the code have changed.
# Needs pyside6-lupdate / pyside6-lrelease (pip install PySide6) or lupdate / lrelease from Qt.
set -e
cd "$(dirname "$0")/.."
pyside6-lupdate VInlayCore.py VInlayGui.py -ts translations/VInlay.ts
for f in translations/VInlay_*.ts; do
    pyside6-lupdate VInlayCore.py VInlayGui.py -ts "$f"
    pyside6-lrelease "$f" -qm "${f%.ts}.qm"
done
