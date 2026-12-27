import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

import database
from app import app


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "score.db"
        self.env = patch.dict(os.environ, {
            "DATABASE_URL": "", "VERCEL": "", "VERCEL_ENV": "",
            "SQLITE_DB_PATH": str(self.db),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = app.test_client()

    def test_portfolio_and_resume_do_not_touch_database(self):
        with patch("database.sqlite3.connect", side_effect=AssertionError("Unexpected database access")):
            for path in ("/", "/static/css/style.css", "/static/js/main.js",
                         "/static/i18n/en.json", "/static/images/profile.png"):
                with self.client.get(path) as response:
                    self.assertEqual(response.status_code, 200, path)
            with self.client.get("/resume") as response:
                self.assertEqual(response.status_code, 200)
                self.assertIn("attachment", response.headers["Content-Disposition"])
                self.assertTrue(response.data.startswith(b"%PDF"))
        self.assertFalse(self.db.exists())

    def test_legacy_sqlite_data_survives(self):
        conn = sqlite3.connect(self.db)
        try:
            conn.execute("""
                CREATE TABLE scores (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL,
                    score INTEGER NOT NULL, last_comment TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("INSERT INTO scores (username, score, last_comment) VALUES (?, ?, ?)",
                         ("Existing", 98, "Old comment"))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(self.client.get("/api/leaderboard").json, {
            "top_scores": [{"username": "Existing", "score": 98}],
            "last_comment": "Old comment",
        })
        self.assertEqual(self.client.post("/api/save_score", json={"username": "New", "score": 100}).json["score_id"], 2)

    def test_sqlite_leaderboard_lifecycle(self):
        self.assertEqual(self.client.get("/api/leaderboard").json, {
            "top_scores": [], "last_comment": None,
        })
        for i in range(7):
            response = self.client.post("/api/save_score", json={"username": f"Player {i}", "score": i})
            self.assertEqual(response.status_code, 200)
        score_id = response.json["score_id"]
        self.assertEqual(self.client.post("/api/save_comment", json={
            "score_id": score_id, "comment": "Nice!",
        }).json, {"status": "ok"})
        # A fresh client still sees already-committed scores.
        result = app.test_client().get("/api/leaderboard").json
        self.assertEqual([row["score"] for row in result["top_scores"]], [6, 5, 4, 3, 2])
        self.assertEqual(result["last_comment"], "Nice!")

    def test_vercel_missing_database_does_not_create_sqlite(self):
        with patch.dict(os.environ, {"VERCEL": "1"}):
            self.assertEqual(self.client.get("/").status_code, 200)
            for path, data in (
                ("/api/save_score", {"username": "Player", "score": 5}),
                ("/api/save_comment", {"score_id": 1, "comment": "test"}),
            ):
                self.assertEqual(self.client.post(path, json=data).status_code, 503)
            self.assertEqual(self.client.get("/api/leaderboard").status_code, 503)
        self.assertFalse(self.db.exists())

    def test_database_outage_does_not_break_portfolio(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test.invalid/db"}):
            with patch("database.psycopg.connect", side_effect=psycopg.OperationalError("offline")):
                self.assertEqual(self.client.get("/").status_code, 200)
                response = self.client.get("/api/leaderboard")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json["status"], "error")
        self.assertFalse(self.db.exists())

    def test_demos_and_contact(self):
        self.assertIn("result", self.client.post("/api/asciibar", json={"numbers": "1,2"}).json)
        self.assertEqual(self.client.post("/api/emojify", json={"text": ":fire:"}).json["result"], "🔥")
        with patch.dict(os.environ, {"RESEND_API_KEY": "test", "CONTACT_RECEIVER_EMAIL": "test@example.com"}):
            with patch("routes.portfolio.requests.post") as send:
                send.return_value.status_code = 200
                response = self.client.post("/api/contact", json={
                    "name": "Test", "email": "visitor@example.com", "message": "Hello"
                })
                self.assertEqual(response.json, {"ok": True})
                send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
