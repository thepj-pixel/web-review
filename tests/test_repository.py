"""Automated tests for Kosh SQLite schema, FTS5 search, CRUD, and digests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend import repository as repo
from backend.models import (
    DigestCompileRequest,
    EntryCreate,
    EntryUpdate,
    NoteCreate,
    SourceCreate,
    SourceUpdate,
)
from backend.seed import seed_if_empty


class KoshRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_kosh.db"
        seed_if_empty(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_seed_is_idempotent_and_populates_data(self) -> None:
        stats = repo.get_stats(self.db_path)
        self.assertEqual(stats["total_entries"], 8)
        self.assertGreaterEqual(stats["india_entries"], 5)
        self.assertGreaterEqual(stats["total_sources"], 8)
        self.assertEqual(stats["total_notes"], 2)

        # Running seed again should not duplicate anything
        second = seed_if_empty(self.db_path)
        self.assertEqual(second["entries"], 0)
        self.assertEqual(repo.get_stats(self.db_path)["total_entries"], 8)

    def test_fts5_search_matches_transcript_and_summary(self) -> None:
        # "substation" appears in Davos quote/transcript
        results = repo.search_entries("substation", db_path=self.db_path)
        self.assertEqual(len(results), 1)
        self.assertIn("Davos", results[0]["title"])

        # "DISCOM" appears in Foundations summary
        discom = repo.search_entries("DISCOM", region="india", db_path=self.db_path)
        self.assertEqual(len(discom), 1)
        self.assertEqual(discom[0]["category_slug"], "foundations")

    def test_entry_lifecycle_and_fts_sync(self) -> None:
        created = repo.create_entry(
            EntryCreate(
                title="Semiconductor Packaging & Indian Metrology",
                speaker="Dr. Meenakshi Verma",
                organization="Bengaluru Hardware Forum",
                url="https://youtube.com/watch?v=demo123",
                media_type="lecture",
                region="india",
                category_slug="manufacturing",
                duration_seconds=2700,
                tldr="Why metrology and substrate testing determine OSAT yield.",
                key_takeaways=["Yield beats capacity.", "Metrology is boring but decisive."],
                transcript_text="In OSAT packaging, thermal cycling reliability separates great plants from average ones.",
                tags=["semiconductors", "india", "osat"],
            ),
            db_path=self.db_path,
        )
        self.assertEqual(created["status"], "summarized")
        self.assertTrue(created["has_transcript"])

        # FTS5 trigger indexed the new transcript automatically
        hits = repo.search_entries("thermal cycling", db_path=self.db_path)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], created["id"])

        # Update bookmark & read state
        updated = repo.update_entry(
            created["id"],
            EntryUpdate(is_bookmarked=True, is_read=True),
            db_path=self.db_path,
        )
        assert updated is not None
        self.assertTrue(updated["is_bookmarked"])
        self.assertTrue(updated["is_read"])

        # Delete entry removes it from FTS5 index too
        self.assertTrue(repo.delete_entry(created["id"], db_path=self.db_path))
        self.assertEqual(repo.search_entries("thermal cycling", db_path=self.db_path), [])

    def test_sources_and_notes_crud(self) -> None:
        src = repo.create_source(
            SourceCreate(
                name="Daily Watch: Indian Space Startups",
                source_type="keyword_watch",
                region="india",
                category_slug="ai-tech",
                keywords=["ISRO", "Indian space manufacturing"],
                description="Track new space engineering talks.",
            ),
            db_path=self.db_path,
        )
        self.assertTrue(src["is_active"])
        paused = repo.update_source(
            src["id"], SourceUpdate(is_active=False), db_path=self.db_path
        )
        assert paused is not None
        self.assertFalse(paused["is_active"])
        self.assertTrue(repo.delete_source(src["id"], db_path=self.db_path))

        entries = repo.list_entries(limit=1, db_path=self.db_path)
        entry_id = entries[0]["id"]
        note = repo.create_note(
            NoteCreate(
                entry_id=entry_id,
                highlight_text="Variance is more expensive than average latency.",
                note_text="Key principle for reliability engineering.",
                timestamp_sec=120,
                tags=["reliability"],
            ),
            db_path=self.db_path,
        )
        assert note is not None
        filtered = repo.list_notes(query="reliability", db_path=self.db_path)
        self.assertEqual(len(filtered), 1)
        self.assertTrue(repo.delete_note(note["id"], db_path=self.db_path))

    def test_compile_daily_digest(self) -> None:
        digest = repo.compile_digest(
            DigestCompileRequest(digest_date="2026-12-08", region="india", max_entries=3),
            db_path=self.db_path,
        )
        self.assertEqual(len(digest["entries"]), 3)
        for item in digest["entries"]:
            self.assertEqual(item["region"], "india")


if __name__ == "__main__":
    unittest.main()
