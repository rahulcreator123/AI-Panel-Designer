import unittest
from fastapi.testclient import TestClient
from backend.main import app

from engineering_core.protection.protection_checks import cable_protection_check

client = TestClient(app)


class ProtectionEngineTests(unittest.TestCase):

    def test_valid_cable(self):
        result = cable_protection_check(100, 160, 125, 0.9, 0.95, 1.0)
        self.assertEqual(result["status"], "PASS_WITH_SCOPE_LIMITATIONS")
        self.assertAlmostEqual(result["effective_cable_rating_a"], 136.8)

    def test_device_exceeds_cable(self):
        result = cable_protection_check(100, 125, 160)
        self.assertEqual(result["status"], "FAIL")

    def test_design_current_exceeds_device(self):
        result = cable_protection_check(150, 200, 125)
        self.assertEqual(result["status"], "FAIL")

    def test_breaking_capacity_failure(self):
        result = cable_protection_check(
            100, 160, 125,
            breaking_capacity_ka=10,
            prospective_fault_current_ka=15
        )
        self.assertEqual(result["status"], "FAIL")

    def test_breaking_capacity_pass(self):
        result = cable_protection_check(
            100, 160, 125,
            breaking_capacity_ka=25,
            prospective_fault_current_ka=15
        )
        self.assertEqual(result["status"], "PASS_WITH_SCOPE_LIMITATIONS")

    def test_missing_fault_value(self):
        with self.assertRaises(ValueError):
            cable_protection_check(
                100, 160, 125, breaking_capacity_ka=25
            )

    def test_invalid_factor(self):
        with self.assertRaises(ValueError):
            cable_protection_check(100, 160, 125, ambient_factor=1.2)

    def test_api_success(self):
        response = client.post(
            "/api/engineering/protection/cable-protection-check",
            json={
                "design_current_a": 100,
                "cable_tabulated_rating_a": 160,
                "protective_device_rating_a": 125,
                "ambient_factor": 0.9,
                "grouping_factor": 0.95,
                "installation_factor": 1.0,
                "breaking_capacity_ka": 25,
                "prospective_fault_current_ka": 15
            }
        )
        self.assertEqual(response.status_code, 200)

    def test_api_invalid_factor(self):
        response = client.post(
            "/api/engineering/protection/cable-protection-check",
            json={
                "design_current_a": 100,
                "cable_tabulated_rating_a": 160,
                "protective_device_rating_a": 125,
                "ambient_factor": 1.2
            }
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)

