import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.v1 import feedback
from app.db.repository import FestivalRepository


class FakeRepository:
    def __init__(self):
        self.reports = []

    def get_feedback_reports(self):
        return list(self.reports)

    def save_feedback_report(self, report):
        self.reports.append(report)


class FakeWebSocketManager:
    def __init__(self):
        self.messages = []

    async def broadcast(self, event_type, payload):
        self.messages.append((event_type, payload))


class FeedbackApiTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeRepository()
        self.socket_manager = FakeWebSocketManager()
        app = FastAPI()
        app.include_router(feedback.router)
        self.repository_patch = patch.object(feedback, "repository", self.repository)
        self.socket_patch = patch.object(feedback, "ws_manager", self.socket_manager)
        self.repository_patch.start()
        self.socket_patch.start()
        self.addCleanup(self.repository_patch.stop)
        self.addCleanup(self.socket_patch.stop)
        self.client = TestClient(app)

    def test_repeated_low_audio_feedback_alerts_sound_team_once(self):
        body = {
            "category": "audio",
            "rating": 2,
            "zone_id": "ZONA 01",
            "zone_name": "Scena Principală",
            "comment": "Sunet distorsionat",
        }

        for _ in range(2):
            response = self.client.post("/feedback", json=body)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["summary"]["active_alerts"], [])

        third = self.client.post("/feedback", json=body)
        self.assertEqual(third.status_code, 201)
        alert = third.json()["summary"]["active_alerts"][0]
        self.assertEqual(alert["target_team"], "Inginerii de sunet")
        self.assertEqual(alert["count"], 3)
        self.assertEqual(alert["zone_id"], "ZONA 01")

        fourth = self.client.post("/feedback", json=body)
        self.assertEqual(fourth.status_code, 201)
        alert_messages = [message for message in self.socket_manager.messages if message[0] == "FEEDBACK_ALERT"]
        self.assertEqual(len(alert_messages), 1)

        summary = self.client.get("/feedback/summary").json()
        self.assertEqual(summary["total_reports"], 4)
        self.assertEqual(summary["categories"][0]["category"], "audio")
        self.assertEqual(summary["categories"][0]["count"], 4)

    def test_submission_validation_rejects_bad_rating_and_empty_location(self):
        body = {
            "category": "staff",
            "rating": 6,
            "zone_id": "ZONA 01",
            "zone_name": "Scena Principală",
        }
        self.assertEqual(self.client.post("/feedback", json=body).status_code, 422)

        body["rating"] = 3
        body["zone_name"] = "   "
        self.assertEqual(self.client.post("/feedback", json=body).status_code, 422)


class FeedbackPersistenceTests(unittest.TestCase):
    def test_feedback_reports_are_persisted_with_bounded_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            repository = FestivalRepository.__new__(FestivalRepository)
            repository._state = {
                "feedbackReports": [{"id": f"report-{index}"} for index in range(1000)]
            }
            repository._local_path = Path(temp_dir) / "state.json"
            report = {"id": "newest-report", "category": "audio"}

            repository.save_feedback_report(report)

            reports = repository.get_feedback_reports()
            self.assertEqual(len(reports), 1000)
            self.assertEqual(reports[0]["id"], "report-1")
            self.assertEqual(reports[-1], report)
            self.assertIn('"feedbackReports"', repository._local_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
