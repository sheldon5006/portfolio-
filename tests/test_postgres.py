"""Optional integration tests against a real, non-production PostgreSQL server."""

import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

import database
from app import app
from scripts.migrate_sqlite import migrate


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "TEST_DATABASE_URL not set")
class PostgresTests(unittest.TestCase):
    def setUp(self):
        self.url = os.environ["TEST_DATABASE_URL"]
        self.schema = "portfolio_test_" + uuid.uuid4().hex
        with psycopg.connect(self.url) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.addCleanup(self.drop_schema)
        env = patch.dict(os.environ, {
            "DATABASE_URL": make_conninfo(self.url, options=f"-c search_path={self.schema}"),
            "VERCEL": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        self.client = app.test_client()

    def drop_schema(self):
        with psycopg.connect(self.url) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))

    def test_postgres_score_and_comment(self):
        self.assertEqual(self.client.get("/api/leaderboard").json, {"top_scores": [], "last_comment": None})
        result = self.client.post("/api/save_score", json={"username": "Player", "score": 42})
        self.assertEqual(result.status_code, 200)
        score_id = result.json["score_id"]
        self.assertEqual(self.client.post("/api/save_comment", json={
            "score_id": score_id, "comment": "Hello",
        }).json, {"status": "ok"})
        self.assertEqual(app.test_client().get("/api/leaderboard").json, {
            "top_scores": [{"username": "Player", "score": 42}],
            "last_comment": "Hello",
        })

    def test_import_existing_sqlite_and_reset_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "score.db"
            with patch.dict(os.environ, {"DATABASE_URL": "", "VERCEL": "", "VERCEL_ENV": "", "SQLITE_DB_PATH": str(path)}):
                score_id = database.save_score("Old player", 25)
                database.save_comment(score_id, "Old comment")
            self.assertEqual(migrate(path), 1)
            self.assertEqual(database.get_leaderboard(), {
                "top_scores": [{"username": "Old player", "score": 25}],
                "last_comment": "Old comment",
            })
            self.assertGreater(database.save_score("New player", 60), score_id)
            with self.assertRaisesRegex(ValueError, "not empty"):
                migrate(path)


if __name__ == "__main__":
    unittest.main()
