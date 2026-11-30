from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engineering_core.calculations.electrical_calculations import (
    three_phase_current, single_phase_current
)

router = APIRouter()
ROOT = Path(__file__).resolve().parents[3]
STORE = ROOT / "projects" / "workspace"
ID_PATTERN = re.compile(r"^[a-f0-9-]{36}$")


class Circuit(BaseModel):
    circuit_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tag: str = Field(min_length=1, max_length=40)
    description: str = ""
    phase_count: Literal[1, 3]
    voltage_v: float = Field(gt=0)
    power_kw: float = Field(gt=0)
    power_factor: float = Field(gt=0, le=1)
    efficiency: float = Field(default=1.0, gt=0, le=1)
    quantity: int = Field(default=1, ge=1)
    cable_rating_a: float | None = Field(default=None, gt=0)
    protective_device_rating_a: float | None = Field(default=None, gt=0)
    notes: str = ""


class PanelWorkspace(BaseModel):
    project_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_name: str = Field(min_length=1, max_length=120)
    customer_name: str = Field(default="CUSTOMER NOT SPECIFIED", max_length=120)
    panel_name: str = Field(min_length=1, max_length=120)
    category: str = "CUSTOM"
    system_voltage_v: float = Field(gt=0)
    frequency_hz: float = Field(default=50, gt=0)
    phase_count: Literal[1, 3]
    circuits: list[Circuit] = Field(default_factory=list)
    engineering_notes: str = ""
    # Physical GA inputs. Defaults retain compatibility with earlier projects;
    # prompt-generated projects can override each dimension explicitly.
    enclosure_width_mm: float = Field(default=1200, gt=0, le=20000)
    enclosure_height_mm: float = Field(default=2000, gt=0, le=20000)
    enclosure_depth_mm: float = Field(default=600, gt=0, le=10000)
    section_count: int = Field(default=2, ge=1, le=24)
    # Explicit customer-selected equipment; each item is preserved in GA callouts.
    components: list[dict] = Field(default_factory=list)


def _path(project_id: str) -> Path:
    if not ID_PATTERN.fullmatch(project_id):
        raise HTTPException(400, "Invalid project ID")
    return STORE / f"{project_id}.json"


def _save(project: PanelWorkspace) -> None:
    STORE.mkdir(parents=True, exist_ok=True)
    target = _path(project.project_id)
    payload = project.model_dump(mode="json")
    fd, temporary = tempfile.mkstemp(prefix="panel_", suffix=".tmp", dir=STORE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _load(project_id: str) -> PanelWorkspace:
    target = _path(project_id)
    if not target.exists():
        raise HTTPException(404, "Project not found")
    try:
        return PanelWorkspace.model_validate_json(target.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(500, f"Stored project is invalid: {exc}")


def _circuit_result(circuit: Circuit) -> dict:
    if circuit.phase_count == 3:
        result = three_phase_current(
            circuit.power_kw, circuit.voltage_v,
            circuit.power_factor, circuit.efficiency
        )
    else:
        result = single_phase_current(
            circuit.power_kw, circuit.voltage_v,
            circuit.power_factor, circuit.efficiency
        )
    current = float(result.value) * circuit.quantity
    checks = []
    if circuit.cable_rating_a is None:
        checks.append({
            "check": "cable_ampacity",
            "status": "NOT_CHECKED",
            "reason": "Cable rating has not been supplied."
        })
    else:
        checks.append({
            "check": "cable_ampacity",
            "status": "PASS_SCREENING" if current <= circuit.cable_rating_a else "FAIL_SCREENING",
            "design_current_a": round(current, 4),
            "cable_rating_a": circuit.cable_rating_a,
            "reason": "Simple current-versus-entered-rating comparison only."
        })

    if circuit.protective_device_rating_a is None:
        checks.append({
            "check": "protective_device",
            "status": "NOT_CHECKED",
            "reason": "Protective-device rating has not been supplied."
        })
    else:
        checks.append({
            "check": "device_current_screen",
            "status": "PASS_SCREENING" if current <= circuit.protective_device_rating_a else "FAIL_SCREENING",
            "design_current_a": round(current, 4),
            "device_rating_a": circuit.protective_device_rating_a,
            "reason": "This is not a protection-coordination or device-selection approval."
        })

    return {
        "circuit_id": circuit.circuit_id,
        "tag": circuit.tag,
        "description": circuit.description,
        "phase_count": circuit.phase_count,
        "voltage_v": circuit.voltage_v,
        "power_kw_per_unit": circuit.power_kw,
        "quantity": circuit.quantity,
        "total_power_kw": round(circuit.power_kw * circuit.quantity, 4),
        "calculated_current_a_per_unit": round(float(result.value), 4),
        "calculated_current_a_total": round(current, 4),
        "checks": checks
    }


@router.post("/designs", status_code=201)
def create_workspace(project: PanelWorkspace):
    if len({c.circuit_id for c in project.circuits}) != len(project.circuits):
        raise HTTPException(422, "Circuit IDs must be unique")
    if len({c.tag.casefold() for c in project.circuits}) != len(project.circuits):
        raise HTTPException(422, "Circuit tags must be unique")
    target = _path(project.project_id)
    if target.exists():
        raise HTTPException(409, "Project ID already exists")
    _save(project)
    return {"project": project, "message": "Project saved"}


@router.get("/designs/{project_id}")
def get_workspace(project_id: str):
    return _load(project_id)


@router.put("/designs/{project_id}")
def update_workspace(project_id: str, project: PanelWorkspace):
    _load(project_id)
    if project.project_id != project_id:
        raise HTTPException(422, "Body project_id must match URL project_id")
    if len({c.circuit_id for c in project.circuits}) != len(project.circuits):
        raise HTTPException(422, "Circuit IDs must be unique")
    if len({c.tag.casefold() for c in project.circuits}) != len(project.circuits):
        raise HTTPException(422, "Circuit tags must be unique")
    _save(project)
    return {"project": project, "message": "Project updated"}


@router.get("/designs/{project_id}/summary")
def workspace_summary(project_id: str):
    project = _load(project_id)
    rows = [_circuit_result(c) for c in project.circuits]
    total_kw = sum(x["total_power_kw"] for x in rows)
    total_current = sum(x["calculated_current_a_total"] for x in rows)
    failed = sum(
        1 for row in rows for check in row["checks"]
        if check["status"] == "FAIL_SCREENING"
    )
    unchecked = sum(
        1 for row in rows for check in row["checks"]
        if check["status"] == "NOT_CHECKED"
    )
    return {
        "project_id": project.project_id,
        "project_name": project.project_name,
        "panel_name": project.panel_name,
        "circuit_count": len(rows),
        "total_connected_load_kw": round(total_kw, 4),
        "sum_of_circuit_currents_a": round(total_current, 4),
        "failed_screening_checks": failed,
        "not_checked_items": unchecked,
        "circuits": rows,
        "status": "ENGINEERING_REVIEW_REQUIRED",
        "notice": (
            "Preliminary design workspace only. The sum of circuit currents "
            "is not a diversified panel demand or incomer sizing result. "
            "No standards compliance, protection coordination, short-circuit "
            "withstand, thermal, busbar, cable installation, or manufacturing "
            "approval is established."
        )
    }


@router.get("/designs/{project_id}/circuit-schedule")
def circuit_schedule(project_id: str):
    project = _load(project_id)
    return {
        "project_id": project.project_id,
        "panel_name": project.panel_name,
        "rows": [_circuit_result(c) for c in project.circuits],
        "units": {"power": "kW", "voltage": "V", "current": "A"},
        "notice": "Calculated screening schedule; verify all inputs and selections."
    }
