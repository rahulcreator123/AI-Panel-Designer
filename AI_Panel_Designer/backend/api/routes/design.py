from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from backend.api.schemas.panel_models import PanelDesign
from connection_engine.topology.graph import build_connection_graph
from validation_engine.electrical_validator import validate_electrical_design

router = APIRouter()


@router.post("/validate")
def validate_panel_design(design: PanelDesign):
    """
    Checks structural consistency only.
    This is not an electrical safety or standards certification.
    """
    return {
        "design_id": design.design_id,
        "status": "structurally_valid",
        "structural_checks": {
            "unique_component_ids": True,
            "unique_terminal_ids": True,
            "unique_connection_ids": True,
            "terminal_component_references": True,
            "connection_terminal_references": True,
            "no_self_connections": True,
            "no_duplicate_connections": True
        },
        "counts": {
            "components": len(design.components),
            "terminals": len(design.terminals),
            "connections": len(design.connections)
        },
        "engineering_review_required": True,
        "message": (
            "Structural checks passed. Electrical calculations, "
            "ratings, protection coordination, standards compliance "
            "and engineer approval are not yet verified."
        )
    }


@router.post("/analyze-connections")
def analyze_connections(design: PanelDesign):
    """
    Analyze declared terminal connectivity only.
    This does not verify electrical compatibility, ratings or safety.
    """
    return build_connection_graph(design)


@router.post("/electrical-validation")
def electrical_design_validation(design: PanelDesign):
    """Run preliminary electrical screening; engineering review remains mandatory."""
    return validate_electrical_design(design)
