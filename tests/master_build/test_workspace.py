import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app
from backend.api.routes import workspace


class WorkspaceTests(unittest.TestCase):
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

    def payload(self):
        return {
            "project_name": "Test Project",
            "panel_name": "MDB-01",
            "system_voltage_v": 415,
            "phase_count": 3,
            "circuits": [
                {
                    "tag": "FDR-01",
                    "description": "Test three phase load",
                    "phase_count": 3,
                    "voltage_v": 415,
                    "power_kw": 10,
                    "power_factor": 0.9,
                    "efficiency": 0.95,
                    "quantity": 1,
                    "cable_rating_a": 30,
                    "protective_device_rating_a": 10
                }
            ]
        }

    def test_create_get_and_persist(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        self.assertEqual(created.status_code, 201, created.text)
        pid = created.json()["project"]["project_id"]
        fetched = self.client.get(f"/api/workspace/designs/{pid}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["panel_name"], "MDB-01")

    def test_summary_calculates_current_and_flags_screening(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        pid = created.json()["project"]["project_id"]
        result = self.client.get(f"/api/workspace/designs/{pid}/summary")
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertEqual(data["circuit_count"], 1)
        self.assertGreater(data["circuits"][0]["calculated_current_a_total"], 0)
        self.assertEqual(data["failed_screening_checks"], 1)
        self.assertEqual(data["status"], "ENGINEERING_REVIEW_REQUIRED")

    def test_missing_optional_ratings_are_not_checked(self):
        payload = self.payload()
        payload["circuits"][0].pop("cable_rating_a")
        payload["circuits"][0].pop("protective_device_rating_a")
        created = self.client.post("/api/workspace/designs", json=payload)
        pid = created.json()["project"]["project_id"]
        data = self.client.get(f"/api/workspace/designs/{pid}/summary").json()
        self.assertEqual(data["not_checked_items"], 2)

    def test_duplicate_tags_rejected(self):
        payload = self.payload()
        payload["circuits"].append({**payload["circuits"][0], "circuit_id": "second-id"})
        response = self.client.post("/api/workspace/designs", json=payload)
        self.assertEqual(response.status_code, 422)

    def test_unknown_project_returns_404(self):
        response = self.client.get("/api/workspace/designs/00000000-0000-0000-0000-000000000000")
        self.assertEqual(response.status_code, 404)

    def test_circuit_schedule(self):
        created = self.client.post("/api/workspace/designs", json=self.payload())
        pid = created.json()["project"]["project_id"]
        response = self.client.get(f"/api/workspace/designs/{pid}/circuit-schedule")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["rows"]), 1)


if __name__ == "__main__":
    unittest.main()
