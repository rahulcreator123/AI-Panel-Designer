from io import StringIO
import ezdxf
from drawing_engine.ga_engine import geometry_for, make_ga_pdf, make_ga_dxf


def package(width=2400, height=2200, depth=800, sections=3, feeders=9):
    return {
        "project": {
            "project_name": "GA Test", "panel_name": "EB-MDB-01",
            "category": "MCC", "system_voltage_v": 415,
            "enclosure_width_mm": width, "enclosure_height_mm": height,
            "enclosure_depth_mm": depth, "section_count": sections,
        },
        "circuit_schedule": [
            {"tag": f"FDR-{i:02}", "quantity": 1, "power_kw_per_unit": 5.5,
             "calculated_current_a_per_unit": 10.2}
            for i in range(1, feeders + 1)
        ],
    }


def test_dimensions_and_sections_are_parameterized():
    g, feeders, _ = geometry_for(package())
    assert (g.width, g.height, g.depth, g.sections) == (2400, 2200, 800, 3)
    assert len(feeders) == 9


def test_pdf_is_diagram_only_pdf():
    data = make_ga_pdf(package())
    assert data.startswith(b"%PDF")
    assert len(data) > 1000


def test_dxf_round_trip_contains_dimensions_and_feeders():
    raw = make_ga_dxf(package())
    doc = ezdxf.read(StringIO(raw.decode("utf-8")))
    msp = doc.modelspace()
    labels = [e.dxf.text for e in msp if e.dxftype() == "TEXT"]
    assert "2400 mm" in labels
    assert "2200 mm" in labels
    assert "800 mm" in labels
    assert "FDR-09" in labels
    assert "INCOMER DEVICE - NOT SELECTED" in labels
    assert len(msp) > 30


def test_empty_feeder_panel_still_draws_enclosure():
    raw = make_ga_dxf(package(feeders=0))
    doc = ezdxf.read(StringIO(raw.decode("utf-8")))
    labels = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    assert "NO OUTGOING FEEDERS DEFINED" in labels


def test_customer_and_named_component_key_are_exported():
    from drawing_engine.ga_engine import component_schedule
    p = package()
    p["project"]["customer_name"] = "ACME INDUSTRIES"
    p["project"]["components"] = [{
        "tag": "Q0", "name": "MCCB 250 A", "function": "Main incomer protection",
        "location": "Incomer bay", "rating": "250 A"
    }]
    _, feeders, project = geometry_for(p)
    rows = component_schedule(p, feeders, project)
    assert rows[0]["tag"] == "Q0"
    assert rows[0]["name"] == "MCCB 250 A"
    assert any("CONTACTOR" in row["name"] for row in rows)
    assert any("OVERLOAD RELAY" in row["name"] for row in rows)
    assert any("TERMINAL BLOCKS" in row["name"] for row in rows)
    assert any("PROTECTIVE EARTH BAR" in row["name"] for row in rows)


def test_dxf_contains_customer_title_and_named_component_functions():
    p = package()
    p["project"]["customer_name"] = "ACME INDUSTRIES"
    p["project"]["components"] = [{
        "tag": "Q0", "name": "MCCB 250 A", "function": "Main incomer protection",
        "location": "Incomer bay", "rating": "250 A"
    }]
    raw = make_ga_dxf(p)
    doc = ezdxf.read(StringIO(raw.decode("utf-8")))
    labels = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    assert any("ACME INDUSTRIES" in x for x in labels)
    assert any("MCCB 250 A" in x for x in labels)
    assert any("FUNCTION: Main incomer protection" in x for x in labels)
    assert any("VERTICAL BUSBAR CHAMBER" in x for x in labels)
    assert any("CABLE CHAMBER" in x for x in labels)


def test_pdf_component_legend_has_customer_and_full_device_names():
    from pypdf import PdfReader
    from io import BytesIO
    p = package()
    p["project"].update({
        "customer_name": "ACME INDUSTRIES",
        "components": [{
            "tag": "Q0", "name": "MCCB 250 A", "function": "Main incomer protection",
            "location": "Incomer compartment", "rating": "250 A"
        }]
    })
    pdf = make_ga_pdf(p)
    pages = PdfReader(BytesIO(pdf)).pages
    assert len(pages) >= 2
    all_text = "\n".join(page.extract_text() or "" for page in pages)
    assert "ACME INDUSTRIES" in all_text
    assert "MCCB 250 A" in all_text
    assert "Main incomer protection" in all_text
    assert "MULTIFUNCTION METER" in all_text
    assert "PHASE INDICATION LAMPS" in all_text
    assert "TERMINAL BLOCKS" in all_text


def test_multiple_panel_sizes_preserve_requested_envelope():
    for dims in ((1200, 2000, 600, 2), (3000, 2400, 1000, 5), (1800, 2100, 700, 3)):
        p = package(*dims[:3], sections=dims[3], feeders=7)
        g, feeders, _ = geometry_for(p)
        assert (g.width, g.height, g.depth, g.sections) == dims
        assert len(feeders) == 7
