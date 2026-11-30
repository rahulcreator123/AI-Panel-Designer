import sys
import unittest

sys.path.insert(0, ".")

from fastapi.testclient import TestClient
from backend.main import app

class PanelDesignerSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_home(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("docs", r.json())

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)

    def test_openapi(self):
        r = self.client.get("/openapi.json")
        self.assertEqual(r.status_code, 200)
        paths = r.json()["paths"]
        self.assertIn("/api/design/validate", paths)
        self.assertIn("/api/design/analyze-connections", paths)
        self.assertIn("/api/ai/ask-engineering", paths)

if __name__ == "__main__":
    unittest.main(verbosity=2)
