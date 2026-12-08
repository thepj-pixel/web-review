"""SQLite repository layer for Kosh Knowledge Engine."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from backend.db import db_session
from backend.models import (
    DigestCompileRequest,
    EntryCreate,
    EntryUpdate,
    NoteCreate,
    NoteUpdate,
    SourceCreate,
    SourceUpdate,
    safe_json_loads,
)


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "entry"


def _estimate_read_minutes(
    tldr: str, summary_md: str, takeaways: list[str], models: list[str]
) -> int:
    combined = " ".join([tldr, summary_md, *takeaways, *models])
    words = len(combined.split())
    if words == 0:
        return 1
    return max(1, math.ceil(words / 210))


def _serialize_entry(row: sqlite3.Row, include_transcript: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": row["id"],
        "slug": row["slug"],
        "source_id": row["source_id"],
        "source_name": row["source_name"] if "source_name" in row.keys() else None,
        "title": row["title"],
        "speaker": row["speaker"],
        "organization": row["organization"],
        "url": row["url"],
        "external_id": row["external_id"],
        "media_type": row["media_type"],
        "region": row["region"],
        "category_id": row["category_id"],
        "category_slug": row["category_slug"] if "category_slug" in row.keys() else None,
        "category_name": row["category_name"] if "category_name" in row.keys() else None,
        "published_at": row["published_at"],
        "duration_seconds": row["duration_seconds"],
        "read_time_minutes": row["read_time_minutes"],
        "status": row["status"],
        "tldr": row["tldr"],
        "summary_markdown": row["summary_markdown"],
        "key_takeaways": safe_json_loads(row["key_takeaways_json"], []),
        "mental_models": safe_json_loads(row["mental_models_json"], []),
        "contrarian_takes": safe_json_loads(row["contrarian_takes_json"], []),
        "notable_quotes": safe_json_loads(row["notable_quotes_json"], []),
        "chapters": safe_json_loads(row["chapters_json"], []),
        "tags": safe_json_loads(row["tags_json"], []),
        "is_read": bool(row["is_read"]),
        "is_bookmarked": bool(row["is_bookmarked"]),
        "is_featured_digest": bool(row["is_featured_digest"]),
        "has_transcript": bool((row["transcript_text"] or "").strip()),
        "note_count": row["note_count"] if "note_count" in row.keys() else 0,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_transcript:
        data["transcript_text"] = row["transcript_text"]
        data["transcript_segments"] = safe_json_loads(row["transcript_segments_json"], [])
    if "match_snippet" in row.keys():
        data["match_snippet"] = row["match_snippet"]
    return data


def _serialize_source(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "source_type": row["source_type"],
        "url": row["url"],
        "channel_id": row["channel_id"],
        "feed_url": row["feed_url"],
        "region": row["region"],
        "default_category_id": row["default_category_id"],
        "category_slug": row["category_slug"] if "category_slug" in row.keys() else None,
        "category_name": row["category_name"] if "category_name" in row.keys() else None,
        "keywords": safe_json_loads(row["keywords_json"], []),
        "description": row["description"],
        "is_active": bool(row["is_active"]),
        "last_synced_at": row["last_synced_at"],
        "entry_count": row["entry_count"] if "entry_count" in row.keys() else 0,
        "created_at": row["created_at"],
    }


def _serialize_note(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "entry_id": row["entry_id"],
        "entry_title": row["entry_title"] if "entry_title" in row.keys() else None,
        "entry_speaker": row["entry_speaker"] if "entry_speaker" in row.keys() else None,
        "entry_region": row["entry_region"] if "entry_region" in row.keys() else None,
        "category_name": row["category_name"] if "category_name" in row.keys() else None,
        "highlight_text": row["highlight_text"],
        "note_text": row["note_text"],
        "timestamp_sec": row["timestamp_sec"],
        "tags": safe_json_loads(row["tags_json"], []),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


ENTRY_SELECT_BASE = """
SELECT
    e.*,
    c.slug AS category_slug,
    c.name AS category_name,
    s.name AS source_name,
    (SELECT COUNT(*) FROM notes_highlights n WHERE n.entry_id = e.id) AS note_count
FROM entries e
LEFT JOIN categories c ON e.category_id = c.id
LEFT JOIN sources s ON e.source_id = s.id
"""


def list_categories(db_path: Path | None = None) -> list[dict[str, Any]]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                c.id, c.slug, c.name, c.description, c.accent_tone, c.sort_order,
                COUNT(e.id) AS entry_count,
                SUM(CASE WHEN e.is_read = 0 THEN 1 ELSE 0 END) AS unread_count
            FROM categories c
            LEFT JOIN entries e ON e.category_id = c.id
            GROUP BY c.id
            ORDER BY c.sort_order ASC, c.name ASC
            """
        ).fetchall()
        return [
            {
                "id": r["id"],
                "slug": r["slug"],
                "name": r["name"],
                "description": r["description"],
                "accent_tone": r["accent_tone"],
                "entry_count": r["entry_count"] or 0,
                "unread_count": r["unread_count"] or 0,
            }
            for r in rows
        ]


def get_stats(db_path: Path | None = None) -> dict[str, Any]:
    with db_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_entries,
                SUM(CASE WHEN region = 'india' THEN 1 ELSE 0 END) AS india_entries,
                SUM(CASE WHEN region = 'global' THEN 1 ELSE 0 END) AS global_entries,
                SUM(CASE WHEN is_read = 0 THEN 1 ELSE 0 END) AS unread_entries,
                SUM(CASE WHEN is_bookmarked = 1 THEN 1 ELSE 0 END) AS bookmarked_entries,
                COALESCE(SUM(duration_seconds), 0) AS total_duration_seconds,
                COALESCE(SUM(read_time_minutes), 0) AS total_read_minutes
            FROM entries
            """
        ).fetchone()
        source_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_sources,
                SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_sources,
                SUM(CASE WHEN source_type = 'keyword_watch' AND is_active = 1 THEN 1 ELSE 0 END) AS active_keyword_watches
            FROM sources
            """
        ).fetchone()
        note_row = conn.execute("SELECT COUNT(*) AS total_notes FROM notes_highlights").fetchone()
        return {
            "total_entries": row["total_entries"] or 0,
            "india_entries": row["india_entries"] or 0,
            "global_entries": row["global_entries"] or 0,
            "unread_entries": row["unread_entries"] or 0,
            "bookmarked_entries": row["bookmarked_entries"] or 0,
            "total_duration_seconds": row["total_duration_seconds"] or 0,
            "total_read_minutes": row["total_read_minutes"] or 0,
            "total_sources": source_row["total_sources"] or 0,
            "active_sources": source_row["active_sources"] or 0,
            "active_keyword_watches": source_row["active_keyword_watches"] or 0,
            "total_notes": note_row["total_notes"] or 0,
        }


def list_entries(
    *,
    region: str | None = None,
    category: str | None = None,
    media_type: str | None = None,
    status: str | None = None,
    source_id: int | None = None,
    bookmarked: bool | None = None,
    unread: bool | None = None,
    tag: str | None = None,
    sort: str = "newest",
    limit: int = 50,
    offset: int = 0,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if region and region in ("india", "global"):
        clauses.append("e.region = ?")
        params.append(region)
    if category and category != "all":
        clauses.append("c.slug = ?")
        params.append(category)
    if media_type and media_type != "all":
        clauses.append("e.media_type = ?")
        params.append(media_type)
    if status and status != "all":
        clauses.append("e.status = ?")
        params.append(status)
    if source_id is not None:
        clauses.append("e.source_id = ?")
        params.append(source_id)
    if bookmarked is True:
        clauses.append("e.is_bookmarked = 1")
    if unread is True:
        clauses.append("e.is_read = 0")
    if tag:
        clauses.append("LOWER(e.tags_json) LIKE ?")
        params.append(f'%"{tag.lower()}"%')

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "newest": "e.published_at DESC, e.id DESC",
        "oldest": "e.published_at ASC, e.id ASC",
        "shortest": "e.read_time_minutes ASC, e.published_at DESC",
        "longest": "e.duration_seconds DESC, e.published_at DESC",
    }
    order_sql = order_map.get(sort, order_map["newest"])
    query = f"{ENTRY_SELECT_BASE} {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with db_session(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [_serialize_entry(r, include_transcript=False) for r in rows]


def _build_fts_query(raw_query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_]+", raw_query.strip())
    if not tokens:
        return ""
    return " AND ".join(f'"{t}"*' for t in tokens[:8])


def search_entries(
    query: str,
    *,
    region: str | None = None,
    category: str | None = None,
    limit: int = 30,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    fts_expr = _build_fts_query(query)
    if not fts_expr:
        return list_entries(region=region, category=category, limit=limit, db_path=db_path)

    clauses = ["entries_fts MATCH ?"]
    params: list[Any] = [fts_expr]
    if region and region in ("india", "global"):
        clauses.append("e.region = ?")
        params.append(region)
    if category and category != "all":
        clauses.append("c.slug = ?")
        params.append(category)

    sql = f"""
    SELECT
        e.*,
        c.slug AS category_slug,
        c.name AS category_name,
        s.name AS source_name,
        (SELECT COUNT(*) FROM notes_highlights n WHERE n.entry_id = e.id) AS note_count,
        snippet(entries_fts, -1, '<mark>', '</mark>', ' … ', 20) AS match_snippet,
        bm25(entries_fts, 6.0, 3.0, 2.0, 4.0, 3.0, 2.5, 2.5, 1.0, 2.0) AS rank_score
    FROM entries_fts
    JOIN entries e ON e.id = entries_fts.rowid
    LEFT JOIN categories c ON e.category_id = c.id
    LEFT JOIN sources s ON e.source_id = s.id
    WHERE {' AND '.join(clauses)}
    ORDER BY rank_score ASC, e.published_at DESC
    LIMIT ?
    """
    params.append(limit)
    with db_session(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [_serialize_entry(r, include_transcript=False) for r in rows]


def get_entry(entry_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with db_session(db_path) as conn:
        row = conn.execute(f"{ENTRY_SELECT_BASE} WHERE e.id = ?", (entry_id,)).fetchone()
        if not row:
            return None
        entry = _serialize_entry(row, include_transcript=True)
        notes = conn.execute(
            """
            SELECT n.*, e.title AS entry_title, e.speaker AS entry_speaker,
                   e.region AS entry_region, c.name AS category_name
            FROM notes_highlights n
            JOIN entries e ON e.id = n.entry_id
            LEFT JOIN categories c ON c.id = e.category_id
            WHERE n.entry_id = ?
            ORDER BY n.created_at DESC
            """,
            (entry_id,),
        ).fetchall()
        entry["notes"] = [_serialize_note(n) for n in notes]
        return entry


def _resolve_category_id(conn: sqlite3.Connection, slug: str | None) -> int | None:
    if not slug:
        return None
    row = conn.execute("SELECT id FROM categories WHERE slug = ?", (slug,)).fetchone()
    return row["id"] if row else None


def _ensure_unique_slug(conn: sqlite3.Connection, base_slug: str) -> str:
    candidate = base_slug
    idx = 2
    while conn.execute("SELECT 1 FROM entries WHERE slug = ?", (candidate,)).fetchone():
        candidate = f"{base_slug}-{idx}"
        idx += 1
    return candidate


def create_entry(payload: EntryCreate, db_path: Path | None = None) -> dict[str, Any]:
    with db_session(db_path) as conn:
        cat_id = _resolve_category_id(conn, payload.category_slug)
        slug = _ensure_unique_slug(conn, _slugify(payload.title))
        published = payload.published_at or date.today().isoformat()

        # Infer realistic status when user submits raw URL vs full brief
        status = payload.status
        if not status:
            if payload.tldr.strip() or payload.summary_markdown.strip() or payload.key_takeaways:
                status = "summarized"
            elif payload.transcript_text.strip():
                status = "transcribed"
            else:
                status = "queued"

        read_mins = _estimate_read_minutes(
            payload.tldr,
            payload.summary_markdown,
            payload.key_takeaways,
            payload.mental_models,
        )

        # Build plain transcript from segments if only segments were provided
        transcript_text = payload.transcript_text.strip()
        if not transcript_text and payload.transcript_segments:
            transcript_text = "\n".join(seg.text for seg in payload.transcript_segments)

        cur = conn.execute(
            """
            INSERT INTO entries (
                slug, source_id, title, speaker, organization, url,
                media_type, region, category_id, published_at, duration_seconds,
                read_time_minutes, status, tldr, summary_markdown,
                key_takeaways_json, mental_models_json, contrarian_takes_json,
                notable_quotes_json, chapters_json, transcript_text,
                transcript_segments_json, tags_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                payload.source_id,
                payload.title.strip(),
                payload.speaker.strip(),
                payload.organization.strip(),
                payload.url.strip(),
                payload.media_type,
                payload.region,
                cat_id,
                published,
                payload.duration_seconds,
                read_mins,
                status,
                payload.tldr.strip(),
                payload.summary_markdown.strip(),
                json.dumps(payload.key_takeaways),
                json.dumps(payload.mental_models),
                json.dumps(payload.contrarian_takes),
                json.dumps([q.model_dump() for q in payload.notable_quotes]),
                json.dumps([c.model_dump() for c in payload.chapters]),
                transcript_text,
                json.dumps([s.model_dump() for s in payload.transcript_segments]),
                json.dumps([t.strip().lower() for t in payload.tags if t.strip()]),
            ),
        )
        new_id = cur.lastrowid
    entry = get_entry(int(new_id), db_path=db_path)
    assert entry is not None
    return entry


def update_entry(
    entry_id: int, payload: EntryUpdate, db_path: Path | None = None
) -> dict[str, Any] | None:
    with db_session(db_path) as conn:
        existing = conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if not existing:
            return None

        updates: dict[str, Any] = {}
        data = payload.model_dump(exclude_unset=True)

        if "category_slug" in data:
            updates["category_id"] = _resolve_category_id(conn, data.pop("category_slug"))

        json_fields = {
            "key_takeaways": "key_takeaways_json",
            "mental_models": "mental_models_json",
            "contrarian_takes": "contrarian_takes_json",
            "tags": "tags_json",
        }
        for key, col in json_fields.items():
            if key in data:
                val = data.pop(key)
                if key == "tags" and val is not None:
                    val = [t.strip().lower() for t in val if t.strip()]
                updates[col] = json.dumps(val or [])

        for bool_field in ("is_read", "is_bookmarked", "is_featured_digest"):
            if bool_field in data:
                updates[bool_field] = 1 if data.pop(bool_field) else 0

        for direct_field in (
            "title",
            "speaker",
            "organization",
            "url",
            "media_type",
            "region",
            "tldr",
            "summary_markdown",
            "transcript_text",
            "status",
        ):
            if direct_field in data and data[direct_field] is not None:
                updates[direct_field] = data[direct_field]

        if not updates:
            return get_entry(entry_id, db_path=db_path)

        # Recompute read time if summary fields changed
        if any(
            k in updates
            for k in ("tldr", "summary_markdown", "key_takeaways_json", "mental_models_json")
        ):
            tldr_val = updates.get("tldr", existing["tldr"])
            md_val = updates.get("summary_markdown", existing["summary_markdown"])
            tk_val = safe_json_loads(
                updates.get("key_takeaways_json", existing["key_takeaways_json"]), []
            )
            mm_val = safe_json_loads(
                updates.get("mental_models_json", existing["mental_models_json"]), []
            )
            updates["read_time_minutes"] = _estimate_read_minutes(
                tldr_val, md_val, tk_val, mm_val
            )

        updates["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        conn.execute(
            f"UPDATE entries SET {set_clause} WHERE id = ?",
            [*updates.values(), entry_id],
        )
    return get_entry(entry_id, db_path=db_path)


def delete_entry(entry_id: int, db_path: Path | None = None) -> bool:
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
        return cur.rowcount > 0


# ---------- Sources ----------


def list_sources(
    *,
    source_type: str | None = None,
    region: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if source_type and source_type != "all":
        clauses.append("s.source_type = ?")
        params.append(source_type)
    if region and region in ("india", "global"):
        clauses.append("s.region = ?")
        params.append(region)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
    SELECT
        s.*,
        c.slug AS category_slug,
        c.name AS category_name,
        (SELECT COUNT(*) FROM entries e WHERE e.source_id = s.id) AS entry_count
    FROM sources s
    LEFT JOIN categories c ON s.default_category_id = c.id
    {where_sql}
    ORDER BY s.is_active DESC, s.source_type ASC, s.name ASC
    """
    with db_session(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [_serialize_source(r) for r in rows]


def create_source(payload: SourceCreate, db_path: Path | None = None) -> dict[str, Any]:
    with db_session(db_path) as conn:
        cat_id = _resolve_category_id(conn, payload.category_slug)
        cur = conn.execute(
            """
            INSERT INTO sources (
                name, source_type, url, channel_id, feed_url, region,
                default_category_id, keywords_json, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.source_type,
                payload.url.strip(),
                payload.channel_id.strip(),
                payload.feed_url.strip(),
                payload.region,
                cat_id,
                json.dumps([k.strip() for k in payload.keywords if k.strip()]),
                payload.description.strip(),
            ),
        )
        new_id = cur.lastrowid
        row = conn.execute(
            """
            SELECT s.*, c.slug AS category_slug, c.name AS category_name,
                   0 AS entry_count
            FROM sources s
            LEFT JOIN categories c ON s.default_category_id = c.id
            WHERE s.id = ?
            """,
            (new_id,),
        ).fetchone()
        assert row is not None
        return _serialize_source(row)


def update_source(
    source_id: int, payload: SourceUpdate, db_path: Path | None = None
) -> dict[str, Any] | None:
    with db_session(db_path) as conn:
        existing = conn.execute("SELECT id FROM sources WHERE id = ?", (source_id,)).fetchone()
        if not existing:
            return None
        data = payload.model_dump(exclude_unset=True)
        updates: dict[str, Any] = {}
        if "category_slug" in data:
            updates["default_category_id"] = _resolve_category_id(
                conn, data.pop("category_slug")
            )
        if "keywords" in data:
            updates["keywords_json"] = json.dumps(
                [k.strip() for k in (data.pop("keywords") or []) if k.strip()]
            )
        if "is_active" in data:
            updates["is_active"] = 1 if data.pop("is_active") else 0
        for field in ("name", "url", "feed_url", "region", "description"):
            if field in data and data[field] is not None:
                updates[field] = data[field]
        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(
                f"UPDATE sources SET {set_clause} WHERE id = ?",
                [*updates.values(), source_id],
            )
        row = conn.execute(
            """
            SELECT s.*, c.slug AS category_slug, c.name AS category_name,
                   (SELECT COUNT(*) FROM entries e WHERE e.source_id = s.id) AS entry_count
            FROM sources s
            LEFT JOIN categories c ON s.default_category_id = c.id
            WHERE s.id = ?
            """,
            (source_id,),
        ).fetchone()
        return _serialize_source(row) if row else None


def delete_source(source_id: int, db_path: Path | None = None) -> bool:
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        return cur.rowcount > 0


# ---------- Notes & Highlights ----------


def list_notes(
    *, entry_id: int | None = None, query: str | None = None, db_path: Path | None = None
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if entry_id is not None:
        clauses.append("n.entry_id = ?")
        params.append(entry_id)
    if query and query.strip():
        like = f"%{query.strip().lower()}%"
        clauses.append(
            "(LOWER(n.highlight_text) LIKE ? OR LOWER(n.note_text) LIKE ? OR LOWER(e.title) LIKE ? OR LOWER(n.tags_json) LIKE ?)"
        )
        params.extend([like, like, like, like])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
    SELECT
        n.*,
        e.title AS entry_title,
        e.speaker AS entry_speaker,
        e.region AS entry_region,
        c.name AS category_name
    FROM notes_highlights n
    JOIN entries e ON e.id = n.entry_id
    LEFT JOIN categories c ON c.id = e.category_id
    {where_sql}
    ORDER BY n.created_at DESC, n.id DESC
    """
    with db_session(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [_serialize_note(r) for r in rows]


def create_note(payload: NoteCreate, db_path: Path | None = None) -> dict[str, Any] | None:
    if not payload.highlight_text.strip() and not payload.note_text.strip():
        return None
    with db_session(db_path) as conn:
        exists = conn.execute(
            "SELECT id FROM entries WHERE id = ?", (payload.entry_id,)
        ).fetchone()
        if not exists:
            return None
        cur = conn.execute(
            """
            INSERT INTO notes_highlights (entry_id, highlight_text, note_text, timestamp_sec, tags_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payload.entry_id,
                payload.highlight_text.strip(),
                payload.note_text.strip(),
                payload.timestamp_sec,
                json.dumps([t.strip().lower() for t in payload.tags if t.strip()]),
            ),
        )
        new_id = cur.lastrowid
        row = conn.execute(
            """
            SELECT n.*, e.title AS entry_title, e.speaker AS entry_speaker,
                   e.region AS entry_region, c.name AS category_name
            FROM notes_highlights n
            JOIN entries e ON e.id = n.entry_id
            LEFT JOIN categories c ON c.id = e.category_id
            WHERE n.id = ?
            """,
            (new_id,),
        ).fetchone()
        return _serialize_note(row) if row else None


def update_note(
    note_id: int, payload: NoteUpdate, db_path: Path | None = None
) -> dict[str, Any] | None:
    with db_session(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM notes_highlights WHERE id = ?", (note_id,)
        ).fetchone()
        if not existing:
            return None
        data = payload.model_dump(exclude_unset=True)
        updates: dict[str, Any] = {}
        for field in ("highlight_text", "note_text", "timestamp_sec"):
            if field in data:
                updates[field] = data[field]
        if "tags" in data:
            updates["tags_json"] = json.dumps(
                [t.strip().lower() for t in (data["tags"] or []) if t.strip()]
            )
        if updates:
            updates["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(
                f"UPDATE notes_highlights SET {set_clause} WHERE id = ?",
                [*updates.values(), note_id],
            )
        row = conn.execute(
            """
            SELECT n.*, e.title AS entry_title, e.speaker AS entry_speaker,
                   e.region AS entry_region, c.name AS category_name
            FROM notes_highlights n
            JOIN entries e ON e.id = n.entry_id
            LEFT JOIN categories c ON c.id = e.category_id
            WHERE n.id = ?
            """,
            (note_id,),
        ).fetchone()
        return _serialize_note(row) if row else None


def delete_note(note_id: int, db_path: Path | None = None) -> bool:
    with db_session(db_path) as conn:
        cur = conn.execute("DELETE FROM notes_highlights WHERE id = ?", (note_id,))
        return cur.rowcount > 0


# ---------- Daily Digest ----------


def get_latest_digest(db_path: Path | None = None) -> dict[str, Any] | None:
    with db_session(db_path) as conn:
        digest = conn.execute(
            "SELECT * FROM daily_digests ORDER BY digest_date DESC, id DESC LIMIT 1"
        ).fetchone()
        if not digest:
            return None
        entry_ids = safe_json_loads(digest["entry_ids_json"], [])
        entries: list[dict[str, Any]] = []
        if entry_ids:
            placeholders = ",".join("?" for _ in entry_ids)
            rows = conn.execute(
                f"{ENTRY_SELECT_BASE} WHERE e.id IN ({placeholders})",
                entry_ids,
            ).fetchall()
            row_map = {r["id"]: _serialize_entry(r) for r in rows}
            entries = [row_map[eid] for eid in entry_ids if eid in row_map]
        total_duration = sum(e["duration_seconds"] for e in entries)
        total_read = sum(e["read_time_minutes"] for e in entries)
        return {
            "id": digest["id"],
            "digest_date": digest["digest_date"],
            "title": digest["title"],
            "overview": digest["overview"],
            "entries": entries,
            "total_duration_seconds": total_duration,
            "total_read_minutes": total_read,
            "created_at": digest["created_at"],
        }


def compile_digest(
    payload: DigestCompileRequest, db_path: Path | None = None
) -> dict[str, Any]:
    digest_date = payload.digest_date or date.today().isoformat()
    with db_session(db_path) as conn:
        clauses = ["e.status = 'summarized'"]
        params: list[Any] = []
        if payload.region in ("india", "global"):
            clauses.append("e.region = ?")
            params.append(payload.region)
        rows = conn.execute(
            f"""
            SELECT e.id, e.title, e.region, c.name AS category_name, e.duration_seconds
            FROM entries e
            LEFT JOIN categories c ON c.id = e.category_id
            WHERE {' AND '.join(clauses)}
            ORDER BY e.is_featured_digest DESC, e.is_read ASC, e.published_at DESC, e.id DESC
            LIMIT ?
            """,
            [*params, payload.max_entries],
        ).fetchall()
        entry_ids = [r["id"] for r in rows]
        india_count = sum(1 for r in rows if r["region"] == "india")
        global_count = len(rows) - india_count
        total_hours = round(sum(r["duration_seconds"] for r in rows) / 3600, 1)
        categories_covered = sorted({r["category_name"] for r in rows if r["category_name"]})
        title = payload.title or f"Morning Knowledge Brief — {digest_date}"
        overview = (
            f"Distilled {total_hours} hours across {len(rows)} talks "
            f"({india_count} India-focused, {global_count} Global) covering "
            f"{', '.join(categories_covered[:4]) or 'core domains'}."
        )
        conn.execute(
            """
            INSERT INTO daily_digests (digest_date, title, overview, entry_ids_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(digest_date) DO UPDATE SET
                title = excluded.title,
                overview = excluded.overview,
                entry_ids_json = excluded.entry_ids_json
            """,
            (digest_date, title, overview, json.dumps(entry_ids)),
        )
    result = get_latest_digest(db_path=db_path)
    assert result is not None
    return result
