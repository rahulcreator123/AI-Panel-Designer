"""Preliminary cable and protective-device checks."""

import math


def positive(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and greater than zero")


def cable_protection_check(
    design_current_a,
    cable_tabulated_rating_a,
    protective_device_rating_a,
    ambient_factor=1.0,
    grouping_factor=1.0,
    installation_factor=1.0,
    breaking_capacity_ka=None,
    prospective_fault_current_ka=None,
    conventional_operating_current_a=None,
):
    positive("design_current_a", design_current_a)
    positive("cable_tabulated_rating_a", cable_tabulated_rating_a)
    positive("protective_device_rating_a", protective_device_rating_a)

    factors = {
        "ambient_factor": ambient_factor,
        "grouping_factor": grouping_factor,
        "installation_factor": installation_factor,
    }

    for name, value in factors.items():
        positive(name, value)
        if value > 1:
            raise ValueError(f"{name} must be <= 1")

    effective = cable_tabulated_rating_a
    for value in factors.values():
        effective *= value

    checks = [
        {
            "name": "Design current <= protective-device rating",
            "passed": design_current_a <= protective_device_rating_a,
            "actual": design_current_a,
            "limit": protective_device_rating_a,
            "unit": "A",
        },
        {
            "name": "Protective-device rating <= effective cable rating",
            "passed": protective_device_rating_a <= effective,
            "actual": protective_device_rating_a,
            "limit": effective,
            "unit": "A",
        },
    ]

    if conventional_operating_current_a is not None:
        positive("conventional_operating_current_a", conventional_operating_current_a)
        checks.append({
            "name": "Conventional operating current <= 1.45 x effective cable rating",
            "passed": conventional_operating_current_a <= 1.45 * effective,
            "actual": conventional_operating_current_a,
            "limit": 1.45 * effective,
            "unit": "A",
        })

    if breaking_capacity_ka is not None or prospective_fault_current_ka is not None:
        if breaking_capacity_ka is None or prospective_fault_current_ka is None:
            raise ValueError("Provide both breaking capacity and prospective fault current")

        positive("breaking_capacity_ka", breaking_capacity_ka)
        positive("prospective_fault_current_ka", prospective_fault_current_ka)

        checks.append({
            "name": "Breaking capacity >= prospective fault current",
            "passed": breaking_capacity_ka >= prospective_fault_current_ka,
            "actual": breaking_capacity_ka,
            "limit": prospective_fault_current_ka,
            "unit": "kA",
        })

    failed = [check for check in checks if not check["passed"]]

    return {
        "status": "FAIL" if failed else "PASS_WITH_SCOPE_LIMITATIONS",
        "design_current_a": design_current_a,
        "cable_tabulated_rating_a": cable_tabulated_rating_a,
        "effective_cable_rating_a": effective,
        "protective_device_rating_a": protective_device_rating_a,
        "correction_factors": factors,
        "checks": checks,
        "failed_checks": failed,
        "warnings": [
            "All correction factors and ratings must be verified against actual installation and manufacturer data.",
            "This is not a complete protection coordination calculation.",
            "No selectivity, cascading, earth-fault loop or disconnection-time verification is performed.",
            "Qualified engineering review is required."
        ],
    }
