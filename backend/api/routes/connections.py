from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Literal

from connection_engine.topology.connection_validator import validate_topology


router = APIRouter()


class ComponentNode(BaseModel):
    component_id: str = Field(min_length=1)
    category: str = "UNSPECIFIED"


class TerminalNode(BaseModel):
    terminal_id: str = Field(min_length=1)
    component_id: str = Field(min_length=1)
    name: str = Field(default="")
    direction: Literal["SOURCE", "SINK", "BIDIRECTIONAL"] = "BIDIRECTIONAL"
    voltage_class: str | None = None
    required: bool = False


class ConnectionNode(BaseModel):
    from_terminal: str = Field(min_length=1)
    to_terminal: str = Field(min_length=1)
    wire_number: str | None = None
    description: str = ""


class TopologyRequest(BaseModel):
    components: list[ComponentNode] = []
    terminals: list[TerminalNode] = []
    connections: list[ConnectionNode] = []


@router.post("/validate")
def validate_connections(request: TopologyRequest):
    try:
        result = validate_topology(request.model_dump())
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/schedule")
def generate_connection_schedule(request: TopologyRequest):
    try:
        result = validate_topology(request.model_dump())
        return {
            "status": result["status"],
            "connection_count": result["connection_count"],
            "connection_schedule": result["connection_schedule"],
            "errors": result["errors"],
            "warnings": result["warnings"],
            "scope": result["scope"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

