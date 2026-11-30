from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from component_library.catalogue import (
    add_component,
    get_component,
    search_components,
    initialize_catalogue,
)

router = APIRouter()


class ComponentCreate(BaseModel):
    component_id: str = Field(min_length=1, max_length=100)
    category: str
    manufacturer: str
    product_series: str
    model: str
    description: Optional[str] = None
    rated_voltage_v: Optional[float] = Field(default=None, gt=0)
    rated_current_a: Optional[float] = Field(default=None, gt=0)
    rated_frequency_hz: Optional[float] = Field(default=None, gt=0)
    breaking_capacity_ka: Optional[float] = Field(default=None, gt=0)
    poles: Optional[int] = Field(default=None, gt=0)
    width_mm: Optional[float] = Field(default=None, gt=0)
    height_mm: Optional[float] = Field(default=None, gt=0)
    depth_mm: Optional[float] = Field(default=None, gt=0)
    terminal_data_json: Optional[dict] = None
    datasheet_url: Optional[str] = None
    source_document: Optional[str] = None
    source_revision: Optional[str] = None
    verification_status: str = "UNVERIFIED"
    commercial_use_status: str = "UNKNOWN"


@router.post("/components")
def create_component(request: ComponentCreate):
    try:
        return add_component(request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            raise HTTPException(status_code=409, detail="Component ID already exists")
        raise


@router.get("/components")
def list_components(
    category: Optional[str] = None,
    manufacturer: Optional[str] = None,
    model: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    return {
        "components": search_components(category, manufacturer, model, limit)
    }


@router.get("/components/{component_id}")
def component_detail(component_id: str):
    result = get_component(component_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Component not found")
    return result


initialize_catalogue()
