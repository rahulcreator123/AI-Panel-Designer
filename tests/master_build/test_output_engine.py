import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app
from backend.api.routes import workspace
from drawing_engine.output_generator import (
    build_output_package, make_pdf, make_excel, make_dxf
)


class OutputEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_store = workspace.STORE
        workspace.STORE = Path(self.temp.name)

    def tearDown(self):
        workspace.STORE = self.old_store
        self.temp.cleanup()

    def create_project(self):
        payload = {
            "project_id": "12345678-1234-1234-1234-123456789abc",
            "project_name": "Output Test",
            "panel_name": "MDB-TEST",
            "category": "MDB",
            "system_voltage_v": 415,
            "phase_count": 3,
            "circuits": [{
                "circuit_id": "circuit-1",
                "tag": "FDR-01",
                "description": "Test load",
                "phase_count": 3,
                "voltage_v": 415,
                "power_kw": 10,
                "power_factor": 0.9,
                "efficiency": 0.95,
                "quantity": 1
            }]
        }
        response = self.client.post("/api/workspace/designs", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return payload["project_id"]

    def test_output_package_uses_workspace(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/outputs")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(len(data["circuit_schedule"]), 1)
        self.assertEqual(data["circuit_schedule"][0]["tag"], "FDR-01")
        self.assertEqual(data["bom"]["status"], "INCOMPLETE_NO_COMPONENT_LINKS")
        self.assertEqual(data["engineering_status"], "ENGINEERING_REVIEW_REQUIRED")

    def test_missing_cable_inputs_are_not_checked(self):
        pid = self.create_project()
        data = self.client.get(f"/api/workspace/designs/{pid}/outputs").json()
        row = data["cable_schedule"][0]
        self.assertEqual(row["status"], "NOT_CHECKED")
        self.assertIsNone(row["cable_size_mm2"])
        self.assertGreater(len(row["missing_inputs"]), 0)

    def test_pdf_export(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/export/pdf")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_excel_export(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/export/xlsx")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.content.startswith(b"PK"))

    def test_dxf_export(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/export/dxf")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreater(len(response.content), 100)

    def test_invalid_export_format_rejected(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/export/png")
        self.assertEqual(response.status_code, 422)

    def test_terminal_schedule_validates_topology(self):
        pid = self.create_project()
        data = {
            "components": [
                {"component_id": "Q1"},
                {"component_id": "LOAD1"}
            ],
            "terminals": [
                {"terminal_id": "Q1-T1", "component_id": "Q1",
                 "direction": "SOURCE"},
                {"terminal_id": "LOAD1-L1", "component_id": "LOAD1",
                 "direction": "SINK"}
            ],
            "connections": [
                {"from_terminal": "Q1-T1", "to_terminal": "LOAD1-L1",
                 "wire_number": "W001"}
            ]
        }
        response = self.client.post(
            f"/api/workspace/designs/{pid}/terminal-schedule", json=data
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["rows"][0]["wire_number"], "W001")

    def test_generators_return_nonempty_bytes(self):
        pid = self.create_project()
        project = workspace._load(pid)
        package = build_output_package(project)
        self.assertTrue(make_pdf(package).startswith(b"%PDF"))
        self.assertTrue(make_excel(package).startswith(b"PK"))
        self.assertGreater(len(make_dxf(package)), 100)


    def test_sld_layout_contains_workspace_feeders(self):
        from drawing_engine.output_generator import build_sld_layout

        pid = self.create_project()
        project = workspace._load(pid)
        layout = build_sld_layout(build_output_package(project))

        self.assertEqual(layout["drawing_type"], "PRELIMINARY_SINGLE_LINE_DIAGRAM")
        self.assertEqual(len(layout["feeders"]), 1)
        self.assertEqual(layout["feeders"][0]["tag"], "FDR-01")
        self.assertEqual(
            layout["feeders"][0]["protective_device"], "NOT_SELECTED"
        )
        self.assertEqual(layout["incomer"]["rating"], "NOT_SPECIFIED")
        self.assertTrue(layout["warnings"])

    def test_sld_json_endpoint(self):
        pid = self.create_project()
        response = self.client.get(f"/api/workspace/designs/{pid}/sld")

        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["feeders"][0]["tag"], "FDR-01")
        self.assertEqual(data["engineering_status"], "ENGINEERING_REVIEW_REQUIRED")

    def test_dxf_contains_structured_sld_entities(self):
        import ezdxf
        from io import StringIO

        pid = self.create_project()
        project = workspace._load(pid)
        content = make_dxf(build_output_package(project)).decode("utf-8")
        document = ezdxf.read(StringIO(content))
        modelspace = document.modelspace()

        self.assertGreater(len(modelspace), 15)
        labels = [
            entity.dxf.text
            for entity in modelspace
            if entity.dxftype() == "TEXT"
        ]
        self.assertTrue(any("INCOMER" in label for label in labels))
        self.assertTrue(any("BUSBAR" in label for label in labels))
        self.assertTrue(any("FDR-01" in label for label in labels))
        self.assertTrue(any("NOT SELECTED" in label for label in labels))


if __name__ == "__main__":
    unittest.main()
