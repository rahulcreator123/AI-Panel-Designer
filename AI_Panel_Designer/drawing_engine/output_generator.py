from __future__ import annotations
from io import StringIO

from io import BytesIO
from typing import Any

DISCLAIMER = (
    "PRELIMINARY — ENGINEERING REVIEW REQUIRED. "
    "Not a certified design, construction drawing, protection study, "
    "standards-compliance declaration, or manufacturing approval."
)


def build_output_package(project: Any) -> dict:
    from backend.api.routes.workspace import _circuit_result

    circuit_rows = [_circuit_result(c) for c in project.circuits]

    cable_rows = []
    for circuit, row in zip(project.circuits, circuit_rows):
        cable_rows.append({
            "circuit_tag": circuit.tag,
            "description": circuit.description,
            "design_current_a": row["calculated_current_a_total"],
            "entered_cable_rating_a": circuit.cable_rating_a,
            "cable_size_mm2": None,
            "cable_length_m": None,
            "conductor_material": None,
            "installation_method": None,
            "voltage_drop": "NOT_CHECKED",
            "status": "NOT_CHECKED",
            "missing_inputs": [
                "cable size",
                "cable length",
                "conductor material",
                "installation method",
                "installation/derating conditions",
                "manufacturer or approved cable data",
            ],
        })

    return {
        "project": {
            "project_id": project.project_id,
            "project_name": project.project_name,
            "customer_name": getattr(project, "customer_name", "CUSTOMER NOT SPECIFIED"),
            "components": getattr(project, "components", []),
            "panel_name": project.panel_name,
            "category": project.category,
            "system_voltage_v": project.system_voltage_v,
            "frequency_hz": project.frequency_hz,
            "phase_count": project.phase_count,
            "enclosure_width_mm": getattr(project, "enclosure_width_mm", 1200),
            "enclosure_height_mm": getattr(project, "enclosure_height_mm", 2000),
            "enclosure_depth_mm": getattr(project, "enclosure_depth_mm", 600),
            "section_count": getattr(project, "section_count", 2),
        },
        "circuit_schedule": circuit_rows,
        "cable_schedule": cable_rows,
        "bom": {
            "rows": [],
            "status": "INCOMPLETE_NO_COMPONENT_LINKS",
            "message": (
                "No workspace circuit is linked to a selected catalogue "
                "component. No manufacturer, model, quantity, or price "
                "has been invented."
            ),
        },
        "terminal_schedule": {
            "rows": [],
            "status": "NOT_AVAILABLE_IN_WORKSPACE",
            "message": (
                "Submit validated terminal topology to the terminal-schedule "
                "endpoint. Workspace circuits do not currently store terminal links."
            ),
        },
        "single_line_diagram": {
            "type": "PRELIMINARY_FUNCTIONAL_BLOCK_DIAGRAM",
            "incoming": "INCOMING SUPPLY — DETAILS TO BE CONFIRMED",
            "busbar": f"{project.panel_name} — BUSBAR (RATING NOT ESTABLISHED)",
            "feeders": [
                {
                    "tag": row["tag"],
                    "description": row["description"],
                    "power_kw": row["total_power_kw"],
                    "current_a": row["calculated_current_a_total"],
                    "phase_count": row["phase_count"],
                    "voltage_v": row["voltage_v"],
                }
                for row in circuit_rows
            ],
            "limitations": [
                "Protective devices are not represented as selected devices.",
                "No cable or busbar sizing is inferred.",
                "No fault level or breaking capacity is assumed.",
                "This is not a construction-ready SLD.",
            ],
        },
        "engineering_status": "ENGINEERING_REVIEW_REQUIRED",
        "disclaimer": DISCLAIMER,
    }


def _pdf_table(rows, headers, widths=None):
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors

    data = [headers] + [
        [str(row.get(key, "")) if row.get(key) is not None else "NOT PROVIDED"
         for key in keys]
        for row, keys in rows
    ]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#26384A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def make_pdf(package: dict) -> bytes:
    """Return a drawing-only vector PDF containing the parametric GA."""
    from drawing_engine.ga_engine import make_ga_pdf
    return make_ga_pdf(package)


def make_excel(package: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Circuit Schedule"
    ws.append(["PRELIMINARY — ENGINEERING REVIEW REQUIRED"])
    ws.append(["Project", package["project"]["project_name"]])
    ws.append(["Panel", package["project"]["panel_name"]])
    ws.append([])
    columns = [
        "tag", "description", "phase_count", "voltage_v",
        "power_kw_per_unit", "quantity", "total_power_kw",
        "calculated_current_a_per_unit", "calculated_current_a_total"
    ]
    ws.append(columns)
    for row in package["circuit_schedule"]:
        ws.append([row.get(key) for key in columns])

    cable = wb.create_sheet("Cable Schedule")
    cable_columns = [
        "circuit_tag", "description", "design_current_a",
        "entered_cable_rating_a", "cable_size_mm2", "cable_length_m",
        "conductor_material", "installation_method", "voltage_drop", "status"
    ]
    cable.append(["PRELIMINARY — ENGINEERING REVIEW REQUIRED"])
    cable.append(cable_columns)
    for row in package["cable_schedule"]:
        cable.append([row.get(key) for key in cable_columns])

    bom = wb.create_sheet("BOM")
    bom.append(["Status", package["bom"]["status"]])
    bom.append(["Message", package["bom"]["message"]])
    bom.append(["No invented manufacturer or price data"])

    terminal = wb.create_sheet("Terminal Schedule")
    terminal.append(["Status", package["terminal_schedule"]["status"]])
    terminal.append(["Message", package["terminal_schedule"]["message"]])

    sld = wb.create_sheet("SLD Data")
    sld.append(["PRELIMINARY FUNCTIONAL BLOCK DIAGRAM — NOT A CONSTRUCTION SLD"])
    sld.append(["Incoming", package["single_line_diagram"]["incoming"]])
    sld.append(["Busbar", package["single_line_diagram"]["busbar"]])
    sld.append(["Tag", "Description", "Load kW", "Current A", "Phases", "Voltage V"])
    for row in package["single_line_diagram"]["feeders"]:
        sld.append([
            row["tag"], row["description"], row["power_kw"],
            row["current_a"], row["phase_count"], row["voltage_v"]
        ])

    for sheet in wb.worksheets:
        sheet.freeze_panes = "A5" if sheet.title == "Circuit Schedule" else "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="26384A")
            cell.alignment = Alignment(wrap_text=True)
        for column in sheet.columns:
            values = [len(str(c.value or "")) for c in column]
            width = min(max(max(values, default=10) + 2, 12), 48)
            sheet.column_dimensions[get_column_letter(column[0].column)].width = width

    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()



def build_sld_layout(package: dict) -> dict:
    """Build a structured, preliminary single-line layout from workspace data."""
    project = package["project"]
    feeders = package["single_line_diagram"]["feeders"]

    spacing = 85
    first_x = 75
    feeder_layout = []

    for index, feeder in enumerate(feeders):
        x = first_x + index * spacing
        feeder_layout.append({
            "tag": feeder["tag"],
            "description": feeder["description"],
            "power_kw": feeder["power_kw"],
            "current_a": feeder["current_a"],
            "phase_count": feeder["phase_count"],
            "voltage_v": feeder["voltage_v"],
            "branch_x": x,
            "protective_device": "NOT_SELECTED",
            "protective_device_label": "CB? - NOT SELECTED",
            "load_label": (
                f'{feeder["tag"]} | {feeder["power_kw"]} kW | '
                f'{feeder["current_a"]} A'
            ),
        })

    warnings = [
        "Incoming supply and incomer ratings have not been specified.",
        "Busbar rating and short-circuit withstand are not established.",
        "Outgoing protective devices are symbols only; no device is selected.",
        "Cable sizes, installation conditions and voltage drop are not checked.",
        "Fault level, discrimination and protection coordination are not checked.",
        "This drawing is preliminary and is not for construction.",
    ]

    if not feeders:
        warnings.append("No outgoing circuits are defined in this workspace.")

    return {
        "drawing_type": "PRELIMINARY_SINGLE_LINE_DIAGRAM",
        "project_id": project["project_id"],
        "panel_name": project["panel_name"],
        "system_voltage_v": project["system_voltage_v"],
        "phase_count": project["phase_count"],
        "incoming": {
            "label": (
                f'{project["phase_count"]}-PH INCOMING SUPPLY'
                if project["phase_count"] == 3
                else "SINGLE-PHASE INCOMING SUPPLY"
            ),
            "rating": "NOT_SPECIFIED",
        },
        "incomer": {
            "symbol": "GENERIC_SWITCHING_DEVICE",
            "label": "INCOMER DEVICE - NOT SELECTED",
            "rating": "NOT_SPECIFIED",
        },
        "busbar": {
            "label": f'{project["panel_name"]} - BUSBAR',
            "rating": "NOT_ESTABLISHED",
        },
        "feeders": feeder_layout,
        "warnings": warnings,
        "engineering_status": "ENGINEERING_REVIEW_REQUIRED",
    }


def make_dxf(package: dict) -> bytes:
    """Return editable AutoCAD-compatible vector DXF for the same GA geometry."""
    from drawing_engine.ga_engine import make_ga_dxf
    return make_ga_dxf(package)
