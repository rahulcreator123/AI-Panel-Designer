from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engineering_core.protection.protection_checks import cable_protection_check

router = APIRouter()


class CableProtectionRequest(BaseModel):
    design_current_a: float = Field(gt=0)
    cable_tabulated_rating_a: float = Field(gt=0)
    protective_device_rating_a: float = Field(gt=0)
    ambient_factor: float = Field(default=1.0, gt=0, le=1)
    grouping_factor: float = Field(default=1.0, gt=0, le=1)
    installation_factor: float = Field(default=1.0, gt=0, le=1)
    breaking_capacity_ka: Optional[float] = Field(default=None, gt=0)
    prospective_fault_current_ka: Optional[float] = Field(default=None, gt=0)
    conventional_operating_current_a: Optional[float] = Field(default=None, gt=0)


@router.post("/cable-protection-check")
def api_cable_protection_check(request: CableProtectionRequest):
    try:
        return cable_protection_check(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
