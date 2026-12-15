from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "src/inspection_bot_dashboard"))
import app


class Dashboard(unittest.TestCase):
    def test_validation_severity_and_pdf(self):
        client = app.app.test_client()
        client.post("/api/reset_demo")
        url = "/api/simulate_alert"
        for invalid in ([], {}, {"rack_id": "rack_1_1", "confidence": -1}):
            self.assertEqual(client.post(url, json=invalid).status_code, 400)
        self.assertEqual(client.get("/api/alerts").json, [])
        for critical in (True, False):
            alert = dict(rack_id="rack_1_1", anomaly_type="red_led", critical=critical)
            self.assertEqual(client.post(url, json=alert).status_code, 200)
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "REPORTS_DIR", folder):
            data = client.post("/api/generate_report").json
            self.assertEqual(data["health_score"], 85)
            self.assertTrue((Path(folder) / data["filename"]).read_bytes().startswith(b"%PDF"))

    def test_mqtt_message_rejects_invalid_confidence(self):
        from types import SimpleNamespace
        client = app.app.test_client()
        client.post("/api/reset_demo")
        message = SimpleNamespace(payload=b'{"rack_id":"rack_1_1","anomaly_type":"red_led","confidence":"x"}')
        app.on_mqtt_message(None, None, message)
        self.assertEqual(client.get("/api/alerts").json, [])
