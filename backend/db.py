"""SQLite database initialization, schema, and FTS5 search setup for Kosh."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "kosh.db"


def get_db_path() -> Path:
    """Return the active SQLite database path (configurable via KOSH_DB_PATH)."""
    env_path = os.environ.get("KOSH_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection with row factory and foreign keys."""
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and rolls back on error."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    accent_tone TEXT NOT NULL DEFAULT 'warm',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (
        source_type IN ('youtube_channel', 'podcast_rss', 'event_feed', 'keyword_watch', 'manual')
    ),
    url TEXT NOT NULL DEFAULT '',
    channel_id TEXT NOT NULL DEFAULT '',
    feed_url TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT 'india' CHECK (region IN ('india', 'global')),
    default_category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    keywords_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    last_synced_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    speaker TEXT NOT NULL DEFAULT '',
    organization TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    external_id TEXT UNIQUE,
    media_type TEXT NOT NULL DEFAULT 'podcast' CHECK (
        media_type IN ('podcast', 'speech', 'clip', 'lecture', 'interview')
    ),
    region TEXT NOT NULL DEFAULT 'india' CHECK (region IN ('india', 'global')),
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    published_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d', 'now')),
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    read_time_minutes INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'summarized' CHECK (
        status IN ('queued', 'transcribed', 'summarized', 'failed')
    ),
    tldr TEXT NOT NULL DEFAULT '',
    summary_markdown TEXT NOT NULL DEFAULT '',
    key_takeaways_json TEXT NOT NULL DEFAULT '[]',
    mental_models_json TEXT NOT NULL DEFAULT '[]',
    contrarian_takes_json TEXT NOT NULL DEFAULT '[]',
    notable_quotes_json TEXT NOT NULL DEFAULT '[]',
    chapters_json TEXT NOT NULL DEFAULT '[]',
    transcript_text TEXT NOT NULL DEFAULT '',
    transcript_segments_json TEXT NOT NULL DEFAULT '[]',
    tags_json TEXT NOT NULL DEFAULT '[]',
    is_read INTEGER NOT NULL DEFAULT 0,
    is_bookmarked INTEGER NOT NULL DEFAULT 0,
    is_featured_digest INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS notes_highlights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    highlight_text TEXT NOT NULL DEFAULT '',
    note_text TEXT NOT NULL DEFAULT '',
    timestamp_sec INTEGER,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS daily_digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_date TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    overview TEXT NOT NULL DEFAULT '',
    entry_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_entries_category ON entries(category_id);
CREATE INDEX IF NOT EXISTS idx_entries_region ON entries(region);
CREATE INDEX IF NOT EXISTS idx_entries_published ON entries(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_entries_bookmarked ON entries(is_bookmarked);
CREATE INDEX IF NOT EXISTS idx_notes_entry ON notes_highlights(entry_id);

CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
    title,
    speaker,
    organization,
    tldr,
    summary_markdown,
    key_takeaways_json,
    mental_models_json,
    transcript_text,
    tags_json,
    content='entries',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS entries_ai AFTER INSERT ON entries BEGIN
    INSERT INTO entries_fts(
        rowid, title, speaker, organization, tldr, summary_markdown,
        key_takeaways_json, mental_models_json, transcript_text, tags_json
    ) VALUES (
        new.id, new.title, new.speaker, new.organization, new.tldr, new.summary_markdown,
        new.key_takeaways_json, new.mental_models_json, new.transcript_text, new.tags_json
    );
END;

CREATE TRIGGER IF NOT EXISTS entries_ad AFTER DELETE ON entries BEGIN
    INSERT INTO entries_fts(
        entries_fts, rowid, title, speaker, organization, tldr, summary_markdown,
        key_takeaways_json, mental_models_json, transcript_text, tags_json
    ) VALUES (
        'delete', old.id, old.title, old.speaker, old.organization, old.tldr, old.summary_markdown,
        old.key_takeaways_json, old.mental_models_json, old.transcript_text, old.tags_json
    );
END;

CREATE TRIGGER IF NOT EXISTS entries_au AFTER UPDATE ON entries BEGIN
    INSERT INTO entries_fts(
        entries_fts, rowid, title, speaker, organization, tldr, summary_markdown,
        key_takeaways_json, mental_models_json, transcript_text, tags_json
    ) VALUES (
        'delete', old.id, old.title, old.speaker, old.organization, old.tldr, old.summary_markdown,
        old.key_takeaways_json, old.mental_models_json, old.transcript_text, old.tags_json
    );
    INSERT INTO entries_fts(
        rowid, title, speaker, organization, tldr, summary_markdown,
        key_takeaways_json, mental_models_json, transcript_text, tags_json
    ) VALUES (
        new.id, new.title, new.speaker, new.organization, new.tldr, new.summary_markdown,
        new.key_takeaways_json, new.mental_models_json, new.transcript_text, new.tags_json
    );
END;

CREATE TABLE IF NOT EXISTS channel_directory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT NOT NULL UNIQUE,
    platform TEXT NOT NULL CHECK (platform IN ('podcast_rss', 'youtube')),
    name TEXT NOT NULL,
    creator TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    feed_url TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL CHECK (region IN ('india', 'global')),
    category_slug TEXT NOT NULL DEFAULT 'foundations',
    sub_niche TEXT NOT NULL DEFAULT '',
    country_code TEXT NOT NULL DEFAULT '',
    artwork_url TEXT NOT NULL DEFAULT '',
    tier TEXT NOT NULL DEFAULT 'tier2_radar' CHECK (
        tier IN ('tier1_core', 'tier2_radar', 'tier3_directory')
    ),
    signal_score INTEGER NOT NULL DEFAULT 50,
    episode_count INTEGER NOT NULL DEFAULT 0,
    is_tracked INTEGER NOT NULL DEFAULT 1,
    last_scanned_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_channels_region ON channel_directory(region);
CREATE INDEX IF NOT EXISTS idx_channels_category ON channel_directory(category_slug);
CREATE INDEX IF NOT EXISTS idx_channels_tier ON channel_directory(tier, signal_score DESC);
CREATE INDEX IF NOT EXISTS idx_channels_feed ON channel_directory(feed_url);

CREATE VIRTUAL TABLE IF NOT EXISTS channels_fts USING fts5(
    name,
    creator,
    sub_niche,
    category_slug,
    content='channel_directory',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS channels_ai AFTER INSERT ON channel_directory BEGIN
    INSERT INTO channels_fts(rowid, name, creator, sub_niche, category_slug)
    VALUES (new.id, new.name, new.creator, new.sub_niche, new.category_slug);
END;

CREATE TRIGGER IF NOT EXISTS channels_ad AFTER DELETE ON channel_directory BEGIN
    INSERT INTO channels_fts(channels_fts, rowid, name, creator, sub_niche, category_slug)
    VALUES ('delete', old.id, old.name, old.creator, old.sub_niche, old.category_slug);
END;

CREATE TRIGGER IF NOT EXISTS channels_au AFTER UPDATE ON channel_directory BEGIN
    INSERT INTO channels_fts(channels_fts, rowid, name, creator, sub_niche, category_slug)
    VALUES ('delete', old.id, old.name, old.creator, old.sub_niche, old.category_slug);
    INSERT INTO channels_fts(rowid, name, creator, sub_niche, category_slug)
    VALUES (new.id, new.name, new.creator, new.sub_niche, new.category_slug);
END;

CREATE TABLE IF NOT EXISTS pattern_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date TEXT NOT NULL UNIQUE,
    headline TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    patterns_json TEXT NOT NULL DEFAULT '[]',
    model_used TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
"""


def init_db(db_path: Path | None = None) -> None:
    """Initialize all tables, indexes, FTS5 virtual table, and sync triggers."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
