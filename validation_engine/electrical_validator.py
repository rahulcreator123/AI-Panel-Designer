"""Conservative electrical design screening.

This module performs only checks supported by the current PanelDesign schema.
It is not a substitute for detailed electrical engineering calculations.
"""

import math


def validate_electrical_design(design):
    specification = design.specification
    checks = []
    warnings = []
    failed = []

    def add_check(name, status, message, component_id=None):
        item = {
            "name": name,
            "status": status,
            "message": message,
        }
        if component_id is not None:
            item["component_id"] = component_id
        checks.append(item)
        if status == "FAIL":
            failed.append(item)
        elif status == "NOT_CHECKED":
            warnings.append(message)

    system_voltage = specification.system_voltage_v

    if system_voltage is None:
        add_check(
            "Panel system voltage",
            "NOT_CHECKED",
            "System voltage is missing; component voltage ratings cannot be compared."
        )
    elif not math.isfinite(system_voltage):
        add_check(
            "Panel system voltage",
            "FAIL",
            "System voltage must be finite."
        )
    else:
        add_check(
            "Panel system voltage",
            "PASS",
            f"Declared system voltage: {system_voltage} V."
        )

    for component in design.components:
        if component.rated_voltage_v is None:
            add_check(
                "Component voltage rating",
                "NOT_CHECKED",
                f"{component.tag}: rated voltage is missing.",
                component.component_id
            )
        elif system_voltage is None:
            add_check(
                "Component voltage rating",
                "NOT_CHECKED",
                f"{component.tag}: cannot compare component rating without system voltage.",
                component.component_id
            )
        elif component.rated_voltage_v < system_voltage:
            add_check(
                "Component voltage rating",
                "FAIL",
                f"{component.tag}: declared rating {component.rated_voltage_v} V "
                f"is below panel system voltage {system_voltage} V. "
                "Verify equipment rating and application.",
                component.component_id
            )
        else:
            add_check(
                "Component voltage rating",
                "PASS",
                f"{component.tag}: declared rating {component.rated_voltage_v} V "
                f"is not below system voltage {system_voltage} V. "
                "Insulation, utilization category and application still require review.",
                component.component_id
            )

        if component.rated_current_a is None:
            add_check(
                "Component current rating",
                "NOT_CHECKED",
                f"{component.tag}: rated current is missing; current adequacy cannot be assessed.",
                component.component_id
            )

        if not component.manufacturer or not component.part_number:
            add_check(
                "Manufacturer identification",
                "NOT_CHECKED",
                f"{component.tag}: manufacturer or part number is missing.",
                component.component_id
            )

        if not component.datasheet_reference:
            add_check(
                "Datasheet reference",
                "NOT_CHECKED",
                f"{component.tag}: no datasheet reference is recorded.",
                component.component_id
            )

        if not component.verified_data:
            add_check(
                "Component data verification",
                "NOT_CHECKED",
                f"{component.tag}: component data has not been marked verified.",
                component.component_id
            )

    if specification.phase_count is None:
        add_check(
            "Phase configuration",
            "NOT_CHECKED",
            "Phase count is missing; phase configuration cannot be screened."
        )
    else:
        add_check(
            "Phase configuration",
            "NOT_CHECKED",
            f"Declared phase count is {specification.phase_count}. "
            "Terminal phase assignments and circuit phase balance are not modelled yet."
        )

    if specification.frequency_hz is None:
        add_check(
            "System frequency",
            "NOT_CHECKED",
            "System frequency is missing."
        )

    if specification.fault_level_ka is None:
        add_check(
            "Prospective fault level",
            "NOT_CHECKED",
            "Panel fault level is missing; short-circuit withstand and breaking-capacity "
            "adequacy cannot be screened."
        )
    else:
        add_check(
            "Prospective fault level",
            "NOT_CHECKED",
            f"Declared fault level is {specification.fault_level_ka} kA. "
            "A verified device-to-fault-level coordination model is not yet implemented."
        )

    for index, connection in enumerate(design.connections, start=1):
        if connection.cross_section_mm2 is None:
            add_check(
                "Conductor cross-section",
                "NOT_CHECKED",
                f"Connection {connection.connection_id}: conductor cross-section is missing."
            )

    if not design.components:
        warnings.append("No components are defined in this design.")

    if not design.connections:
        warnings.append("No electrical connections are defined in this design.")

    status = "FAIL_SCREENING" if failed else "REVIEW_REQUIRED"

    return {
        "design_id": design.design_id,
        "status": status,
        "checks_performed": len(checks),
        "passed_checks": sum(c["status"] == "PASS" for c in checks),
        "failed_checks": len(failed),
        "not_checked": sum(c["status"] == "NOT_CHECKED" for c in checks),
        "checks": checks,
        "warnings": warnings,
        "engineering_review_required": True,
        "scope_note": (
            "Preliminary screening only. This engine does not establish electrical "
            "safety, standards compliance, short-circuit withstand, protection "
            "coordination, cable ampacity, voltage drop, thermal performance, "
            "busbar adequacy or manufacturing approval. Missing checks must be "
            "completed using verified project data and qualified engineering review."
        )
    }
