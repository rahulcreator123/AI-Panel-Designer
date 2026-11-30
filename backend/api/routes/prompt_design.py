from __future__ import annotations

import json
import uuid

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from backend.api.routes import workspace
from backend.ai.ollama_client import DEFAULT_MODEL, OLLAMA_HOST
from drawing_engine.output_generator import (
    build_output_package,
    build_sld_layout,
)

router = APIRouter()


class PromptDesignRequest(BaseModel):
    prompt: str = Field(min_length=10, max_length=10000)


EXTRACTION_INSTRUCTIONS = """
Extract an electrical panel specification from the user's prompt.
Return ONLY valid JSON. Do not include markdown.

Required JSON structure:
{
  "project_name": "string",
  "panel_name": "string",
  "category": "MCC, MDB, SMDB, DB, APFC, PLC, VFD, CUSTOM, or other",
  "system_voltage_v": number or null,
  "frequency_hz": number or null,
  "phase_count": 1 or 3 or null,
  "circuits": [
    {
      "tag": "string",
      "description": "string",
      "phase_count": 1 or 3 or null,
      "voltage_v": number or null,
      "power_kw": number or null,
      "power_factor": number or null,
      "efficiency": number or null,
      "quantity": integer or null
    }
  ],
  "engineering_notes": "string"
}

Rules:
- Extract only information explicitly supplied by the user.
- Do not invent voltage, frequency, phase count, power, power factor,
  efficiency, cable ratings, protective-device ratings or fault levels.
- Use null for missing numerical values.
- Do not assume a motor's power factor or efficiency.
- If one circuit has no stated voltage or phase count, use null;
  the application may inherit these from the panel only when supplied.
- Give each circuit a unique short tag if the user did not provide one.
- Do not select breakers, cables, busbars or manufacturer products.
- Quantity may be 1 when the user describes one load.
"""


def _extract_prompt(prompt: str) -> dict:
    payload = {
        "model": DEFAULT_MODEL,
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "system",
                "content": EXTRACTION_INSTRUCTIONS,
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "options": {"temperature": 0},
    }

    try:
        response = httpx.post(
            f"{OLLAMA_HOST}/api/chat",
            json=payload,
            timeout=httpx.Timeout(connect=30.0, read=1800.0, write=120.0, pool=30.0),
        )
        response.raise_for_status()
        content = response.json()["message"]["content"]
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError("The model did not return a JSON object.")
        return data
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Qwen extraction failed: {exc}",
        )


@router.post("/design-from-prompt")
def design_from_prompt(request: PromptDesignRequest):
    data = _extract_prompt(request.prompt)

    # Check critical panel inputs before creating anything.
    missing = []

    for field in ("system_voltage_v", "frequency_hz", "phase_count"):
        if data.get(field) is None:
            missing.append(field)

    circuits_data = data.get("circuits")
    if not isinstance(circuits_data, list) or not circuits_data:
        missing.append("at least one circuit with its load details")
        circuits_data = []

    normalized_circuits = []

    for index, item in enumerate(circuits_data, start=1):
        if not isinstance(item, dict):
            missing.append(f"circuit {index}: valid circuit details")
            continue

        tag = item.get("tag") or f"FDR-{index:02d}"
        voltage = item.get("voltage_v")
        phases = item.get("phase_count")

        if voltage is None:
            voltage = data.get("system_voltage_v")
        if phases is None:
            phases = data.get("phase_count")

        for field in ("power_kw", "power_factor", "efficiency"):
            if item.get(field) is None:
                missing.append(f"{tag}: {field}")

        if voltage is None:
            missing.append(f"{tag}: voltage_v")
        if phases is None:
            missing.append(f"{tag}: phase_count")

        normalized_circuits.append({
            "circuit_id": str(uuid.uuid4()),
            "tag": tag,
            "description": item.get("description") or "Unspecified load",
            "phase_count": phases,
            "voltage_v": voltage,
            "power_kw": item.get("power_kw"),
            "power_factor": item.get("power_factor"),
            "efficiency": item.get("efficiency"),
            "quantity": item.get("quantity") or 1,
            "cable_rating_a": None,
            "protective_device_rating_a": None,
            "notes": "Values extracted from user prompt; verify before design approval.",
        })

    if missing:
        return {
            "status": "NEEDS_INFORMATION",
            "message": (
                "Qwen understood the request, but critical engineering "
                "inputs are missing. No project has been saved."
            ),
            "missing_inputs": list(dict.fromkeys(missing)),
            "extracted_data": data,
            "model": DEFAULT_MODEL,
        }

    try:
        circuits = [
            workspace.Circuit.model_validate(item)
            for item in normalized_circuits
        ]

        tags = [c.tag.casefold() for c in circuits]
        if len(tags) != len(set(tags)):
            raise ValueError("Circuit tags must be unique.")

        project = workspace.PanelWorkspace(
            project_id=str(uuid.uuid4()),
            project_name=data.get("project_name") or "AI Generated Panel Project",
            panel_name=data.get("panel_name") or "PANEL-01",
            category=data.get("category") or "CUSTOM",
            system_voltage_v=data["system_voltage_v"],
            frequency_hz=data["frequency_hz"],
            phase_count=data["phase_count"],
            circuits=circuits,
            engineering_notes=(
                (data.get("engineering_notes") or "")
                + "\nGenerated from a natural-language prompt using "
                + DEFAULT_MODEL
                + ". Preliminary output; engineering review required."
            ),
        )

        # Save through the existing workspace storage implementation.
        workspace._save(project)

        summary = workspace.workspace_summary(project.project_id)
        package = build_output_package(project)
        sld = build_sld_layout(package)

        return {
            "status": "PRELIMINARY_DESIGN_CREATED",
            "message": "Qwen extracted the request and the calculation workspace was created.",
            "model": DEFAULT_MODEL,
            "project": project.model_dump(mode="json"),
            "summary": summary,
            "single_line_diagram": sld,
            "outputs": {
                "pdf": f"/api/workspace/designs/{project.project_id}/export/pdf",
                "xlsx": f"/api/workspace/designs/{project.project_id}/export/xlsx",
                "dxf": f"/api/workspace/designs/{project.project_id}/export/dxf",
                "workspace": f"/api/workspace/designs/{project.project_id}",
            },
            "engineering_notice": (
                "Preliminary calculation and drawing output only. "
                "No protective-device selection, cable sizing, busbar "
                "verification, fault-level study, standards compliance "
                "or manufacturing approval is established."
            ),
        }

    except (ValidationError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Extracted design data failed validation: {exc}",
        )
