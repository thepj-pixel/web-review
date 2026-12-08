"""Automated tests for 10K channel directory FTS5 and GitHub Pages static site exporter."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.channel_harvester import seed_curated_youtube_channels
from backend.db import db_session, init_db
from backend.site_exporter import export_static_site, get_channel_directory_stats


class PipelineAndExporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_kosh.db"
        self.out_dir = Path(self._tmp.name) / "docs"
        init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_curated_youtube_channels_and_fts_search(self) -> None:
        added = seed_curated_youtube_channels(self.db_path)
        self.assertGreaterEqual(added, 20)

        stats = get_channel_directory_stats(self.db_path)
        self.assertGreaterEqual(stats["india"], 8)
        self.assertGreaterEqual(stats["global"], 10)

        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT d.name FROM channels_fts
                JOIN channel_directory d ON d.id = channels_fts.rowid
                WHERE channels_fts MATCH '"Davos"*'
                """
            ).fetchall()
            self.assertGreaterEqual(len(rows), 1)
            self.assertIn("Davos", rows[0]["name"])

    def test_static_site_exporter_generates_github_pages_bundle(self) -> None:
        seed_curated_youtube_channels(self.db_path)
        summary = export_static_site(output_dir=self.out_dir, db_path=self.db_path)

        self.assertEqual(summary["entries_exported"], 8)
        self.assertGreaterEqual(summary["channels_total"], 20)
        self.assertTrue((self.out_dir / "index.html").exists())
        self.assertTrue((self.out_dir / ".nojekyll").exists())
        self.assertTrue((self.out_dir / "data" / "entries.json").exists())
        self.assertTrue((self.out_dir / "data" / "channels_india.json").exists())
        self.assertTrue((self.out_dir / "data" / "channels_global.json").exists())

        html = (self.out_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="./styles.css"', html)
        self.assertIn('src="./app.js"', html)

        india_channels = json.loads(
            (self.out_dir / "data" / "channels_india.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(len(india_channels), 8)


if __name__ == "__main__":
    unittest.main()
