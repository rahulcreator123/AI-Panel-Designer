# AI Panel Designer — Consolidated Source Bundle

This archive combines the source subset uploaded by the user with the latest supplied GA drawing and component-identification patch.

## What is included
- FastAPI backend source files that were present in the uploaded source archive.
- Existing prompt-design, workspace, calculation, protection, component and output route files.
- Parametric GA drawing engine and PDF/DXF exporters from the supplied patch.
- Component identification metadata (tag, name, function, location, rating and selection status).
- Focused GA tests supplied with the patch.
- Sample PDF, editable DXF and preview image in `SAMPLE_OUTPUTS`.

## Important scope and verification notice
This is a consolidated source bundle based on the uploaded `PanelDesigner_Source.zip`, which was a source subset, not a complete runnable copy of the user's local project. The archive does not contain the missing `engineering_core` and `connection_engine` packages or a complete component catalogue/database and full frontend source. Therefore it is NOT certified as a complete standalone application, and the full FastAPI app/test suite has not been verified from this archive.

The Ollama model weights are NOT included. The local model remains separately installed in Ollama (for example `qwen3-coder:30b`). This bundle contains application source, not a new trained AI model.

## Installation into the existing local project
1. Back up `D:\Panel_Designer`.
2. Extract this archive.
3. Copy/merge the contents of `AI_Panel_Designer` into `D:\Panel_Designer`, preserving your existing `.venv`, Ollama models, datasets, user workspaces and generated outputs.
4. Do not delete or replace folders that are present locally but absent from this archive.
5. Install any missing Python dependencies only after checking the existing `requirements.txt`.
6. Run the focused tests first, then the complete test suite from the project root:
   `python -m pytest -q .\tests`
7. Start the existing backend using its original project start command and check `/docs`.

## Engineering safety
The GA is a preliminary physical arrangement. A label such as MCB/MCCB/ACB is not a selected or sized device. Actual selection requires load characteristics, prospective fault current, supply and earthing arrangement, coordination, manufacturer catalogue data, enclosure thermal/short-circuit design, clearances and applicable standards review. The software must not claim construction approval or IEC compliance without documented verification by a qualified engineer.
