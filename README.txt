PROFESSIONAL PRELIMINARY GA DRAWING UPGRADE

This patch replaces ONLY drawing_engine/dynamic_ga.py.
It keeps the existing GA API, frontend and legacy calculation routes.

1. Stop the server with Ctrl+C.
2. Extract this ZIP into a separate folder (e.g. D:\GA_Upgrade).
3. Run PowerShell:
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\GA_Upgrade\INSTALL_UPGRADE.ps1"
4. Restart:
   cd D:\Panel_Designer
   & .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
5. Open http://127.0.0.1:8000/ui/ and press Ctrl+F5.

PDF, SVG and DXF share the same dimensional geometry.
Device envelopes are schematic, not verified manufacturer footprints.
Do not use as a construction or fabrication drawing without engineering review.
