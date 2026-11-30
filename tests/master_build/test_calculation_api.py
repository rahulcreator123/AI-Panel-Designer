import unittest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


class CalculationAPITests(unittest.TestCase):

    def test_three_phase_current(self):
        r = client.post(
            "/api/engineering/calculations/three-phase-current",
            json={
                "power_kw": 100,
                "voltage_v": 415,
                "power_factor": 0.9
            }
        )
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["value"], 154.58, places=1)
        self.assertIn("formula", r.json())
        self.assertIn("warnings", r.json())

    def test_single_phase_current(self):
        r = client.post(
            "/api/engineering/calculations/single-phase-current",
            json={
                "power_kw": 2.3,
                "voltage_v": 230,
                "power_factor": 1
            }
        )
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["value"], 10.0)

    def test_voltage_drop(self):
        r = client.post(
            "/api/engineering/calculations/voltage-drop",
            json={
                "current_a": 100,
                "length_m": 50,
                "resistance_ohm_per_km": 0.5,
                "reactance_ohm_per_km": 0.08,
                "voltage_v": 415,
                "power_factor": 0.9
            }
        )
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.json()["value"], 0)

    def test_cable_rating_pass(self):
        r = client.post(
            "/api/engineering/calculations/cable-rating-check",
            json={"load_current_a": 100, "cable_rating_a": 125}
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["passes_supplied_rating_check"])

    def test_cable_rating_fail(self):
        r = client.post(
            "/api/engineering/calculations/cable-rating-check",
            json={"load_current_a": 150, "cable_rating_a": 125}
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["passes_supplied_rating_check"])

    def test_busbar_resistance(self):
        r = client.post(
            "/api/engineering/calculations/busbar-resistance",
            json={"length_m": 1, "area_mm2": 100}
        )
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["value"], 0.00017241)

    def test_busbar_power_loss(self):
        r = client.post(
            "/api/engineering/calculations/busbar-power-loss",
            json={"current_a": 100, "resistance_ohm": 0.01}
        )
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(r.json()["value"], 100)

    def test_invalid_power_factor_rejected(self):
        r = client.post(
            "/api/engineering/calculations/three-phase-current",
            json={
                "power_kw": 100,
                "voltage_v": 415,
                "power_factor": 1.2
            }
        )
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
