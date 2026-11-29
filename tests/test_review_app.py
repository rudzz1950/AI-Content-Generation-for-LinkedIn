import json
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import review_app


class ReviewTests(unittest.TestCase):
    def test_url_validation(self):
        self.assertEqual(review_app.paper_id("https://arxiv.org/abs/2401.12345v2"), "2401.12345v2")
        self.assertEqual(review_app.paper_id("https://arxiv.org/html/2509.19012v1"), "2509.19012v1")
        for url in ("http://arxiv.org/abs/2401.12345", "https://arxiv.org.evil.test/abs/2401.12345", "https://arxiv.org/abs/2401.12345?x=1", "https://127.0.0.1/abs/2401.12345"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                review_app.paper_id(url)

    def test_create_and_save_revision(self):
        paper = {"id": "2401.12345", "title": "Robot research", "abstract": "Evidence", "url": "https://arxiv.org/abs/2401.12345", "published": "2024", "authors": ["Researcher"]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(review_app, "DB_PATH", Path(tmp) / "test.sqlite3"):
            draft_id = review_app.create_draft(paper)
            review_app.save_revision(draft_id, "My edited draft", "approved")
            with closing(review_app.connect()) as db, db:
                draft = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
                revisions = db.execute("SELECT * FROM revisions WHERE draft_id=?", (draft_id,)).fetchall()
            self.assertEqual(json.loads(draft["paper_json"]), paper)
            self.assertEqual(draft["status"], "approved")
            self.assertIn("[Explain", draft["original"])
            self.assertEqual(revisions[0]["content"], "My edited draft")
            with self.assertRaises(ValueError):
                review_app.save_revision(draft_id, "", "approved")


if __name__ == "__main__":
    unittest.main()
