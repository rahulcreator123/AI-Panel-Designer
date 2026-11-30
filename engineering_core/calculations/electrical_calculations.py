"""Deterministic electrical calculations.

Results are calculation aids, not certification or design approval.
All conductor ratings and installation assumptions must be supplied
from verified manufacturer data and applicable engineering standards.
"""

from dataclasses import dataclass
import math


@dataclass
class CalculationResult:
    value: float
    unit: str
    formula: str
    assumptions: list
    warnings: list


def _positive(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and greater than zero")


def three_phase_current(power_kw, voltage_v, power_factor, efficiency=1.0):
    _positive("power_kw", power_kw)
    _positive("voltage_v", voltage_v)
    _positive("power_factor", power_factor)
    _positive("efficiency", efficiency)

    if power_factor > 1 or efficiency > 1:
        raise ValueError("Power factor and efficiency cannot exceed 1")

    current = (
        power_kw * 1000
        / (math.sqrt(3) * voltage_v * power_factor * efficiency)
    )

    return CalculationResult(
        current, "A",
        "I = P / (sqrt(3) x V x PF x efficiency)",
        ["Balanced three-phase load", "Line-to-line RMS voltage"],
        ["Verify load duty, harmonics and applicable design conditions."]
    )


def single_phase_current(power_kw, voltage_v, power_factor, efficiency=1.0):
    _positive("power_kw", power_kw)
    _positive("voltage_v", voltage_v)
    _positive("power_factor", power_factor)
    _positive("efficiency", efficiency)

    if power_factor > 1 or efficiency > 1:
        raise ValueError("Power factor and efficiency cannot exceed 1")

    current = power_kw * 1000 / (
        voltage_v * power_factor * efficiency
    )

    return CalculationResult(
        current, "A",
        "I = P / (V x PF x efficiency)",
        ["Single-phase load", "RMS voltage"],
        ["Verify load duty and installation conditions."]
    )


def three_phase_voltage_drop(
    current_a, length_m, resistance_ohm_per_km,
    reactance_ohm_per_km, voltage_v, power_factor
):
    for name, value in [
        ("current_a", current_a),
        ("length_m", length_m),
        ("voltage_v", voltage_v),
        ("power_factor", power_factor),
    ]:
        _positive(name, value)

    if resistance_ohm_per_km < 0 or reactance_ohm_per_km < 0:
        raise ValueError("Resistance and reactance cannot be negative")

    if not all(math.isfinite(v) for v in (
        resistance_ohm_per_km, reactance_ohm_per_km
    )):
        raise ValueError("Impedance values must be finite")

    if power_factor > 1:
        raise ValueError("Power factor cannot exceed 1")

    sin_phi = math.sqrt(1 - power_factor ** 2)

    drop_v = (
        math.sqrt(3) * current_a * length_m / 1000
        * (
            resistance_ohm_per_km * power_factor
            + reactance_ohm_per_km * sin_phi
        )
    )

    percentage = drop_v / voltage_v * 100

    return CalculationResult(
        drop_v, "V",
        "dV = sqrt(3) x I x L x (R x PF + X x sin(phi))",
        [
            "Balanced three-phase circuit",
            "R and X are supplied per conductor per kilometre",
            "Steady-state calculation"
        ],
        [
            f"Voltage drop percentage: {percentage:.3f}%",
            "Verify conductor operating temperature and installation data."
        ]
    )


def cable_ampacity_check(load_current_a, cable_rating_a):
    _positive("load_current_a", load_current_a)
    _positive("cable_rating_a", cable_rating_a)

    margin = cable_rating_a - load_current_a

    return {
        "load_current_a": load_current_a,
        "cable_rating_a": cable_rating_a,
        "margin_a": margin,
        "passes_supplied_rating_check": margin >= 0,
        "warnings": [
            "Supplied cable rating must already include applicable correction factors.",
            "This check does not verify short-circuit withstand or protective coordination."
        ]
    }


def copper_busbar_resistance(
    length_m, area_mm2, resistivity_ohm_mm2_per_m=0.017241
):
    _positive("length_m", length_m)
    _positive("area_mm2", area_mm2)
    _positive("resistivity", resistivity_ohm_mm2_per_m)

    resistance = resistivity_ohm_mm2_per_m * length_m / area_mm2

    return CalculationResult(
        resistance, "ohm",
        "R = rho x L / A",
        ["Uniform copper conductor", "DC resistance approximation"],
        [
            "Temperature correction, AC skin effect and proximity effect are not included.",
            "This is not a busbar thermal or short-circuit withstand verification."
        ]
    )


def busbar_resistive_power(current_a, resistance_ohm):
    _positive("current_a", current_a)
    _positive("resistance_ohm", resistance_ohm)

    power = current_a ** 2 * resistance_ohm

    return CalculationResult(
        power, "W",
        "P = I^2 x R",
        ["Resistive heating only"],
        [
            "Does not predict steady-state temperature rise.",
            "Cooling, enclosure, spacing, orientation, AC effects and ambient conditions are excluded."
        ]
    )
