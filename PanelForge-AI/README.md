# PanelForge AI

PanelForge AI is a Forge Custom UI issue-panel application for preliminary electrical panel engineering. It combines deterministic browser-side calculations and diagram generation with Jira work-item context. It is not a construction, certification or approval system.

## Project overview

- deterministic natural-language parsing;
- structured panel and feeder specifications;
- three-phase and single-phase current calculations;
- conservative voltage-drop and protection-screening functions;
- SVG single-line diagrams;
- schematic front and side general-arrangement diagrams;
- preliminary bill of materials;
- cable schedule CSV;
- printable/report JSON and SVG exports;
- Jira issue context integration;
- design-review status workflow.

All generated designs are marked preliminary and require qualified engineering review.

## Architecture

- `manifest.yml` declares one Jira issue-panel Custom UI resource and one resolver.
- `src/index.js` calls Jira REST with `api.asUser()` and returns only required issue context.
- `static/hello-world/src/App.js` provides the responsive React workspace.
- `static/hello-world/src/engineering.js` ports supported deterministic formulas and parsers from the original Python implementation.
- `static/hello-world/src/engineering.test.js` verifies formulas and parsers.
- No external AI API or paid Forge LLM is used.

## Original project functionality

The original project under `/workspaces/AI-Panel-Designer` contains:

- `engineering_core/calculations/electrical_calculations.py`;
- `engineering_core/protection/protection_checks.py`;
- `drawing_engine/dynamic_ga.py`;
- `validation_engine/electrical_validator.py`;
- `component_library/catalogue.py`;
- FastAPI backend routes and workspace models;
- the original frontend;
- a local Ollama/Qwen integration.

The original Ollama integration depends on localhost Ollama and a locally hosted model. It is not deployed or required by Forge. It remains in the original project for local use only. The Forge build uses deterministic parsing and clearly identifies that genuine AI inference is not used.

## Setup

Requirements:

- Node.js and npm;
- Forge CLI authenticated to the development environment;
- access to the already registered app.

No credentials are stored in source files.

```bash
cd /workspaces/AI-Panel-Designer/PanelForge-AI/static/hello-world
npm install
npm run build

cd /workspaces/AI-Panel-Designer/PanelForge-AI
ATL_FORGE_ATTRIBUTION_SKILL_NAME=forge-app-builder forge lint
```

## Testing

Frontend engine tests:

```bash
cd /workspaces/AI-Panel-Designer/PanelForge-AI/static/hello-world
CI=true npm test -- --watchAll=false
```

Production build:

```bash
npm run build
```

Original Python calculation tests:

```bash
cd /workspaces/AI-Panel-Designer
python -m unittest tests/master_build/test_electrical_calculations.py
```

Forge manifest validation:

```bash
cd /workspaces/AI-Panel-Designer/PanelForge-AI
ATL_FORGE_ATTRIBUTION_SKILL_NAME=forge-app-builder forge lint
```

Some original integration tests require dependencies or local services that are not present in the Codespace. The optional Ollama package and local model are not downloaded or required.

## Deployment

No deployment or installation is performed without explicit approval.

After approval, development deployment:

```bash
cd /workspaces/AI-Panel-Designer/PanelForge-AI
ATL_FORGE_ATTRIBUTION_SKILL_NAME=forge-app-builder forge deploy --non-interactive --e development
```

Installation-link generation:

```bash
ATL_FORGE_ATTRIBUTION_SKILL_NAME=forge-app-builder forge install --help
```

Use the exact site URL, `jira`, and `development` values supplied or confirmed for the target environment:

```bash
ATL_FORGE_ATTRIBUTION_SKILL_NAME=forge-app-builder forge install --non-interactive --site <site-url> --product jira --environment development
```

The app declares only `read:jira-work`. If scopes change later, reinstall or upgrade explicitly.

## Free-tier usage strategy

- run calculations and diagram generation in the browser;
- make only one Jira context read on issue context load/change;
- avoid persistent storage and backend writes;
- do not download large models;
- do not call external paid APIs;
- use the Forge development environment for local demonstration.

Browser session storage is used only for review status. It is not Jira or cross-device data storage.

## Codegeist demonstration script

1. Open PanelForge AI in a Jira issue panel.
2. Load the example electrical panel requirements.
3. Generate the deterministic design.
4. Review the parsed voltage, phase count, enclosure dimensions and feeder schedule.
5. Enter a feeder power in kW to demonstrate calculated current.
6. Open the Validation section and explain the limitations.
7. Open the Bill of Materials section.
8. Download the SLD SVG, GA SVG, cable CSV and design JSON.
9. Print/save the preliminary report.
10. State that the output is preliminary and needs qualified engineering review.

## Known limitations

- no complete manufacturer catalogue or verified datasheet selection;
- no certified cable ampacity, short-circuit, thermal, earthing or coordination analysis;
- no exact enclosure or component mechanical fit;
- no local Ollama model in the Forge deployment;
- no persistent design storage;
- no production publishing or deployment.

## Engineering safety disclaimer

PanelForge AI is an engineering aid, not an engineering certification. The software does not establish IEC/IS/NEMA compliance, electrical safety, short-circuit withstand, cable ampacity, protection coordination, thermal performance or construction approval. Use qualified engineering review and verified manufacturer/project data.
