"""Daily Intrigue Filter, Real Transcript Fetcher, Flagship Summarizer & Pattern Engine.

Philosophy:
- Track thousands of India & Global channels in `channel_directory`,
  but DO NOT summarize every video.
- Scan recent feed items -> score intrigue & depth with flagship open models
  (NVIDIA Nemotron 3 Ultra 550B) -> pull real transcripts ONLY for standout talks
  -> generate deep-dive briefs -> synthesize cross-talk patterns.
"""

from __future__ import annotations

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import feedparser

from backend import llm_router, repository as repo
from backend.db import db_session, init_db
from backend.models import DigestCompileRequest, EntryCreate, TranscriptSegment


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_yt_video_id(url: str) -> str | None:
    patterns = [
        r"(?:v=|/v/|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, url or "")
        if m:
            return m.group(1)
    return None


def _parse_duration(entry: Any) -> int:
    raw = entry.get("itunes_duration") or ""
    if not raw:
        return 0
    if str(raw).isdigit():
        return int(raw)
    parts = [int(p) for p in re.findall(r"\d+", str(raw))]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] if parts else 0


def fetch_youtube_transcript(video_id: str) -> tuple[str, list[dict[str, Any]]]:
    """Fetch free YouTube captions (English or Hindi) using youtube-transcript-api."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=["en", "en-IN", "en-US", "hi"])
        raw_snippets = list(fetched)
        segments: list[dict[str, Any]] = []
        # Group short caption lines into readable ~40-second paragraphs
        buf_text: list[str] = []
        buf_start = 0
        buf_dur = 0
        for item in raw_snippets:
            text = (getattr(item, "text", None) or item.get("text", "")).strip()
            start = int(getattr(item, "start", None) or item.get("start", 0))
            dur = int(getattr(item, "duration", None) or item.get("duration", 0))
            if not text or text.startswith("["):
                continue
            if not buf_text:
                buf_start = start
            buf_text.append(text)
            buf_dur += max(1, dur)
            if buf_dur >= 40 or len(" ".join(buf_text)) >= 380:
                segments.append(
                    {
                        "start": buf_start,
                        "duration": buf_dur,
                        "text": " ".join(buf_text),
                    }
                )
                buf_text = []
                buf_dur = 0
        if buf_text:
            segments.append(
                {"start": buf_start, "duration": buf_dur, "text": " ".join(buf_text)}
            )
        full_text = "\n\n".join(s["text"] for s in segments)
        return full_text, segments
    except Exception:
        return "", []


def _scan_single_channel(ch: dict[str, Any], per_feed: int = 3) -> list[dict[str, Any]]:
    import urllib.request

    feed_url = ch.get("feed_url") or ""
    if not feed_url:
        return []
    try:
        req = urllib.request.Request(
            feed_url,
            headers={"User-Agent": "KoshKnowledgeEngine/0.2"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw_xml = resp.read(1_500_000)
        parsed = feedparser.parse(raw_xml)
        out: list[dict[str, Any]] = []
        for item in (parsed.entries or [])[:per_feed]:
            title = _strip_html(item.get("title") or "")
            link = (item.get("link") or "").strip()
            if not title or not link:
                continue
            if "/shorts/" in link.lower() or "#shorts" in title.lower():
                continue
            yt_id = item.get("yt_videoid") or _extract_yt_video_id(link)
            ext_id = f"yt:{yt_id}" if yt_id else f"rss:{item.get('id') or link}"
            summary_raw = item.get("summary") or item.get("description") or ""
            summary_clean = _strip_html(summary_raw)[:1400]
            duration = _parse_duration(item)
            published_struct = item.get("published_parsed") or item.get("updated_parsed")
            if published_struct:
                pub_date = time.strftime("%Y-%m-%d", published_struct)
            else:
                pub_date = date.today().isoformat()
            out.append(
                {
                    "external_id": ext_id,
                    "yt_video_id": yt_id,
                    "title": title,
                    "url": link,
                    "speaker": ch.get("creator") or ch.get("name") or "",
                    "organization": ch.get("name") or "",
                    "region": ch.get("region") or "india",
                    "category_slug": ch.get("category_slug") or "foundations",
                    "media_type": "speech" if "davos" in (ch.get("name") or "").lower() or "orf" in (ch.get("name") or "").lower() else "podcast",
                    "published_at": pub_date,
                    "duration_seconds": duration or (2400 if ch.get("platform") == "podcast_rss" else 1800),
                    "description": summary_clean,
                    "channel_id": ch["id"],
                }
            )
        return out
    except Exception:
        return []


def collect_fresh_candidates(
    *,
    max_feeds: int = 24,
    india_ratio: float = 0.6,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Scan top Tier-1 India & Global feeds and return unseen candidate episodes."""
    init_db(db_path)
    india_n = max(1, int(max_feeds * india_ratio))
    global_n = max(1, max_feeds - india_n)

    with db_session(db_path) as conn:
        existing_ext = {
            r[0]
            for r in conn.execute(
                "SELECT external_id FROM entries WHERE external_id IS NOT NULL"
            ).fetchall()
        }
        existing_urls = {
            r[0] for r in conn.execute("SELECT url FROM entries WHERE url != ''").fetchall()
        }
        india_channels = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM channel_directory
                WHERE region = 'india' AND is_tracked = 1 AND feed_url != ''
                ORDER BY
                    CASE WHEN platform = 'youtube' THEN 0 ELSE 1 END,
                    signal_score DESC,
                    COALESCE(last_scanned_at, '1970-01-01') ASC
                LIMIT ?
                """,
                (india_n,),
            ).fetchall()
        ]
        global_channels = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM channel_directory
                WHERE region = 'global' AND is_tracked = 1 AND feed_url != ''
                ORDER BY
                    CASE WHEN platform = 'youtube' THEN 0 ELSE 1 END,
                    signal_score DESC,
                    COALESCE(last_scanned_at, '1970-01-01') ASC
                LIMIT ?
                """,
                (global_n,),
            ).fetchall()
        ]

    channels = india_channels + global_channels
    candidates: list[dict[str, Any]] = []
    seen_ext: set[str] = set(existing_ext)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_scan_single_channel, ch, 3) for ch in channels]
        for fut in as_completed(futs):
            for item in fut.result() or []:
                if item["external_id"] in seen_ext or item["url"] in existing_urls:
                    continue
                seen_ext.add(item["external_id"])
                candidates.append(item)

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db_session(db_path) as conn:
        for ch in channels:
            conn.execute(
                "UPDATE channel_directory SET last_scanned_at = ? WHERE id = ?",
                (now_iso, ch["id"]),
            )

    candidates.sort(key=lambda c: c["published_at"], reverse=True)
    return candidates


def rank_intriguing_candidates(
    candidates: list[dict[str, Any]],
    *,
    top_k: int = 5,
    preferred_provider: str | None = None,
) -> list[dict[str, Any]]:
    """Use flagship open LLM to pick ONLY the most intriguing, pattern-revealing talks."""
    if not candidates:
        return []
    shortlist = candidates[:35]
    numbered = []
    for idx, c in enumerate(shortlist):
        numbered.append(
            f"[{idx}] ({c['region'].upper()} | {c['category_slug']} | {c['organization']}) "
            f"{c['title']} — {c['description'][:220]}"
        )

    prompt = (
        f"You are the chief curator for Kosh ('learning the boring things to make beautiful work'). "
        f"From the {len(shortlist)} recent podcasts/videos below, select the TOP {top_k} most "
        f"intriguing, high-signal, thought-provoking talks worth discussing — prioritizing India "
        f"geopolitics, economics, manufacturing, AI, philosophy, Davos/policy speeches, and "
        f"foundational/unseen systems (reject fluff, celebrity gossip, hype, or clickbait). "
        f"Return ONLY valid JSON: "
        f'{{"selected": [{{"index": 0, "intrigue_score": 9, "why_intriguing": "one crisp sentence"}}]}}.\n\n'
        + "\n".join(numbered)
    )
    try:
        res = llm_router.chat_complete(
            [
                {
                    "role": "system",
                    "content": "Return ONLY strict JSON selecting the highest-signal talks.",
                },
                {"role": "user", "content": prompt},
            ],
            preferred_provider=preferred_provider,
            temperature=0.2,
            max_tokens=1600,
        )
        parsed = llm_router._extract_json_object(res["content"])
        picked: list[dict[str, Any]] = []
        used: set[int] = set()
        for row in parsed.get("selected", []):
            idx = int(row.get("index", -1))
            if 0 <= idx < len(shortlist) and idx not in used:
                used.add(idx)
                cand = dict(shortlist[idx])
                cand["intrigue_score"] = int(row.get("intrigue_score", 8))
                cand["why_intriguing"] = str(row.get("why_intriguing", "")).strip()
                picked.append(cand)
            if len(picked) >= top_k:
                break
        if picked:
            return picked
    except Exception:
        pass
    return shortlist[:top_k]


def synthesize_patterns(
    *,
    preferred_provider: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Analyze the latest entries across India & Global to surface cross-talk patterns."""
    entries = repo.list_entries(limit=15, db_path=db_path)
    if len(entries) < 3:
        return None

    corpus = []
    for e in entries:
        corpus.append(
            f"[ID:{e['id']}] ({e['region'].upper()} | {e['category_name']}) {e['title']}\n"
            f"TL;DR: {e['tldr']}\n"
            f"Mental Models: {'; '.join(e.get('mental_models', [])[:3])}"
        )

    prompt = (
        "Analyze these recent high-signal talks in Kosh and uncover 3 to 4 deeper cross-talk "
        "PATTERNS — recurring forces, hidden bottlenecks, or counter-intuitive shifts connecting "
        "multiple talks across India and the world. Return ONLY valid JSON:\n"
        '{"headline": "string", "summary": "2 sentences", '
        '"patterns": [{"title": "string", "region_scope": "India & Global | India | Global", '
        '"thesis": "2-3 crisp sentences explaining the pattern", '
        '"why_it_matters": "1-2 sentences on practical takeaway for builders/learners", '
        '"evidence_entry_ids": [1, 2]}]}\n\n'
        + "\n\n".join(corpus)
    )
    res = llm_router.chat_complete(
        [
            {
                "role": "system",
                "content": "You are a sharp strategic analyst who connects dots across economics, geopolitics, manufacturing, AI, and philosophy. Return ONLY valid JSON.",
            },
            {"role": "user", "content": prompt},
        ],
        preferred_provider=preferred_provider,
        temperature=0.3,
        max_tokens=2200,
    )
    parsed = llm_router._extract_json_object(res["content"])
    today = date.today().isoformat()
    headline = str(parsed.get("headline", f"Emerging Patterns — {today}")).strip()
    summary = str(parsed.get("summary", "")).strip()
    patterns = parsed.get("patterns") or []
    model_used = f"{res['provider']} ({res['model']})"

    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO pattern_reports (report_date, headline, summary, patterns_json, model_used)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(report_date) DO UPDATE SET
                headline = excluded.headline,
                summary = excluded.summary,
                patterns_json = excluded.patterns_json,
                model_used = excluded.model_used
            """,
            (today, headline, summary, json.dumps(patterns), model_used),
        )
    return {
        "report_date": today,
        "headline": headline,
        "summary": summary,
        "patterns": patterns,
        "model_used": model_used,
    }


def run_daily_curation(
    *,
    max_feeds: int = 24,
    top_k: int = 4,
    preferred_provider: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Execute one full daily cycle: scan -> intrigue filter -> transcript -> flagship brief -> patterns."""
    candidates = collect_fresh_candidates(max_feeds=max_feeds, db_path=db_path)
    selected = rank_intriguing_candidates(
        candidates, top_k=top_k, preferred_provider=preferred_provider
    )
    created_entries: list[dict[str, Any]] = []

    for item in selected:
        transcript_text = ""
        segments: list[dict[str, Any]] = []
        if item.get("yt_video_id"):
            transcript_text, segments = fetch_youtube_transcript(item["yt_video_id"])

        source_material = transcript_text or item.get("description") or item["title"]
        if len(source_material) < 120:
            source_material = (
                f"Title: {item['title']}\nShow: {item['organization']}\n"
                f"Context: {item.get('why_intriguing', '')}\n{source_material}"
            )

        try:
            brief = llm_router.summarize_transcript(
                title=item["title"],
                speaker=item["speaker"],
                transcript_text=source_material,
                region=item["region"],
                category_name=item["category_slug"],
                preferred_provider=preferred_provider,
            )
            tldr = brief["tldr"]
            summary_md = brief["summary_markdown"]
            takeaways = brief["key_takeaways"]
            models = brief["mental_models"]
            contrarian = brief["contrarian_takes"]
            tags = brief["tags"] or [item["region"], item["category_slug"]]
            status = "summarized"
        except Exception:
            tldr = item.get("why_intriguing") or item.get("description", "")[:260]
            summary_md = ""
            takeaways = []
            models = []
            contrarian = []
            tags = [item["region"], item["category_slug"]]
            status = "transcribed" if transcript_text else "queued"

        entry = repo.create_entry(
            EntryCreate(
                title=item["title"],
                speaker=item["speaker"],
                organization=item["organization"],
                url=item["url"],
                media_type=item["media_type"],
                region=item["region"],
                category_slug=item["category_slug"],
                published_at=item["published_at"],
                duration_seconds=item["duration_seconds"],
                tldr=tldr,
                summary_markdown=summary_md,
                key_takeaways=takeaways,
                mental_models=models,
                contrarian_takes=contrarian,
                transcript_text=transcript_text or item.get("description", ""),
                transcript_segments=[TranscriptSegment(**s) for s in segments],
                tags=tags,
                status=status,
            ),
            db_path=db_path,
        )
        # Store external_id for deduplication
        with db_session(db_path) as conn:
            conn.execute(
                "UPDATE entries SET external_id = ?, is_featured_digest = 1 WHERE id = ?",
                (item["external_id"], entry["id"]),
            )
        created_entries.append(entry)

    # Recompile daily digest and cross-talk pattern report
    digest = repo.compile_digest(
        DigestCompileRequest(max_entries=6, region="all"), db_path=db_path
    )
    pattern_report = None
    try:
        pattern_report = synthesize_patterns(
            preferred_provider=preferred_provider, db_path=db_path
        )
    except Exception:
        pass

    return {
        "candidates_scanned": len(candidates),
        "selected_count": len(selected),
        "created_count": len(created_entries),
        "created_titles": [e["title"] for e in created_entries],
        "digest_date": digest["digest_date"],
        "pattern_headline": pattern_report["headline"] if pattern_report else None,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run Kosh daily intrigue discovery & pattern curation.")
    parser.add_argument("--feeds", type=int, default=24, help="Number of top feeds to scan")
    parser.add_argument("--top", type=int, default=4, help="Top intriguing talks to summarize")
    parser.add_argument("--patterns-only", action="store_true", help="Only synthesize cross-talk patterns")
    args = parser.parse_args()

    if args.patterns_only:
        print(json.dumps(synthesize_patterns() or {}, indent=2))
    else:
        print(json.dumps(run_daily_curation(max_feeds=args.feeds, top_k=args.top), indent=2))
