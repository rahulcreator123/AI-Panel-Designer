from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engineering_core.calculations.electrical_calculations import (
    three_phase_current,
    single_phase_current,
    three_phase_voltage_drop,
    cable_ampacity_check,
    copper_busbar_resistance,
    busbar_resistive_power,
)

router = APIRouter()


class ThreePhaseCurrentRequest(BaseModel):
    power_kw: float = Field(gt=0)
    voltage_v: float = Field(gt=0)
    power_factor: float = Field(gt=0, le=1)
    efficiency: float = Field(default=1.0, gt=0, le=1)


class SinglePhaseCurrentRequest(BaseModel):
    power_kw: float = Field(gt=0)
    voltage_v: float = Field(gt=0)
    power_factor: float = Field(gt=0, le=1)
    efficiency: float = Field(default=1.0, gt=0, le=1)


class VoltageDropRequest(BaseModel):
    current_a: float = Field(gt=0)
    length_m: float = Field(gt=0)
    resistance_ohm_per_km: float = Field(ge=0)
    reactance_ohm_per_km: float = Field(ge=0)
    voltage_v: float = Field(gt=0)
    power_factor: float = Field(gt=0, le=1)


class CableCheckRequest(BaseModel):
    load_current_a: float = Field(gt=0)
    cable_rating_a: float = Field(gt=0)


class BusbarResistanceRequest(BaseModel):
    length_m: float = Field(gt=0)
    area_mm2: float = Field(gt=0)
    resistivity_ohm_mm2_per_m: float = Field(
        default=0.017241, gt=0
    )


class BusbarHeatingRequest(BaseModel):
    current_a: float = Field(gt=0)
    resistance_ohm: float = Field(gt=0)


def calculate(function, *args):
    try:
        return asdict(function(*args))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Calculation failed: {exc}"
        )


@router.post("/three-phase-current")
def api_three_phase_current(request: ThreePhaseCurrentRequest):
    return calculate(
        three_phase_current,
        request.power_kw,
        request.voltage_v,
        request.power_factor,
        request.efficiency,
    )


@router.post("/single-phase-current")
def api_single_phase_current(request: SinglePhaseCurrentRequest):
    return calculate(
        single_phase_current,
        request.power_kw,
        request.voltage_v,
        request.power_factor,
        request.efficiency,
    )


@router.post("/voltage-drop")
def api_voltage_drop(request: VoltageDropRequest):
    return calculate(
        three_phase_voltage_drop,
        request.current_a,
        request.length_m,
        request.resistance_ohm_per_km,
        request.reactance_ohm_per_km,
        request.voltage_v,
        request.power_factor,
    )


@router.post("/cable-rating-check")
def api_cable_rating_check(request: CableCheckRequest):
    return cable_ampacity_check(
        request.load_current_a,
        request.cable_rating_a,
    )


@router.post("/busbar-resistance")
def api_busbar_resistance(request: BusbarResistanceRequest):
    return calculate(
        copper_busbar_resistance,
        request.length_m,
        request.area_mm2,
        request.resistivity_ohm_mm2_per_m,
    )


@router.post("/busbar-power-loss")
def api_busbar_power_loss(request: BusbarHeatingRequest):
    return calculate(
        busbar_resistive_power,
        request.current_a,
        request.resistance_ohm,
    )
