# Changelog

## Unreleased

- New defaults for more reserve on hobby machines: pocket depth 5 mm (was 2 mm; 0.2" is the usual
  value for V-carve inlays), plug board 12 mm (was 8 mm), custom V-bit with a 1/4" shank
  (6.35 mm, was 3.175 mm) so that its cone reaches deep enough. Settings you saved and existing
  documents keep their values.
- Note in the dialog and the report if the pocket is less than 4 mm deep: a plug that comes out
  only slightly too wide sits higher and may no longer fill the pocket after planing.
- Note if the cone of a custom V-bit is shorter than the cutting depth.
- The dialog stops if the pocket is as deep as the base board, or the plug higher than the plug
  board.
- Second re-review (FreeCAD/Addons#264), finding E: if a tool of the inlay is not in the tool
  library (a document from another computer), the dialog says so, and the "Measured tip" field shows
  only what the calculation uses.
- Finding F: CSS rules after an `@import` whose address contains `;` (Google Fonts) are applied.
- Finding G: if the G-code cannot be copied into the output folder (read-only, full, gone), the jobs
  are kept, the error is reported and the temporary folder is removed.

## 0.3.2

Findings of the re-review in FreeCAD/Addons#264:

- A tip measured with the test groove now belongs to the V-bit it was measured with. Choosing
  another V-bit, or changing the angle, tip or shank of a custom one, resets it; it no longer
  carries over to a new inlay made with another V-bit. Settings saved by 0.3.1 drop the measured
  tip; documents keep it for the V-bit stored in them.
- SVG: if `width`/`height` have another ratio than the `viewBox`, the logo keeps its proportions
  and is aligned as in an SVG viewer (`preserveAspectRatio`, `none` still stretches).
- SVG: CSS rules after `@charset` or `@import` are applied.
- If the post processor fails, the jobs are kept, the error is reported and the temporary folder
  is removed.
- README: the document stores the full SVG path; measured tip per V-bit.

## 0.3.1

Follow-up to the self-review with the `freecad-addons` skill (FreeCAD/Addons#264):

- SVG files are parsed with `defusedxml` (new declared dependency, allow-listed and bundled with
  FreeCAD); Bandit reports no findings with the Addon-Reports configuration.
- Tool-library entries without a readable shape are logged instead of skipped silently.
- The undo transaction belongs to the edited document, also when it is not the active one.
- `VInlay_Create` declares `CmdType` `AlterDoc`; `package.xml` without the legacy `<subdirectory>`.
- Dependabot targets `dev`, so `main` only changes with releases.
- `pyproject.toml` for the development tools (ruff, bandit, pytest), with a test that keeps its
  version and Python minimum in step with `package.xml`; CI runs Bandit too.
- README: known limitations and tested versions.
- FreeCAD 26.3 or newer is required (`freecadmin` 26.3.0); FreeCAD 1.1 is no longer supported.
  Python 3.12 or newer (`pythonmin`), as in the FreeCAD 26.3 builds; the tests run on 3.12 and 3.13
  and Dependabot can now offer every numpy version.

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
- Updating keeps more of your own changes: after measuring the V-bit tip, the tools and the
  stepover are no longer replaced on every update, and a machine chosen in the job stays unless it
  is changed in the dialog.
- G-code is held back when the toolpath check finds problems or files would be replaced; the dialog
  asks before writing.
- No more `Gui.updateGui()` during the computation (clicks could change the document meanwhile);
  a busy indicator is shown instead.
- The SVG is stored in the document (`SvgFile`) and used when the original file is missing.
- `FitAdjust` and `PlugOffset` can show negative values (they were lengths, shown as 0).
- SVG files with entity declarations are refused.
- Damaged stored settings are reported instead of being replaced silently.
- A logo scaled down so far that edges nearly touch no longer stops with a geometry error
  (the outline is repaired; logos that were fine stay exactly as they were).
- Smaller fixes: preview cache no longer keyed by object address, closed dialogs are freed,
  cancelling without an open document no longer leaves an empty document, unused code removed,
  ignored errors are written to the log, comments in English, settings and calculations in
  `params.py` with tests, CI on GitHub (tests and lint) with pinned test packages
  (`requirements-dev.txt`) kept up to date by Dependabot.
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
