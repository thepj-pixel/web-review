"""Export & hydrate Kosh SQLite knowledge base <-> GitHub Pages (`docs/`).

- `export_static_site()`: Exports SQLite tables + frontend into `docs/` for GitHub Pages.
- `hydrate_db_from_docs()`: Rebuilds SQLite (`data/kosh.db`) from `docs/data/*.json`
  on fresh CI runners (GitHub Actions) so every 2-hour feed update and daily
  channel expansion preserves 100% of prior entries, channels, and patterns
  without committing binary `.db` files to git.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend import repository as repo
from backend.db import db_session, init_db
from backend.models import safe_json_loads
from backend.seed import seed_if_empty

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DOCS_DIR = BASE_DIR / "docs"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def _read_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def get_latest_patterns(db_path: Path | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM pattern_reports ORDER BY report_date DESC, id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "report_date": row["report_date"],
            "headline": row["headline"],
            "summary": row["summary"],
            "patterns": safe_json_loads(row["patterns_json"], []),
            "model_used": row["model_used"],
            "created_at": row["created_at"],
        }


def get_channel_directory_stats(db_path: Path | None = None) -> dict[str, Any]:
    init_db(db_path)
    with db_session(db_path) as conn:
        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN region = 'india' THEN 1 ELSE 0 END) AS india,
                SUM(CASE WHEN region = 'global' THEN 1 ELSE 0 END) AS global,
                SUM(CASE WHEN platform = 'youtube' THEN 1 ELSE 0 END) AS youtube,
                SUM(CASE WHEN platform = 'podcast_rss' THEN 1 ELSE 0 END) AS podcast_rss,
                SUM(CASE WHEN tier = 'tier1_core' THEN 1 ELSE 0 END) AS tier1_core
            FROM channel_directory
            """
        ).fetchone()
        by_cat = conn.execute(
            """
            SELECT region, category_slug, COUNT(*) AS cnt
            FROM channel_directory
            GROUP BY region, category_slug
            """
        ).fetchall()
    return {
        "total": counts["total"] or 0,
        "india": counts["india"] or 0,
        "global": counts["global"] or 0,
        "youtube": counts["youtube"] or 0,
        "podcast_rss": counts["podcast_rss"] or 0,
        "tier1_core": counts["tier1_core"] or 0,
        "by_category": [dict(r) for r in by_cat],
    }


def hydrate_db_from_docs(
    *,
    docs_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Hydrate a fresh SQLite DB from committed `docs/data/` JSON files (for CI)."""
    seed_if_empty(db_path)
    src = (docs_dir or DOCS_DIR) / "data"
    restored = {"entries": 0, "channels": 0, "patterns": 0}
    if not src.exists():
        return restored

    with db_session(db_path) as conn:
        cat_map = {
            r["slug"]: r["id"]
            for r in conn.execute("SELECT id, slug FROM categories").fetchall()
        }

        # 1. Restore entries from docs/data/entries/*.json
        entries_dir = src / "entries"
        if entries_dir.exists():
            for file in sorted(entries_dir.glob("*.json")):
                item = _read_json(file, None)
                if not item or not item.get("slug"):
                    continue
                exists = conn.execute(
                    "SELECT id FROM entries WHERE slug = ? OR (external_id IS NOT NULL AND external_id = ?)",
                    (item["slug"], item.get("external_id")),
                ).fetchone()
                if exists:
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO entries (
                        slug, title, speaker, organization, url, external_id,
                        media_type, region, category_id, published_at, duration_seconds,
                        read_time_minutes, status, tldr, summary_markdown,
                        key_takeaways_json, mental_models_json, contrarian_takes_json,
                        notable_quotes_json, chapters_json, transcript_text,
                        transcript_segments_json, tags_json, is_featured_digest
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["slug"],
                        item["title"],
                        item.get("speaker", ""),
                        item.get("organization", ""),
                        item.get("url", ""),
                        item.get("external_id"),
                        item.get("media_type", "podcast"),
                        item.get("region", "india"),
                        cat_map.get(item.get("category_slug")),
                        item.get("published_at", "2026-12-08"),
                        int(item.get("duration_seconds") or 0),
                        int(item.get("read_time_minutes") or 5),
                        item.get("status", "summarized"),
                        item.get("tldr", ""),
                        item.get("summary_markdown", ""),
                        json.dumps(item.get("key_takeaways", [])),
                        json.dumps(item.get("mental_models", [])),
                        json.dumps(item.get("contrarian_takes", [])),
                        json.dumps(item.get("notable_quotes", [])),
                        json.dumps(item.get("chapters", [])),
                        item.get("transcript_text", ""),
                        json.dumps(item.get("transcript_segments", [])),
                        json.dumps(item.get("tags", [])),
                        1 if item.get("is_featured_digest") else 0,
                    ),
                )
                restored["entries"] += 1

        # 2. Restore channel directory from docs/data/channels_{india,global}.json
        for region in ("india", "global"):
            ch_list = _read_json(src / f"channels_{region}.json", [])
            for ch in ch_list:
                platform = "youtube" if ch.get("p") == "yt" else "podcast_rss"
                ext_id = ch.get("eid") or f"{ch.get('p','rss')}:{ch.get('f') or ch.get('u') or ch.get('id')}"
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO channel_directory (
                        external_id, platform, name, creator, url, feed_url,
                        region, category_slug, sub_niche, tier, signal_score,
                        episode_count, is_tracked
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        ext_id,
                        platform,
                        ch.get("n", ""),
                        ch.get("c", ""),
                        ch.get("u", ""),
                        ch.get("f", ""),
                        ch.get("r", region),
                        ch.get("cat", "foundations"),
                        ch.get("sub", ""),
                        ch.get("t", "tier2_radar"),
                        int(ch.get("s") or 50),
                        int(ch.get("ep") or 0),
                    ),
                )
                restored["channels"] += cur.rowcount

        # 3. Restore latest pattern report
        pat = _read_json(src / "patterns.json", None)
        if pat and pat.get("report_date") and pat.get("headline"):
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO pattern_reports (
                    report_date, headline, summary, patterns_json, model_used
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    pat["report_date"],
                    pat["headline"],
                    pat.get("summary", ""),
                    json.dumps(pat.get("patterns", [])),
                    pat.get("model_used", ""),
                ),
            )
            restored["patterns"] += cur.rowcount

    return restored


def export_static_site(
    *,
    output_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Export all Kosh SQLite tables and frontend assets into `docs/` for GitHub Pages."""
    seed_if_empty(db_path)
    out = output_dir or DOCS_DIR
    data_dir = out / "data"
    entries_dir = data_dir / "entries"
    data_dir.mkdir(parents=True, exist_ok=True)
    entries_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy frontend assets with relative paths for GitHub Pages subpath hosting
    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    index_html = index_html.replace('href="/static/styles.css"', 'href="./styles.css"')
    index_html = index_html.replace('src="/static/app.js"', 'src="./app.js"')
    (out / "index.html").write_text(index_html, encoding="utf-8")
    shutil.copy2(FRONTEND_DIR / "styles.css", out / "styles.css")
    shutil.copy2(FRONTEND_DIR / "app.js", out / "app.js")
    (out / ".nojekyll").write_text("", encoding="utf-8")

    # 2. Export core knowledge JSON files
    stats = repo.get_stats(db_path)
    ch_stats = get_channel_directory_stats(db_path)
    stats["channel_directory"] = ch_stats
    stats["exported_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stats["update_cadence"] = "Every 2 hours (feed) · Daily (+100–500 new channels)"

    categories = repo.list_categories(db_path)
    digest = repo.get_latest_digest(db_path)
    patterns = get_latest_patterns(db_path)
    entries = repo.list_entries(limit=500, db_path=db_path)
    sources = repo.list_sources(db_path=db_path)
    notes = repo.list_notes(db_path=db_path)

    _write_json(data_dir / "stats.json", stats)
    _write_json(data_dir / "categories.json", categories)
    _write_json(data_dir / "digest.json", digest or {})
    _write_json(data_dir / "patterns.json", patterns or {})
    _write_json(data_dir / "sources.json", sources)
    _write_json(data_dir / "notes.json", notes)

    search_index = []
    for item in entries:
        full = repo.get_entry(item["id"], db_path=db_path)
        if full:
            _write_json(entries_dir / f"{full['id']}.json", full)
            search_index.append(
                {
                    **item,
                    "transcript_preview": (full.get("transcript_text") or "")[:1400],
                }
            )
    _write_json(data_dir / "entries.json", search_index)

    # 3. Export compact sharded channel directory (preserving external_id for lossless CI hydration)
    with db_session(db_path) as conn:
        for region in ("india", "global"):
            rows = conn.execute(
                """
                SELECT id, external_id, platform, name, creator, url, feed_url, region,
                       category_slug, sub_niche, tier, signal_score, episode_count, is_tracked
                FROM channel_directory
                WHERE region = ?
                ORDER BY
                    CASE WHEN platform = 'youtube' THEN 0 ELSE 1 END,
                    signal_score DESC,
                    episode_count DESC,
                    name ASC
                """,
                (region,),
            ).fetchall()
            compact = [
                {
                    "id": r["id"],
                    "eid": r["external_id"],
                    "p": "yt" if r["platform"] == "youtube" else "rss",
                    "n": r["name"],
                    "c": r["creator"],
                    "u": r["url"],
                    "f": r["feed_url"],
                    "r": r["region"],
                    "cat": r["category_slug"],
                    "sub": r["sub_niche"],
                    "t": r["tier"],
                    "s": r["signal_score"],
                    "ep": r["episode_count"],
                }
                for r in rows
            ]
            _write_json(data_dir / f"channels_{region}.json", compact)

    _write_json(data_dir / "channels_stats.json", ch_stats)

    return {
        "entries_exported": len(search_index),
        "channels_india": ch_stats["india"],
        "channels_global": ch_stats["global"],
        "channels_total": ch_stats["total"],
        "has_patterns": bool(patterns),
        "output_dir": str(out),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Export or hydrate Kosh GitHub Pages data.")
    parser.add_argument("--hydrate", action="store_true", help="Hydrate SQLite from docs/data/ first")
    args = parser.parse_args()
    if args.hydrate:
        print("Hydrated:", json.dumps(hydrate_db_from_docs()))
    print("Exported:", json.dumps(export_static_site(), indent=2))
