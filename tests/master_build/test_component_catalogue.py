import unittest
import uuid
from fastapi.testclient import TestClient

from backend.main import app
from component_library.catalogue import (
    add_component,
    get_component,
    search_components,
    validate_component,
)

client = TestClient(app)


def sample_component(component_id=None):
    if component_id is None:
        component_id = "TEST-MCB-" + uuid.uuid4().hex
    return {
        "component_id": component_id,
        "category": "MCB",
        "manufacturer": "Example Manufacturer",
        "product_series": "Illustrative Series",
        "model": "DEMO-001",
        "rated_voltage_v": 415,
        "rated_current_a": 32,
        "poles": 4,
        "verification_status": "UNVERIFIED",
        "commercial_use_status": "UNKNOWN",
    }


class ComponentCatalogueTests(unittest.TestCase):

    def test_add_and_get_component(self):
        data = sample_component()
        add_component(data)
        result = get_component(data["component_id"])
        self.assertEqual(result["model"], "DEMO-001")
        self.assertEqual(result["verification_status"], "UNVERIFIED")

    def test_search_category(self):
        result = search_components(category="MCB")
        self.assertIsInstance(result, list)

    def test_reject_missing_manufacturer(self):
        data = sample_component()
        data["manufacturer"] = ""
        with self.assertRaises(ValueError):
            validate_component(data)

    def test_reject_invalid_verification_status(self):
        data = sample_component()
        data["verification_status"] = "APPROVED"
        with self.assertRaises(ValueError):
            validate_component(data)

    def test_reject_negative_rating(self):
        data = sample_component()
        data["rated_current_a"] = -10
        with self.assertRaises(ValueError):
            validate_component(data)

    def test_api_search(self):
        response = client.get("/api/catalogue/components")
        self.assertEqual(response.status_code, 200)
        self.assertIn("components", response.json())

    def test_api_create(self):
        data = sample_component("API-TEST-MCB-" + uuid.uuid4().hex)
        response = client.post("/api/catalogue/components", json=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["component_id"], data["component_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

