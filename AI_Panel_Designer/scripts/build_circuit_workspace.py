from pathlib import Path
import shutil, sys, subprocess, datetime

ROOT = Path(r"D:\Panel_Designer")
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
BACKUP = ROOT / "backups" / f"circuit_workspace_{STAMP}"
FILES = {
"backend/api/routes/workspace.py": r'''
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
    panel_name: str = Field(min_length=1, max_length=120)
    category: str = "CUSTOM"
    system_voltage_v: float = Field(gt=0)
    frequency_hz: float = Field(default=50, gt=0)
    phase_count: Literal[1, 3]
    circuits: list[Circuit] = Field(default_factory=list)
    engineering_notes: str = ""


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
    current = float(result.current_a) * circuit.quantity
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
        "calculated_current_a_per_unit": round(float(result.current_a), 4),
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
''',
"tests/master_build/test_workspace.py": r'''
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app
from backend.api.routes import workspace


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_store = workspace.STORE
        workspace.STORE = Path(self.temp.name)

    def tearDown(self):
        workspace.STORE = self.old_store
        self.temp.cleanup()

    def payload(self):
        return {
            "project_name": "Test Project",
            "panel_name": "MDB-01",
            "system_voltage_v": 415,
            "phase_count": 3,
            "circuits": [
                {
                    "tag": "FDR-01",
                    "description": "Test three phase load",
                    "phase_count": 3,
                    "voltage_v": 415,
                    "power_kw": 10,
                    "power_factor": 0.9,
                    "efficiency": 0.95,
                    "quantity": 1,
                    "cable_rating_a": 30,
                    "protective_device_rating_a": 25
                }
            ]
        }

    def test_create_get_and_persist(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        self.assertEqual(created.status_code, 201, created.text)
        pid = created.json()["project"]["project_id"]
        fetched = self.client.get(f"/api/workspace/designs/{pid}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["panel_name"], "MDB-01")

    def test_summary_calculates_current_and_flags_screening(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        pid = created.json()["project"]["project_id"]
        result = self.client.get(f"/api/workspace/designs/{pid}/summary")
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertEqual(data["circuit_count"], 1)
        self.assertGreater(data["circuits"][0]["calculated_current_a_total"], 0)
        self.assertEqual(data["failed_screening_checks"], 1)
        self.assertEqual(data["status"], "ENGINEERING_REVIEW_REQUIRED")

    def test_missing_optional_ratings_are_not_checked(self):
        payload = self.payload()
        payload["circuits"][0].pop("cable_rating_a")
        payload["circuits"][0].pop("protective_device_rating_a")
        created = self.client.post("/api/workspace/designs", json=payload)
        pid = created.json()["project"]["project_id"]
        data = self.client.get(f"/api/workspace/designs/{pid}/summary").json()
        self.assertEqual(data["not_checked_items"], 2)

    def test_duplicate_tags_rejected(self):
        payload = self.payload()
        payload["circuits"].append({**payload["circuits"][0], "circuit_id": "second-id"})
        response = self.client.post("/api/workspace/designs", json=payload)
        self.assertEqual(response.status_code, 422)

    def test_unknown_project_returns_404(self):
        response = self.client.get("/api/workspace/designs/00000000-0000-0000-0000-000000000000")
        self.assertEqual(response.status_code, 404)

    def test_circuit_schedule(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        pid = created.json()["project"]["project_id"]
        response = self.client.get(f"/api/workspace/designs/{pid}/circuit-schedule")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["rows"]), 1)


if __name__ == "__main__":
    unittest.main()
'''
}

def main():
    if not (ROOT / ".venv" / "Scripts" / "python.exe").exists():
        raise SystemExit("Virtual environment missing; no changes made.")
    main_file = ROOT / "backend" / "main.py"
    source = main_file.read_text(encoding="utf-8-sig")
    marker = "from backend.api.routes.workspace import router as workspace_router"
    if marker not in source:
        source += (
            "\n\n" + marker +
            "\napp.include_router(workspace_router, prefix=\"/api/workspace\", tags=[\"Design Workspace\"])\n"
        )
    else:
        print("Workspace router already registered; preserving existing registration.")

    changed = [main_file]
    for rel, content in FILES.items():
        target = ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            changed.append(target)

    BACKUP.mkdir(parents=True, exist_ok=True)
    for path in changed:
        if path.exists():
            dest = BACKUP / path.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)

    for rel, content in FILES.items():
        target = ROOT / rel
        if target.exists():
            existing = target.read_text(encoding="utf-8")
            if existing != content:
                raise SystemExit(f"Refusing to overwrite existing different file: {rel}. Backup: {BACKUP}")
        else:
            target.write_text(content.lstrip("\n"), encoding="utf-8")

    main_file.write_text(source, encoding="utf-8")
    print(f"BACKUP: {BACKUP}")
    print("Created circuit workspace API and regression tests.")

    py = ROOT / ".venv" / "Scripts" / "python.exe"
    compile_result = subprocess.run(
        [str(py), "-c",
         "import pathlib,py_compile,sys; root=pathlib.Path('.'); files=list(root.rglob('*.py')); "
         "files=[p for p in files if '.venv' not in p.parts and 'backups' not in p.parts]; "
         "[py_compile.compile(str(p),doraise=True) for p in files]; print('COMPILED',len(files),'PYTHON FILES')"],
        cwd=ROOT, capture_output=True, text=True
    )
    print(compile_result.stdout, end="")
    if compile_result.returncode:
        print(compile_result.stderr)
        raise SystemExit("Syntax compilation failed. Restore from backup if needed.")

    test = subprocess.run(
        [str(py), "-m", "unittest", "discover", "-s", "tests/master_build", "-p", "test_*.py", "-v"],
        cwd=ROOT, capture_output=True, text=True
    )
    log = ROOT / "documentation" / f"circuit_workspace_tests_{STAMP}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(test.stdout + test.stderr, encoding="utf-8")
    print(test.stdout)
    print(test.stderr)
    print("TEST EXIT CODE:", test.returncode)
    print("TEST LOG:", log)
    if test.returncode:
        raise SystemExit(f"TESTS FAILED. Backup: {BACKUP}. Inspect log before continuing.")
    print("BUILD BATCH PASSED. This is a circuit-workspace foundation, not a certified panel design system.")

if __name__ == "__main__":
    main()
