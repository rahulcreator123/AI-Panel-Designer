from __future__ import annotations

from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Literal

from backend.api.routes import workspace
from connection_engine.topology.connection_validator import validate_topology
from drawing_engine.output_generator import (
    build_output_package, build_sld_layout, make_pdf, make_excel, make_dxf
)

router = APIRouter()


class TopologyInput(BaseModel):
    components: list[dict] = Field(default_factory=list)
    terminals: list[dict] = Field(default_factory=list)
    connections: list[dict] = Field(default_factory=list)


@router.get("/designs/{project_id}/outputs")
def design_outputs(project_id: str):
    project = workspace._load(project_id)
    return build_output_package(project)


@router.get("/designs/{project_id}/sld")
def design_sld(project_id: str):
    project = workspace._load(project_id)
    package = build_output_package(project)
    return build_sld_layout(package)


@router.post("/designs/{project_id}/terminal-schedule")
def terminal_schedule(project_id: str, data: TopologyInput):
    workspace._load(project_id)
    try:
        result = validate_topology(data.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    return {
        "project_id": project_id,
        "status": result["status"],
        "rows": result["connection_schedule"],
        "errors": result["errors"],
        "warnings": result["warnings"],
        "scope": result["scope"],
        "engineering_review_required": True,
    }


@router.get("/designs/{project_id}/export/{file_format}")
def export_design(project_id: str, file_format: Literal["pdf", "xlsx", "dxf"]):
    project = workspace._load(project_id)
    package = build_output_package(project)

    try:
        if file_format == "pdf":
            content = make_pdf(package)
            media = "application/pdf"
        elif file_format == "xlsx":
            content = make_excel(package)
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            content = make_dxf(package)
            media = "application/dxf"
    except Exception as exc:
        raise HTTPException(500, f"Export generation failed: {exc}")

    filenames = {
        "pdf": f"{project.project_id}_panel_GA_drawing.pdf",
        "xlsx": f"{project.project_id}_schedules.xlsx",
        "dxf": f"{project.project_id}_panel_GA_editable.dxf",
    }

    return StreamingResponse(
        BytesIO(content),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filenames[file_format]}"'},
    )
