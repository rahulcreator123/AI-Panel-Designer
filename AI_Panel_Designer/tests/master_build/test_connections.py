import unittest
from fastapi.testclient import TestClient

from connection_engine.topology.connection_validator import validate_topology
from backend.main import app


class ConnectionTopologyTests(unittest.TestCase):

    def setUp(self):
        self.data = {
            "components": [
                {"component_id": "Q1", "category": "MCB"},
                {"component_id": "LOAD1", "category": "LOAD"},
            ],
            "terminals": [
                {
                    "terminal_id": "Q1_OUT",
                    "component_id": "Q1",
                    "direction": "SOURCE",
                    "voltage_class": "415V",
                    "required": True,
                },
                {
                    "terminal_id": "LOAD1_IN",
                    "component_id": "LOAD1",
                    "direction": "SINK",
                    "voltage_class": "415V",
                    "required": True,
                },
            ],
            "connections": [
                {
                    "from_terminal": "Q1_OUT",
                    "to_terminal": "LOAD1_IN",
                    "wire_number": "W001",
                }
            ],
        }

    def test_valid_connection(self):
        result = validate_topology(self.data)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["connection_count"], 1)

    def test_unknown_terminal(self):
        data = self.data.copy()
        data["connections"] = [{
            "from_terminal": "UNKNOWN",
            "to_terminal": "LOAD1_IN",
        }]
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(result["errors"])

    def test_self_connection(self):
        data = self.data.copy()
        data["connections"] = [{
            "from_terminal": "Q1_OUT",
            "to_terminal": "Q1_OUT",
        }]
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")

    def test_duplicate_terminal(self):
        data = self.data.copy()
        data["terminals"].append(data["terminals"][0].copy())
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("Duplicate terminal_id" in e for e in result["errors"]))

    def test_required_terminal_disconnected(self):
        data = self.data.copy()
        data["connections"] = []
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("Required terminal" in e for e in result["errors"]))

    def test_voltage_class_mismatch(self):
        data = self.data.copy()
        data["terminals"][1]["voltage_class"] = "230V"
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")

    def test_wrong_direction(self):
        data = self.data.copy()
        data["terminals"][0]["direction"] = "SINK"
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")

    def test_duplicate_wire_number(self):
        data = self.data.copy()
        data["components"].append({"component_id": "Q2"})
        data["terminals"].append({
            "terminal_id": "Q2_IN",
            "component_id": "Q2",
            "direction": "SINK",
        })
        data["connections"].append({
            "from_terminal": "Q1_OUT",
            "to_terminal": "Q2_IN",
            "wire_number": "W001",
        })
        result = validate_topology(data)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("Duplicate wire number" in e for e in result["errors"]))

    def test_api_validate(self):
        client = TestClient(app)
        response = client.post("/api/connections/validate", json=self.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "PASS")

    def test_api_schedule(self):
        client = TestClient(app)
        response = client.post("/api/connections/schedule", json=self.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["connection_count"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

