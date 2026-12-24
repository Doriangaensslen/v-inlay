# Changelog

## 0.3.0

- New layout for the Addon Index: the code moved to `freecad/VInlay/`, the add-on is declared as
  `<other/>` instead of a placeholder workbench. Documents from 0.2.x still open.
- FreeCAD starts faster: only the command is registered at start, the rest loads on first use.
  If `shapely` is missing, the command says so.
- Positioning holes larger than twice the end mill are cleared in several rings; before, a core
  remained in the middle and the last move went into it at full depth.
- SVG reader: shapes inside a hole of the same path are kept, simple CSS rules (`.class`, `#id`,
  element) are applied, arc flags written without separators are read correctly, `width="100%"`
  no longer stretches the logo, rounded rectangles (`rx`/`ry`) keep their corners. Paths that cannot
  be read completely and unsupported CSS are reported.
- Cancelling the dialog without an open document no longer leaves an empty document.
- The example logo's licence (CC BY 3.0) is declared in `package.xml` and included in `LICENSES/`.
- Tests for the SVG reader and the positioning holes (`tests/`).

## 0.2.17

- Screenshots in the README, example logo `docs/grizzly.svg`.

## 0.2.12 - 0.2.16

- Fit assistant: measure play (X and Y) or the gap at the rim, get the corrected fit; option to
  recompute only the plug; V-bit test groove to measure the effective tip.

## 0.2.7 - 0.2.11

- Positioning holes, tab "Boards and holes", grid for the saw zone, plug board cleared with the end
  mill up to the saw zone, operations no longer deleted on cancel.

## 0.2.6 and earlier

- FreeCAD 26.x support and machines, CAM simulator, chip load, detail warnings, separate clearing
  tool for the plug.
