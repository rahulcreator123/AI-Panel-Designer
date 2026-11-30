from collections import Counter
from typing import Any


VALID_DIRECTIONS = {"SOURCE", "SINK", "BIDIRECTIONAL"}


def validate_topology(data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate a panel's declared component-terminal connection graph.

    This is a topology/reference validator. It does not prove electrical
    compatibility, protection coordination, conductor sizing or safety.
    """
    errors: list[str] = []
    warnings: list[str] = []

    components = data.get("components", [])
    terminals = data.get("terminals", [])
    connections = data.get("connections", [])

    if not isinstance(components, list):
        raise ValueError("components must be a list")
    if not isinstance(terminals, list):
        raise ValueError("terminals must be a list")
    if not isinstance(connections, list):
        raise ValueError("connections must be a list")

    component_ids = [
        item.get("component_id")
        for item in components
        if isinstance(item, dict)
    ]

    if len(component_ids) != len(components):
        errors.append("Every component must be an object.")
    if any(not value for value in component_ids):
        errors.append("Every component requires a component_id.")

    duplicate_components = [
        key for key, count in Counter(component_ids).items()
        if key and count > 1
    ]
    for component_id in duplicate_components:
        errors.append(f"Duplicate component_id: {component_id}")

    known_components = set(component_ids)

    terminal_map: dict[str, dict[str, Any]] = {}
    terminal_counts = Counter()

    for index, terminal in enumerate(terminals):
        if not isinstance(terminal, dict):
            errors.append(f"Terminal at index {index} must be an object.")
            continue

        terminal_id = terminal.get("terminal_id")
        component_id = terminal.get("component_id")
        direction = terminal.get("direction", "BIDIRECTIONAL")

        if not terminal_id:
            errors.append(f"Terminal at index {index} has no terminal_id.")
            continue

        terminal_counts[terminal_id] += 1

        if component_id not in known_components:
            errors.append(
                f"Terminal {terminal_id} references unknown component "
                f"{component_id}."
            )

        if direction not in VALID_DIRECTIONS:
            errors.append(
                f"Terminal {terminal_id} has invalid direction {direction}."
            )

        terminal_map[terminal_id] = terminal

    for terminal_id, count in terminal_counts.items():
        if count > 1:
            errors.append(f"Duplicate terminal_id: {terminal_id}")

    connected_counts = Counter()
    seen_edges = set()
    schedule = []

    for index, connection in enumerate(connections):
        if not isinstance(connection, dict):
            errors.append(f"Connection at index {index} must be an object.")
            continue

        source = connection.get("from_terminal")
        target = connection.get("to_terminal")
        wire_number = connection.get("wire_number")

        if not source or not target:
            errors.append(
                f"Connection at index {index} requires from_terminal "
                "and to_terminal."
            )
            continue

        if source == target:
            errors.append(
                f"Connection at index {index} connects a terminal to itself."
            )
            continue

        if source not in terminal_map:
            errors.append(f"Unknown source terminal: {source}")
            continue

        if target not in terminal_map:
            errors.append(f"Unknown destination terminal: {target}")
            continue

        edge = tuple(sorted((source, target)))
        if edge in seen_edges:
            errors.append(
                f"Duplicate connection between terminals {source} and {target}."
            )
            continue
        seen_edges.add(edge)

        connected_counts[source] += 1
        connected_counts[target] += 1

        source_direction = terminal_map[source].get(
            "direction", "BIDIRECTIONAL"
        )
        target_direction = terminal_map[target].get(
            "direction", "BIDIRECTIONAL"
        )

        if source_direction == "SINK":
            errors.append(
                f"Source endpoint {source} is declared as SINK."
            )
        if target_direction == "SOURCE":
            errors.append(
                f"Destination endpoint {target} is declared as SOURCE."
            )

        source_voltage = terminal_map[source].get("voltage_class")
        target_voltage = terminal_map[target].get("voltage_class")

        if (
            source_voltage
            and target_voltage
            and source_voltage != target_voltage
        ):
            errors.append(
                f"Voltage-class mismatch: {source} ({source_voltage}) "
                f"to {target} ({target_voltage})."
            )

        schedule.append({
            "wire_number": wire_number or f"W{len(schedule) + 1:03d}",
            "from_terminal": source,
            "to_terminal": target,
            "from_component": terminal_map[source].get("component_id"),
            "to_component": terminal_map[target].get("component_id"),
            "description": connection.get("description", ""),
        })

    for terminal_id, terminal in terminal_map.items():
        if terminal.get("required", False) and connected_counts[terminal_id] == 0:
            errors.append(f"Required terminal is not connected: {terminal_id}")
        elif connected_counts[terminal_id] == 0:
            warnings.append(f"Unconnected terminal: {terminal_id}")

    overused = [
        terminal_id
        for terminal_id, count in connected_counts.items()
        if count > 1
    ]
    for terminal_id in overused:
        errors.append(
            f"Terminal {terminal_id} is used by multiple connections."
        )

    wire_numbers = [
        row["wire_number"] for row in schedule if row["wire_number"]
    ]
    duplicate_wires = [
        key for key, count in Counter(wire_numbers).items()
        if count > 1
    ]
    for wire_number in duplicate_wires:
        errors.append(f"Duplicate wire number: {wire_number}")

    return {
        "status": "PASS" if not errors else "FAIL",
        "component_count": len(components),
        "terminal_count": len(terminals),
        "connection_count": len(schedule),
        "errors": errors,
        "warnings": warnings,
        "connection_schedule": schedule,
        "scope": (
            "Topology validation only. Does not establish electrical "
            "compatibility, conductor sizing, protection coordination, "
            "short-circuit withstand, thermal performance, standards "
            "compliance or manufacturing readiness."
        ),
    }
