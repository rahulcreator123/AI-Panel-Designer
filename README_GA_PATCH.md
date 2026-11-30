# Dynamic GA patch for AI Panel Designer

This patch introduces **a preliminary 2D GA workflow** at `POST /api/ga/design-from-prompt`, plus front/right elevation SVG, diagram-only PDF, and editable DXF exports. The original calculation routes remain intact. The UI now uses the GA route by default.

## Install

Extract the ZIP into a new folder, e.g. `D:\Panel_Designer_GA_Patch`. Open Windows PowerShell and run:

```powershell
Set-Location 'D:\Panel_Designer_GA_Patch'
.\APPLY_GA_FIX.ps1
```

The script backs up each overwritten file, copies the patch, compiles Python, runs the full test suite and starts Uvicorn **only if tests pass**. If tests fail, the modified files remain and the backup path is printed for restoration. Stop any existing server using port 8000 before running.

Open `http://127.0.0.1:8000/ui/` after the server starts.

## Sample prompt

`Draw a 630A EB MAIN LT DISTRIBUTION PANEL, 2400 x 2200 x 800 mm, 100 mm base frame, 415V 3-phase. Incomer: 630A ACB. Feeders: 250A, 160A, 100A, 63A x2, 32A x3.`

## Scope and limitations

- Deterministic specification parsing is used for this new GA workflow. It **does not call Qwen**; this avoids long model delays but does not understand all natural-language phrasing.
- Dimensions and feeder counts drive the drawing geometry. A preliminary fit warning is emitted for narrow bays or compartments. This is **not manufacturer-specific CAD placement**.
- The patch uses white outlines, dark CAD preview, coloured busbar and indicator symbols, and PDF/DXF derived from the same geometry model.
- Physical layout is schematic; it does not verify actual device envelope sizes, IEC compliance, internal wiring, thermal performance, short-circuit withstand, or manufacturing safety.
- The original uploaded source ZIP omitted required modules (e.g. `validation_engine`), so full application tests could not run in the assistant's sandbox. The script runs them against the complete local project.
