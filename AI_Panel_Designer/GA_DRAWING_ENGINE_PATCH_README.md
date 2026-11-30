# AI Panel Designer — GA Drawing Engine Patch

This patch replaces the report-style PDF export with a vector, drawing-only panel General Arrangement (GA) sheet and replaces the previous fixed-size DXF with a parametric, editable DXF.

## Implemented in this source bundle
- Vector PDF front elevation and right-side elevation.
- Editable R2010 DXF using millimetres and named CAD layers.
- Width, height, depth and section count carried through the workspace and drawing package.
- Prompt extraction for dimension triplets such as `2400 x 2200 x 800 mm`, labelled dimensions, and `3 sections`.
- Feeder compartments distributed across the requested section count.
- Circuit quantity expanded into individual feeder bays.
- Unselected protective devices remain explicitly labelled as not selected.
- Excel schedule export remains separate.
- Focused GA regression tests.

## Current drawing assumptions and limitations
- Legacy prompts that omit physical dimensions retain the compatibility envelope 1200 x 2000 x 600 mm and 2 sections. The prompt route adds an engineering note when those defaults are used.
- The present GA engine creates generic compartment and feeder-space geometry. It does not yet select or size real breakers, meters, CTs, busbars, cable lugs, terminals, wiring ducts, ventilation, or manufacturer-specific equipment.
- The side elevation is an indicative enclosure depth view, not a manufacturing detail.
- No thermal, short-circuit, IP, clearance, protection-coordination, cable-ampacity, or IEC 61439 verification is claimed.
- Treat all output as preliminary until checked and approved by a qualified panel engineer.

## Validation performed in this environment
- Python syntax compilation for supplied Python source files.
- Four focused GA tests passed.
- Sample PDF generated and checked as a one-page PDF.
- Sample DXF generated, re-opened with ezdxf, and checked for the requested 2400 x 2200 x 800 mm dimensions, 3 sections and 9 feeders.

## Important: supplied ZIP was a source subset, not a complete runnable project
The uploaded archive does not include required `engineering_core` and `connection_engine` packages, the full component catalogue/data, or a full frontend source tree. Consequently, the complete existing FastAPI application test suite could not be collected here (`ModuleNotFoundError: ollama` and missing project packages). The focused GA engine tests pass, but the full project cannot honestly be certified or called error-free until the missing source folders and actual project environment are supplied.

## Apply
Copy the updated `backend`, `drawing_engine`, and `tests` folders into the matching project folders after backing up the local project. Keep your existing `.venv`, datasets and workspace files.
