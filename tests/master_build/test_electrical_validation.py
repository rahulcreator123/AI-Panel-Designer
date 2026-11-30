import unittest
from fastapi.testclient import TestClient

from backend.main import app
from backend.api.schemas.panel_models import PanelDesign, PanelCategory
from validation_engine.electrical_validator import validate_electrical_design


def make_design(component_voltage=415, system_voltage=415):
    return PanelDesign(
        design_id="PHASE6-TEST",
        specification={
            "project_name": "Phase 6 Test",
            "panel_name": "Test Panel",
            "category": next(iter(PanelCategory)).value,
            "system_voltage_v": system_voltage,
            "phase_count": 3,
            "frequency_hz": 50,
            "fault_level_ka": 25,
        },
        components=[{
            "component_id": "C1",
            "tag": "QF1",
            "description": "Test component",
            "category": "protective_device",
            "rated_voltage_v": component_voltage,
            "rated_current_a": 100,
            "manufacturer": "Example",
            "part_number": "DEMO-1",
            "datasheet_reference": "DEMO-DATASHEET",
            "verified_data": True,
        }],
        terminals=[],
        connections=[],
    )


class ElectricalValidationTests(unittest.TestCase):
    def test_component_voltage_rating_pass(self):
        result = validate_electrical_design(make_design())
        voltage_checks = [
            c for c in result["checks"]
            if c["name"] == "Component voltage rating"
        ]
        self.assertEqual(voltage_checks[0]["status"], "PASS")

    def test_component_voltage_rating_fail(self):
        result = validate_electrical_design(make_design(230, 415))
        self.assertEqual(result["status"], "FAIL_SCREENING")
        self.assertGreater(result["failed_checks"], 0)

    def test_missing_system_voltage_is_not_checked(self):
        result = validate_electrical_design(make_design(415, None))
        self.assertTrue(any(
            c["name"] == "Panel system voltage" and c["status"] == "NOT_CHECKED"
            for c in result["checks"]
        ))

    def test_missing_component_current_rating_warning(self):
        design = make_design()
        design.components[0].rated_current_a = None
        result = validate_electrical_design(design)
        self.assertTrue(any(
            c["name"] == "Component current rating" and c["status"] == "NOT_CHECKED"
            for c in result["checks"]
        ))

    def test_unverified_component_warning(self):
        design = make_design()
        design.components[0].verified_data = False
        result = validate_electrical_design(design)
        self.assertTrue(any(
            c["name"] == "Component data verification" and c["status"] == "NOT_CHECKED"
            for c in result["checks"]
        ))

    def test_missing_fault_level_warning(self):
        design = make_design()
        design.specification.fault_level_ka = None
        result = validate_electrical_design(design)
        self.assertTrue(any(
            c["name"] == "Prospective fault level" and c["status"] == "NOT_CHECKED"
            for c in result["checks"]
        ))

    def test_engineering_review_always_required(self):
        result = validate_electrical_design(make_design())
        self.assertTrue(result["engineering_review_required"])
        self.assertIn("not establish electrical safety", result["scope_note"])

    def test_api_endpoint(self):
        client = TestClient(app)
        payload = make_design().model_dump(mode="json")
        response = client.post("/api/design/electrical-validation", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["design_id"], "PHASE6-TEST")

    def test_api_detects_voltage_rating_failure(self):
        client = TestClient(app)
        payload = make_design(230, 415).model_dump(mode="json")
        response = client.post("/api/design/electrical-validation", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "FAIL_SCREENING")


if __name__ == "__main__":
    unittest.main(verbosity=2)
