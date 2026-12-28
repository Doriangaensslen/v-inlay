# V-Inlay for FreeCAD

V-carve inlays in the FreeCAD **CAM** workbench. From an SVG logo (or selected faces) V-Inlay creates
two ordinary CAM jobs, one for the **pocket** in the base board and one for the **plug**, with
correct tools, offsets and depths. You can view, simulate, adjust and post-process them like any
other CAM job.

![icon](freecad/VInlay/resources/icons/VInlay.svg)

![The V-Inlay dialog: logo preview and cross-section with gaps, fit and V-bit](docs/dialog_inlay.png)

![The two CAM jobs: pocket in the base board (left) and plug (right)](docs/result.png)

## Features

- One parametric inlay object that holds both CAM jobs and keeps all settings; edit and update it
  any time. Your own changes to the jobs (origin, feeds, post processor) are kept.
- V-bit for walls and narrow areas, optional end mill for fast clearing of large areas
  (the same for both boards or a separate one for the plug).
- Chip load is shown for every tool and can be entered to set the feed rate; for tools from the
  tool library the chip load stored there is used.
- Warning when parts of the graphic are too fine for the V-bit, marked in the preview,
  with a tip how large the logo must be (or how pointed the V-bit) to keep all details.
- Tools from the FreeCAD tool library or custom values.
- Live sketches in the dialog:
  - cross-section with glue gap, surface gap, fit adjustment and V-bit angle, with the inputs placed at the dimensions
  - top view of the logo with the corner radius
  - stock with cut sizes, saw zone, clamping margin and origin
  - which areas the end mill and the V-bit cut, with toolpaths
- Estimated machining time with and without the end mill.
- Origin at the board center or the front left corner; Z0 is the top surface of the board.
- Optional check of the computed toolpaths (distance to the contour, ridges on the floor). If the
  check finds a problem or G-code files would be replaced, you are asked before anything is written.
- A copy of the SVG is stored in the document, so an inlay can still be updated when the original
  file has moved or the document is opened on another computer.
- English and German user interface (follows the FreeCAD language setting).

## Requirements

- FreeCAD 26.3 or newer with the CAM workbench (FreeCAD 1.1 and older are not supported)
- Python packages `shapely` and `defusedxml` (included in the FreeCAD bundles; the Addon Manager
  installs them otherwise)

## Installation

**Addon Manager:** Tools → Addon manager → search for *V-Inlay*.

**Manually:** copy or clone this repository into your FreeCAD `Mod` folder
(Tools → Addon manager shows the path; on macOS for example `~/Library/Application Support/FreeCAD/v26-3/Mod`)
and restart FreeCAD.

## Usage

1. Switch to the CAM workbench and click **V-Inlay ...** (menu CAM, next to Post Process).
2. Choose the SVG (filled shapes; convert text to paths first) and the size. Paths, rectangles (also
   rounded), circles, ellipses and polygons are read, with fill and fill rule from attributes, inline
   styles or simple CSS rules. Anything that is skipped is reported; check the preview.
3. Set the gaps in the cross-section, the tools and the stock, then click **Create**.
4. Two jobs appear under the inlay object. Check them in the simulator, then create the G-code with
   **Post Process** as usual.

**Positioning holes:** on the tab "Boards and holes" you can add two holes diagonally outside the logo corners
(diameter, depth, which diagonal and distance from the logo corner are adjustable). They are milled
with the clearing end mill into both boards, mirrored on the plug board, so dowels (or two drill bits of
the hole diameter, shank first) align the plug on the base board when gluing. Remove drill bits before planing. On the plug board they lie in the milled-down saw zone: saw off the
clamping margin outside the holes.

![Tab "Boards and holes": stock, saw zone, origin and positioning holes](docs/dialog_boards.png)

**Fit too loose or too tight?** Next to the fit adjustment there is "Measure and correct ...". Choose
how the plug sits (rim rests with play, sits with a gap at the rim, does not go in), enter what you
measured, and the add-on computes the new fit adjustment; with "Only recompute the plug" the milled
pocket job is kept. The second tab creates a test groove job; from the measured groove width the
add-on computes the effective tip of the V-bit (including runout) and uses it for both boards.

![Fit assistant](docs/fit_assistant.png)

**Plug board:** the outer edge of the saw zone is sawn off anyway, so the end mill clears right up to
it and the V-bit only works around the logo.

**Machine (FreeCAD 26.x):** if you have set up a machine in the CAM machine settings, choose it on
the output tab. The jobs then use its post processor, the rapid speeds of the tool controllers come
from its axis speeds (for realistic cycle times), and feeds above the axis limits are reduced.

Workflow: mill the pocket in the base board and the plug in the plug board, saw off the clamping
margin in the saw zone, glue the plug face down into the pocket, then cut or plane away the plug
board down to the surface.

**Try it:** the example logo [docs/grizzly.svg](docs/grizzly.svg) was used for the screenshots.

## Known limitations

- **FreeCAD versions:** V-Inlay needs FreeCAD 26.3 or newer and is tested with 26.3 on macOS.
  FreeCAD 1.1 and older are not supported.
- **SVG:** text must be converted to paths first and `<use>` references are skipped (both are
  reported). Images, clip paths and masks are ignored; any fill other than `none` counts as solid
  (also gradients). Only simple CSS selectors (element, `.class`, `#id` and combinations) are
  applied. Always check the preview.
- **Machines:** writing G-code directly from the dialog needs a post processor in FreeCAD; with
  FreeCAD 26.x the machine set up under CAM → machines is used (rapid speeds and axis limits).
- **One logo per inlay:** pocket and plug are made from one outline; multi-colour inlays need one
  inlay object per colour.
- **Fine details:** the V-bit rounds inside corners, so very small logos or wide V-bit angles can
  lose details; the dialog marks them and suggests a logo size or V-bit angle that keeps them.
- **SVG path in the document:** the inlay object stores a copy of the SVG and its full file path,
  so that it can be updated later. The path can contain your user name; keep that in mind before
  sharing a document.
- **Measured V-bit tip:** a tip measured with the test groove belongs to the V-bit it was measured
  with. Choosing another V-bit or changing its values resets it.

## Translations

The source language is English. Translations live in `freecad/VInlay/resources/translations/`. After
changing texts in the code run `tools/update_translations.sh`, translate `VInlay_<lang>.ts` (e.g. with
Qt Linguist) and run the script again to create the `.qm` file.

## Development

- `main` holds the released versions (this is what the Addon Manager installs), development happens
  on `dev`.
- The code lives in `freecad/VInlay/`: `init_gui.py` only registers the command, everything else is
  loaded when the command is used. `svg.py` (SVG reader) and `pins.py` (positioning holes) need no
  FreeCAD and are covered by tests: `pip install -r requirements-dev.txt`, then `python -m pytest tests`.
  Dependabot proposes updates of these packages and of the GitHub Actions once a month.
- `VInlayCore.py` and `VInlayGui.py` in the top folder only keep documents from version 0.2.x loadable.
- Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

LGPL-2.1-or-later, see [LICENSE](LICENSE).

The example logo `docs/grizzly.svg` is "Bear head" by Delapouite from [game-icons.net](https://game-icons.net),
licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) (background square removed).

---

## Deutsch

V-Carve-Intarsien im CAM-Arbeitsbereich von FreeCAD: Aus einem SVG-Logo entstehen zwei normale
CAM-Jobs, einer für die Tasche im Grundholz und einer für den Stempel, mit V-Bit und optionalem
Schaftfräser zum Ausräumen. Die Oberfläche ist auf Deutsch, wenn FreeCAD auf Deutsch eingestellt ist.

Einschränkungen: V-Inlay braucht FreeCAD 26.3 oder neuer (getestet mit 26.3); FreeCAD 1.1 wird nicht unterstützt.
Text im SVG vorher in Pfade umwandeln; nicht unterstützte Elemente werden nach dem Lesen aufgelistet.
Weitere Details stehen oben unter «Known limitations».
