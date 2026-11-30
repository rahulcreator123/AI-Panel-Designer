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
            "panel_name": project.panel_name,
            "category": project.category,
            "system_voltage_v": project.system_voltage_v,
            "frequency_hz": project.frequency_hz,
            "phase_count": project.phase_count,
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
    from io import BytesIO
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        PageBreak, Flowable
    )
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A3, landscape

    project = package["project"]
    schedule = package.get("circuit_schedule", [])

    # Expand quantities into individual physical feeder positions.
    feeders = []
    for row in schedule:
        quantity = max(1, int(row.get("quantity", 1) or 1))
        for index in range(quantity):
            tag = str(row.get("tag", "F"))
            individual_tag = tag if quantity == 1 else f"{tag}-{index + 1}"
            feeders.append({
                "tag": individual_tag,
                "description": row.get("description", ""),
                "power": row.get("power_kw_per_unit", row.get("total_power_kw", 0)),
                "current": row.get(
                    "calculated_current_a_per_unit",
                    row.get("calculated_current_a_total", 0)
                ),
            })

    stream = BytesIO()
    doc = SimpleDocTemplate(
        stream,
        pagesize=landscape(A3),
        rightMargin=35, leftMargin=35, topMargin=30, bottomMargin=30
    )
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(
        "AI PANEL DESIGNER - PRELIMINARY ENGINEERING OUTPUT",
        styles["Title"]
    ))
    story.append(Paragraph(DISCLAIMER, styles["Heading2"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph(
        f"Project: {project['project_name']}", styles["Heading2"]
    ))
    story.append(Paragraph(
        f"Panel: {project['panel_name']} | Category: {project['category']} | "
        f"Voltage: {project['system_voltage_v']} V | "
        f"Phases: {project['phase_count']} | "
        f"Frequency: {project['frequency_hz']} Hz",
        styles["Normal"]
    ))
    story.append(Spacer(1, 14))

    story.append(Paragraph("Circuit Schedule", styles["Heading2"]))
    keys = (
        "tag", "description", "phase_count", "voltage_v",
        "total_power_kw", "calculated_current_a_total"
    )
    headers = ["Tag", "Description", "Phases", "Voltage V", "Load kW", "Current A"]
    rows = [(row, keys) for row in package["circuit_schedule"]]
    story.append(_pdf_table(rows, headers, [65, 300, 55, 75, 75, 80]))

    story.append(Spacer(1, 16))
    story.append(Paragraph("Cable Schedule - Inputs Incomplete", styles["Heading2"]))
    for row in package["cable_schedule"]:
        story.append(Paragraph(
            f"{row['circuit_tag']}: current {row['design_current_a']} A; "
            f"entered cable rating {row['entered_cable_rating_a']}; "
            "cable size, length, installation and voltage drop NOT CHECKED.",
            styles["Normal"]
        ))

    story.append(Spacer(1, 14))
    story.append(Paragraph("Bill of Materials", styles["Heading2"]))
    story.append(Paragraph(package["bom"]["message"], styles["Normal"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Terminal and Wire Schedule", styles["Heading2"]))
    story.append(Paragraph(package["terminal_schedule"]["message"], styles["Normal"]))
    story.append(Spacer(1, 14))
    story.append(Paragraph(DISCLAIMER, styles["Heading2"]))

    class PhysicalPanelDrawing(Flowable):
        def __init__(self):
            Flowable.__init__(self)
            self.width = 1120
            self.height = 710

        def wrap(self, availWidth, availHeight):
            return self.width, self.height

        def draw(self):
            c = self.canv
            scale = 0.25
            ox, oy = 55, 105

            def rect(x, y, w, h, label=None, font=8):
                c.rect(ox + x*scale, oy + y*scale,
                       w*scale, h*scale, stroke=1, fill=0)
                if label:
                    c.setFont("Helvetica", font)
                    c.drawCentredString(
                        ox + (x+w/2)*scale,
                        oy + (y+h/2)*scale - 3,
                        label
                    )

            def line(x1, y1, x2, y2):
                c.line(ox+x1*scale, oy+y1*scale,
                       ox+x2*scale, oy+y2*scale)

            def label(x, y, value, size=8):
                c.setFont("Helvetica", size)
                c.drawString(ox+x*scale, oy+y*scale, str(value))

            def dim_h(x1, x2, y, value):
                line(x1, y, x2, y)
                line(x1, y-18, x1, y+18)
                line(x2, y-18, x2, y+18)
                label((x1+x2)/2-25, y+10, value, 8)

            def dim_v(x, y1, y2, value):
                line(x, y1, x, y2)
                line(x-18, y1, x+18, y1)
                line(x-18, y2, x+18, y2)
                c.saveState()
                c.translate(ox+x*scale-12, oy+(y1+y2)*scale/2)
                c.rotate(90)
                c.setFont("Helvetica", 8)
                c.drawCentredString(0, 0, value)
                c.restoreState()

            c.setFont("Helvetica-Bold", 16)
            c.drawString(45, 680, "PANEL GENERAL ARRANGEMENT - FRONT AND SIDE ELEVATION")
            c.setFont("Helvetica", 9)
            c.drawString(45, 660, "Indicative physical arrangement | All dimensions in mm")
            c.drawString(45, 645, "Initial envelope: 1200 W x 2000 H x 600 D | Two sections")

            # FRONT ELEVATION: overall enclosure.
            rect(0, 0, 1200, 2000)
            rect(0, 0, 600, 220, "BASE FRAME")
            rect(600, 0, 600, 220, "BASE FRAME")

            # Two horizontal busbar compartments.
            rect(0, 1750, 600, 250, "HORIZONTAL BUSBAR - SECTION I")
            rect(600, 1750, 600, 250, "HORIZONTAL BUSBAR - SECTION II")

            # Section I: incoming compartment and vertical busbar chamber.
            rect(0, 220, 390, 1530, "INCOMING SECTION")
            rect(390, 220, 210, 1530)
            c.saveState()
            c.translate(ox+495*scale, oy+800*scale)
            c.rotate(90)
            c.setFont("Helvetica-Bold", 9)
            c.drawCentredString(0, 0, "VERTICAL BUSBAR CHAMBER")
            c.restoreState()

            # Indicative front-door controls and meters.
            for i in range(7):
                cx = 45 + i*48
                c.circle(ox+cx*scale, oy+1640*scale, 7, stroke=1, fill=0)
            rect(35, 1370, 125, 115, "METER AREA")
            rect(190, 1370, 145, 115, "INDICATION")
            rect(35, 1120, 300, 190, "INCOMING DEVICE SPACE")
            rect(35, 850, 300, 190, "CONTROL / METER SPACE")
            rect(35, 300, 300, 510, "INCOMING CABLE SPACE")

            # Section II: eight individual outgoing feeder compartments.
            rect(600, 220, 390, 1530)
            cell_h = 1530 / 8
            for i in range(8):
                y = 220 + i*cell_h
                rect(600, y, 390, cell_h)
                tag = feeders[i]["tag"] if i < len(feeders) else f"SPARE-{i+1}"
                c.setFont("Helvetica-Bold", 8)
                c.drawString(ox+615*scale, oy+(y+cell_h/2)*scale, tag)
                c.setFont("Helvetica", 7)
                if i < len(feeders):
                    f = feeders[i]
                    c.drawString(
                        ox+710*scale, oy+(y+cell_h/2)*scale,
                        f"{f['power']} kW  /  {f['current']} A"
                    )
                else:
                    c.drawString(
                        ox+710*scale, oy+(y+cell_h/2)*scale, "SPARE FEEDER"
                    )

            # Section II cable chamber.
            rect(990, 220, 210, 1530)
            c.saveState()
            c.translate(ox+1095*scale, oy+850*scale)
            c.rotate(90)
            c.setFont("Helvetica-Bold", 9)
            c.drawCentredString(0, 0, "CABLE CHAMBER")
            c.restoreState()

            # Section labels and dimensions.
            label(210, 2030, "SECTION-I", 10)
            label(810, 2030, "SECTION-II", 10)
            dim_h(0, 1200, -100, "1200 mm")
            dim_h(0, 600, -55, "600 mm")
            dim_h(600, 1200, -55, "600 mm")
            dim_v(-85, 0, 2000, "2000 mm")

            # Right-side elevation.
            sx, sy = 480, 0
            c.setFont("Helvetica-Bold", 11)
            c.drawString(ox+sx*scale, oy+2050*scale, "RIGHT SIDE ELEVATION")
            c.rect(ox+sx*scale, oy+sy*scale,
                   600*scale, 2000*scale, stroke=1, fill=0)
            c.rect(ox+sx*scale, oy+sy*scale,
                   600*scale, 220*scale, stroke=1, fill=0)
            c.line(ox+sx*scale, oy+1750*scale,
                   ox+(sx+600)*scale, oy+1750*scale)
            for yy in (500, 900, 1300):
                c.line(ox+sx*scale, oy+yy*scale,
                       ox+(sx+600)*scale, oy+yy*scale)
            c.setFont("Helvetica", 8)
            c.drawCentredString(
                ox+(sx+300)*scale, oy+1000*scale, "ENCLOSURE DEPTH"
            )
            c.drawCentredString(
                ox+(sx+300)*scale, oy+1000*scale-12, "600 mm"
            )

            # Side view dimension.
            c.line(ox+(sx)*scale, oy-25,
                   ox+(sx+600)*scale, oy-25)
            c.line(ox+sx*scale, oy-32,
                   ox+sx*scale, oy-18)
            c.line(ox+(sx+600)*scale, oy-32,
                   ox+(sx+600)*scale, oy-18)
            c.setFont("Helvetica", 8)
            c.drawCentredString(
                ox+(sx+300)*scale, oy-15, "600 mm DEPTH"
            )

            c.setFont("Helvetica-Bold", 9)
            c.drawString(45, 65, "PRELIMINARY - NOT FOR CONSTRUCTION")
            c.setFont("Helvetica", 8)
            c.drawString(
                45, 50,
                "Compartment arrangement is indicative. Verify clearances, component fit, thermal performance and construction."
            )

    class SingleLineDrawing(Flowable):
        def __init__(self):
            Flowable.__init__(self)
            self.width = 1120
            self.height = 690

        def wrap(self, availWidth, availHeight):
            return self.width, self.height

        def draw(self):
            c = self.canv
            c.setFont("Helvetica-Bold", 16)
            c.drawString(45, 660, "PRELIMINARY SINGLE-LINE DIAGRAM")
            c.setFont("Helvetica", 9)
            c.drawString(
                45, 642,
                f"{project['panel_name']} | {project['system_voltage_v']} V | {project['phase_count']} phase"
            )

            # Incoming source and incomer.
            c.rect(430, 565, 190, 45)
            c.setFont("Helvetica-Bold", 10)
            c.drawCentredString(525, 585, "INCOMING SUPPLY")
            c.setFont("Helvetica", 8)
            c.drawCentredString(525, 572, "Rating not specified")
            c.line(525, 565, 525, 525)
            c.rect(445, 480, 160, 45)
            c.drawCentredString(525, 500, "INCOMER - NOT SELECTED")
            c.line(525, 480, 525, 435)
            c.setLineWidth(3)
            c.line(80, 435, 1040, 435)
            c.setLineWidth(1)
            c.drawString(80, 445, "MAIN BUSBAR - RATING NOT ESTABLISHED")

            # Eight individual outgoing feeder branches.
            count = max(8, len(feeders))
            spacing = 960 / max(1, count - 1)
            for i in range(count):
                x = 80 + i*spacing if count > 1 else 560
                c.line(x, 435, x, 375)
                c.rect(x-32, 335, 64, 40)
                c.setFont("Helvetica", 7)
                c.drawCentredString(x, 358, "CB NOT")
                c.drawCentredString(x, 347, "SELECTED")
                c.line(x, 335, x, 290)
                c.rect(x-48, 245, 96, 45)
                c.setFont("Helvetica-Bold", 8)
                if i < len(feeders):
                    f = feeders[i]
                    c.drawCentredString(x, 274, f["tag"])
                    c.setFont("Helvetica", 7)
                    c.drawCentredString(x, 261, f"{f['power']} kW")
                    c.drawCentredString(x, 250, f"{f['current']} A")
                else:
                    c.drawCentredString(x, 267, f"SPARE-{i+1}")
                c.setFont("Helvetica", 7)

            c.setFont("Helvetica-Bold", 9)
            c.drawString(45, 190, "DESIGN LIMITATIONS")
            c.setFont("Helvetica", 8)
            notes = [
                "Incomer and feeder protective-device ratings are not selected.",
                "Cable sizes, installation conditions and voltage drop are not verified.",
                "Fault level, breaking capacity and protection coordination are not checked.",
                "Busbar rating and short-circuit withstand are not established.",
                "This functional diagram is preliminary and not for construction.",
            ]
            for i, note in enumerate(notes):
                c.drawString(55, 170-i*16, f"{i+1}. {note}")
            c.setFont("Helvetica-Bold", 9)
            c.drawString(45, 65, "PRELIMINARY - ENGINEERING REVIEW REQUIRED")

    story.append(PageBreak())
    story.append(Paragraph(
        "Physical Panel Arrangement - Front and Side Elevation",
        styles["Title"]
    ))
    story.append(PhysicalPanelDrawing())

    story.append(PageBreak())
    story.append(Paragraph(
        "Electrical Single-Line Diagram",
        styles["Title"]
    ))
    story.append(SingleLineDrawing())

    doc.build(story)
    return stream.getvalue()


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
    import ezdxf
    from io import StringIO

    project = package["project"]
    schedule = package.get("circuit_schedule", [])

    feeders = []
    for row in schedule:
        quantity = max(1, int(row.get("quantity", 1) or 1))
        for index in range(quantity):
            tag = str(row.get("tag", "F"))
            feeders.append({
                "tag": tag if quantity == 1 else f"{tag}-{index+1}",
                "power": row.get("power_kw_per_unit", row.get("total_power_kw", 0)),
                "current": row.get(
                    "calculated_current_a_per_unit",
                    row.get("calculated_current_a_total", 0)
                ),
            })

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()

    layer_colors = {
        "OUTLINE": 7, "COMPARTMENTS": 7, "BUSBAR": 5,
        "TEXT": 7, "DIMENSIONS": 3, "CONNECTIONS": 4,
        "WARNING": 1, "SYMBOLS": 2
    }
    for name, color in layer_colors.items():
        if name not in doc.layers:
            doc.layers.new(name, dxfattribs={"color": color})

    def line(x1, y1, x2, y2, layer="OUTLINE"):
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": layer})

    def rect(x, y, w, h, layer="COMPARTMENTS"):
        msp.add_lwpolyline(
            [(x,y), (x+w,y), (x+w,y+h), (x,y+h), (x,y)],
            dxfattribs={"layer": layer}
        )

    def txt(value, x, y, height=22, layer="TEXT", rotation=0):
        msp.add_text(
            str(value)[:160],
            dxfattribs={
                "insert": (x, y),
                "height": height,
                "rotation": rotation,
                "layer": layer
            }
        )

    def dim_h(x1, x2, y, value):
        line(x1, y, x2, y, "DIMENSIONS")
        line(x1, y-18, x1, y+18, "DIMENSIONS")
        line(x2, y-18, x2, y+18, "DIMENSIONS")
        txt(value, (x1+x2)/2-35, y+25, 20, "DIMENSIONS")

    def dim_v(x, y1, y2, value):
        line(x, y1, x, y2, "DIMENSIONS")
        line(x-18, y1, x+18, y1, "DIMENSIONS")
        line(x-18, y2, x+18, y2, "DIMENSIONS")
        txt(value, x-65, (y1+y2)/2, 20, "DIMENSIONS", 90)

    # FRONT ELEVATION: millimetres.
    txt("FRONT ELEVATION - INDUSTRIAL EB PANEL", 0, 2160, 38, "TEXT")
    txt(f"PROJECT: {project['project_name']}", 0, 2105, 22)
    txt("INITIAL ENVELOPE 1200 W x 2000 H", 0, 2065, 20)

    rect(0, 0, 1200, 2000, "OUTLINE")
    rect(0, 0, 600, 220)
    rect(600, 0, 600, 220)
    txt("BASE FRAME - SECTION I", 100, 100, 20)
    txt("BASE FRAME - SECTION II", 700, 100, 20)

    rect(0, 1750, 600, 250, "BUSBAR")
    rect(600, 1750, 600, 250, "BUSBAR")
    txt("HORIZONTAL BUSBAR - SECTION I", 55, 1870, 22, "BUSBAR")
    txt("HORIZONTAL BUSBAR - SECTION II", 655, 1870, 22, "BUSBAR")

    rect(0, 220, 390, 1530)
    rect(390, 220, 210, 1530, "BUSBAR")
    txt("INCOMING SECTION", 105, 1450, 25)
    txt("METER / INDICATION AREA", 70, 1300, 18)
    rect(35, 1120, 300, 170, "SYMBOLS")
    txt("INCOMING DEVICE SPACE", 65, 1195, 18)
    rect(35, 850, 300, 190, "SYMBOLS")
    txt("CONTROL SPACE", 100, 930, 18)
    rect(35, 300, 300, 510, "SYMBOLS")
    txt("INCOMING CABLE SPACE", 70, 540, 18)
    txt("VERTICAL BUSBAR CHAMBER", 440, 550, 20, "BUSBAR", 90)

    rect(600, 220, 390, 1530)
    rect(990, 220, 210, 1530)
    txt("CABLE CHAMBER", 1060, 650, 22, "TEXT", 90)

    cell_h = 1530 / 8
    for i in range(8):
        y = 220 + i*cell_h
        rect(600, y, 390, cell_h)
        if i < len(feeders):
            f = feeders[i]
            txt(f["tag"], 625, y+cell_h/2+12, 24)
            txt(f"{f['power']} kW | {f['current']} A", 740, y+cell_h/2-18, 17)
        else:
            txt(f"SPARE FEEDER {i+1}", 700, y+cell_h/2, 20)

    txt("SECTION-I", 210, 2025, 25)
    txt("SECTION-II", 810, 2025, 25)
    dim_h(0, 1200, -100, "1200 mm")
    dim_h(0, 600, -55, "600 mm")
    dim_h(600, 1200, -55, "600 mm")
    dim_v(-100, 0, 2000, "2000 mm")

    # RIGHT SIDE ELEVATION, positioned to the right of front elevation.
    sx = 1450
    txt("RIGHT SIDE ELEVATION", sx, 2160, 35)
    rect(sx, 0, 600, 2000, "OUTLINE")
    rect(sx, 0, 600, 220)
    line(sx, 1750, sx+600, 1750)
    for yy in (500, 900, 1300):
        line(sx, yy, sx+600, yy)
    txt("ENCLOSURE DEPTH", sx+170, 1020, 22)
    txt("600 mm", sx+240, 970, 22)
    txt("BASE", sx+260, 90, 22)
    dim_h(sx, sx+600, -100, "600 mm DEPTH")
    dim_v(sx+680, 0, 2000, "2000 mm")

    # SINGLE-LINE DIAGRAM placed above the physical elevations.
    sy = 2700
    txt("PRELIMINARY SINGLE-LINE DIAGRAM", 0, sy+650, 35)
    txt(f"{project['panel_name']} - {project['system_voltage_v']} V", 0, sy+605, 22)

    rect(650, sy+510, 300, 65, "SYMBOLS")
    txt("INCOMING SUPPLY - RATING NOT SPECIFIED", 665, sy+535, 17)
    line(800, sy+510, 800, sy+455, "CONNECTIONS")
    rect(670, sy+390, 260, 65, "SYMBOLS")
    txt("INCOMER - NOT SELECTED", 700, sy+415, 20)
    line(800, sy+390, 800, sy+330, "CONNECTIONS")
    line(100, sy+330, 1900, sy+330, "BUSBAR")
    txt("MAIN BUSBAR - RATING NOT ESTABLISHED", 100, sy+350, 20, "BUSBAR")

    count = max(8, len(feeders))
    for i in range(count):
        x = 120 + i*(1700/max(1, count-1))
        line(x, sy+330, x, sy+245, "CONNECTIONS")
        rect(x-45, sy+180, 90, 65, "SYMBOLS")
        txt("CB NOT", x-30, sy+215, 16)
        txt("SELECTED", x-38, sy+192, 16)
        line(x, sy+180, x, sy+125, "CONNECTIONS")
        rect(x-65, sy+55, 130, 70, "SYMBOLS")
        if i < len(feeders):
            f = feeders[i]
            txt(f["tag"], x-20, sy+95, 20)
            txt(f"{f['power']} kW", x-45, sy+72, 16)
        else:
            txt(f"SPARE-{i+1}", x-40, sy+82, 18)

    txt("PRELIMINARY - ENGINEERING REVIEW REQUIRED", 0, sy-40, 24, "WARNING")
    txt("Incomer, protection, cable sizing, fault level and busbar withstand not verified.",
        0, sy-80, 18, "WARNING")
    txt("All geometry is indicative; verify component fit, clearances and construction.",
        0, sy-115, 18, "WARNING")

    stream = StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")
