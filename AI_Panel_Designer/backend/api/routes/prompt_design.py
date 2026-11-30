from __future__ import annotations

import json
import re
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
  "customer_name": "string or null",
  "components": [{"tag":"string","name":"string","function":"string","location":"string","rating":"string or null"}],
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
  "engineering_notes": "string",
  "enclosure_width_mm": number or null,
  "enclosure_height_mm": number or null,
  "enclosure_depth_mm": number or null,
  "section_count": integer or null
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
- Extract customer-specified component names and tags only; do not invent component ratings or models.
- Quantity may be 1 when the user describes one load.
- Extract enclosure width, height, depth in mm and section count only when stated.
- Never invent physical dimensions; return null when absent.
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
            timeout=240.0,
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

def _extract_physical_dimensions(prompt: str, data: dict) -> dict:
    """Use explicit dimension labels/triplets as a deterministic fallback to LLM extraction."""
    result = dict(data)
    triplet = re.search(
        r"(?<!\d)(\d{3,5})\s*[x×]\s*(\d{3,5})\s*[x×]\s*(\d{3,5})\s*mm\b",
        prompt, re.IGNORECASE
    )
    if triplet:
        result["enclosure_width_mm"] = float(triplet.group(1))
        result["enclosure_height_mm"] = float(triplet.group(2))
        result["enclosure_depth_mm"] = float(triplet.group(3))
    patterns = {
        "enclosure_width_mm": r"\b(?:width|wide|W)\s*(?:of|[:=])?\s*(\d{3,5})\s*mm\b",
        "enclosure_height_mm": r"\b(?:height|high|H)\s*(?:of|[:=])?\s*(\d{3,5})\s*mm\b",
        "enclosure_depth_mm": r"\b(?:depth|deep|D)\s*(?:of|[:=])?\s*(\d{3,5})\s*mm\b",
    }
    for field, pattern in patterns.items():
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            result[field] = float(match.group(1))
    section = re.search(r"\b(\d{1,2})\s*sections?\b", prompt, re.IGNORECASE)
    if section:
        result["section_count"] = int(section.group(1))
    return result


def design_from_prompt(request: PromptDesignRequest):
    data = _extract_physical_dimensions(request.prompt, _extract_prompt(request.prompt))

    # Check critical panel inputs before creating anything.
    missing = []

    for field in ("system_voltage_v", "frequency_hz", "phase_count",
                  "enclosure_width_mm", "enclosure_height_mm", "enclosure_depth_mm"):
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
            customer_name=data.get("customer_name") or "CUSTOMER NOT SPECIFIED",
            panel_name=data.get("panel_name") or "PANEL-01",
            category=data.get("category") or "CUSTOM",
            system_voltage_v=data["system_voltage_v"],
            frequency_hz=data["frequency_hz"],
            phase_count=data["phase_count"],
            enclosure_width_mm=data.get("enclosure_width_mm") or 1200,
            enclosure_height_mm=data.get("enclosure_height_mm") or 2000,
            enclosure_depth_mm=data.get("enclosure_depth_mm") or 600,
            section_count=data.get("section_count") or max(2, min(24, 1 + (len(circuits) + 3) // 4)),
            components=data.get("components") or [],
            circuits=circuits,
            engineering_notes=(
                (data.get("engineering_notes") or "")
                + "\nGenerated from a natural-language prompt using "
                + DEFAULT_MODEL
                + (". Section count was automatically estimated from feeder count because it was not supplied."
                   if data.get("section_count") is None else "")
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
