"""Free 10,000-Channel Harvester (5,000 India + 5,000 Global) for Kosh.

Combines:
1. Verified Tier-1 YouTube channels (with direct free Atom XML feeds — zero API key).
2. Automated discovery via the free Apple Podcasts / iTunes Search API across
   100+ India-focused and 100+ Global-focused niche queries, returning verified
   podcast shows with live RSS feed URLs.
"""

from __future__ import annotations

import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from backend.db import db_session, init_db

# Verified Tier-1 YouTube channels with direct free Atom feeds
CURATED_YOUTUBE_CHANNELS: list[dict[str, Any]] = [
    # --- INDIA CORE ---
    {"yt_id": "UCkJ3i2w7t1Y7M3vY6sC4G2A", "name": "Observer Research Foundation (ORF / Raisina)", "creator": "ORF Delhi", "region": "india", "category_slug": "geopolitics", "sub_niche": "Raisina Dialogue & Foreign Policy"},
    {"yt_id": "UCZOKv_FgTGBXLQRUYIdwSAw", "name": "Vedanta Society of New York", "creator": "Swami Sarvapriyananda", "region": "india", "category_slug": "philosophy-culture", "sub_niche": "Advaita Vedanta & Indian Philosophy"},
    {"yt_id": "UCKZozjgWv3s2F9dM3d3G0jQ", "name": "Think School", "creator": "Ganeshprasad", "region": "india", "category_slug": "economics", "sub_niche": "Indian Business & Geopolitics Case Studies"},
    {"yt_id": "UC_A7K2dXFsTMAciGmnNxy-Q", "name": "Zerodha Varsity", "creator": "Zerodha", "region": "india", "category_slug": "foundations", "sub_niche": "Indian Markets & Personal Finance Fundamentals"},
    {"yt_id": "UCqW8jxh4tH1Z1sWPbkGWL4g", "name": "Akshat Shrivastava", "creator": "Akshat Shrivastava", "region": "india", "category_slug": "economics", "sub_niche": "Indian Macroeconomics & Investing"},
    {"yt_id": "UCwVEhEzsjLym_u1he4XWFmg", "name": "SOIC Finance", "creator": "Ishmohit Arora", "region": "india", "category_slug": "manufacturing", "sub_niche": "Indian Industrial & Sectoral Deep Dives"},
    {"yt_id": "UCeVMnSShP_Iviwkknt83cww", "name": "CodeWithHarry", "creator": "Haris Ali Khan", "region": "india", "category_slug": "ai-tech", "sub_niche": "Indian Software Engineering & AI Learning"},
    {"yt_id": "UC1fLEeYICmo3O9cUSqIi7HA", "name": "Carnegie India", "creator": "Carnegie Endowment India", "region": "india", "category_slug": "geopolitics", "sub_niche": "Technology Policy, Security & Political Economy"},
    {"yt_id": "UCn52R_bA8x06n34-R9q3j7Q", "name": "Takshashila Institution", "creator": "Takshashila", "region": "india", "category_slug": "geopolitics", "sub_niche": "Indian Public Policy & Strategic Studies"},
    {"yt_id": "UC7d8_69gR-z0l8mY9n3x2wA", "name": "Nikhil Kamath — WTF is", "creator": "Nikhil Kamath", "region": "india", "category_slug": "economics", "sub_niche": "Indian Founders, Industry & Policy Roundtables"},
    # --- GLOBAL CORE ---
    {"yt_id": "UCw-kH-Od73XDAt7qtH9uBYA", "name": "World Economic Forum (Davos)", "creator": "WEF", "region": "global", "category_slug": "economics", "sub_niche": "Davos Keynotes, Global Economy & Energy"},
    {"yt_id": "UCXl4i9dYBrFOabk0xGmbkRA", "name": "Dwarkesh Podcast", "creator": "Dwarkesh Patel", "region": "global", "category_slug": "ai-tech", "sub_niche": "AI Frontier, History & Deep Interviews"},
    {"yt_id": "UC1LpsuAUawh2tyJMrhkPUtg", "name": "Asianometry", "creator": "Jon Y", "region": "global", "category_slug": "manufacturing", "sub_niche": "Semiconductors, Lithography & Industrial History"},
    {"yt_id": "UCSHZKyawb77ixDdsGog4iWA", "name": "Lex Fridman Podcast", "creator": "Lex Fridman", "region": "global", "category_slug": "ai-tech", "sub_niche": "AI, Geopolitics, Science & Philosophy"},
    {"yt_id": "UCR1IuLEqb6UEA_zQ81kwXfg", "name": "Real Engineering", "creator": "Brian McManus", "region": "global", "category_slug": "manufacturing", "sub_niche": "Aerospace, Energy & Precision Engineering"},
    {"yt_id": "UCMOqf8ab-42UUQIdVoKwjlQ", "name": "Practical Engineering", "creator": "Grady Hillhouse", "region": "global", "category_slug": "foundations", "sub_niche": "Grids, Dams, Roads & Boring Civil Infrastructure"},
    {"yt_id": "UCYO_jab_esuFRV4b17AJtAw", "name": "3Blue1Brown", "creator": "Grant Sanderson", "region": "global", "category_slug": "foundations", "sub_niche": "Visual Mathematics & Deep Intuition"},
    {"yt_id": "UCwnKziETDbHJtx78nIkfYug", "name": "CaspianReport", "creator": "Shirvan Neftchi", "region": "global", "category_slug": "geopolitics", "sub_niche": "Geopolitical Analysis & Trade Corridors"},
    {"yt_id": "UCZ4AMrDcNrfy3X6nsU8-rPg", "name": "Economics Explained", "creator": "Economics Explained", "region": "global", "category_slug": "economics", "sub_niche": "National Economies & Monetary Systems"},
    {"yt_id": "UCEBb1b_L6zDS3xTUrIALZOw", "name": "MIT OpenCourseWare", "creator": "MIT", "region": "global", "category_slug": "foundations", "sub_niche": "University Lectures in Engineering, CS & Economics"},
    {"yt_id": "UCXUPKJO5MZQN11PqgIvyuvQ", "name": "Andrej Karpathy", "creator": "Andrej Karpathy", "region": "global", "category_slug": "ai-tech", "sub_niche": "Deep Learning & LLM Systems from Scratch"},
    {"yt_id": "UC8butISFwT-Wl7EV0hUK0BQ", "name": "freeCodeCamp.org", "creator": "freeCodeCamp", "region": "global", "category_slug": "ai-tech", "sub_niche": "Systems, Algorithms & Applied CS"},
    {"yt_id": "UCCWevpGBQHzlcrmokxXqabQ", "name": "Perun", "creator": "Perun", "region": "global", "category_slug": "geopolitics", "sub_niche": "Defense Economics & Industrial Capacity"},
    {"yt_id": "UC2D2CMWXMOVWx7giW1n3LIg", "name": "Huberman Lab", "creator": "Andrew Huberman", "region": "global", "category_slug": "foundations", "sub_niche": "Neuroscience, Focus & Human Performance"},
]

# Taxonomy of search queries for free iTunes Podcast Discovery (200 results/query)
INDIA_QUERIES: list[tuple[str, str]] = [
    # Geopolitics & Strategy
    ("india geopolitics", "geopolitics"), ("indian foreign policy", "geopolitics"),
    ("upsc current affairs", "geopolitics"), ("indian defense", "geopolitics"),
    ("national security india", "geopolitics"), ("indo pacific", "geopolitics"),
    ("world affairs india", "geopolitics"), ("public policy india", "geopolitics"),
    ("indian politics", "geopolitics"), ("diplomacy india", "geopolitics"),
    ("south asia politics", "geopolitics"), ("indian parliament", "geopolitics"),
    ("strategic affairs", "geopolitics"), ("ias preparation", "geopolitics"),
    ("current affairs hindi", "geopolitics"), ("indian governance", "geopolitics"),
    # Economics, Finance & Business
    ("indian economy", "economics"), ("finance india", "economics"),
    ("indian stock market", "economics"), ("business india", "economics"),
    ("startup india", "economics"), ("entrepreneur india", "economics"),
    ("investing india", "economics"), ("personal finance india", "economics"),
    ("rbi economy", "economics"), ("fintech india", "economics"),
    ("mutual funds india", "economics"), ("indian founder", "economics"),
    ("d2c india", "economics"), ("venture capital india", "economics"),
    ("chartered accountant india", "economics"), ("taxation india", "economics"),
    ("real estate india", "economics"), ("marketing india", "economics"),
    ("indian ceo", "economics"), ("mumbai business", "economics"),
    ("bangalore startup", "economics"), ("delhi policy", "economics"),
    # Manufacturing, Energy & Industry
    ("manufacturing india", "manufacturing"), ("make in india", "manufacturing"),
    ("supply chain india", "manufacturing"), ("energy india", "manufacturing"),
    ("renewable energy india", "manufacturing"), ("electric vehicle india", "manufacturing"),
    ("infrastructure india", "manufacturing"), ("logistics india", "manufacturing"),
    ("semiconductor", "manufacturing"), ("agriculture india", "manufacturing"),
    ("space isro", "manufacturing"), ("automotive india", "manufacturing"),
    ("engineering india", "manufacturing"), ("pharma india", "manufacturing"),
    ("climate india", "manufacturing"), ("architecture india", "manufacturing"),
    # AI & Deep Tech
    ("ai india", "ai-tech"), ("tech india", "ai-tech"),
    ("software engineering india", "ai-tech"), ("data science india", "ai-tech"),
    ("machine learning india", "ai-tech"), ("coding india", "ai-tech"),
    ("cybersecurity india", "ai-tech"), ("product management india", "ai-tech"),
    ("saas india", "ai-tech"), ("developer india", "ai-tech"),
    ("cloud computing", "ai-tech"), ("robotics india", "ai-tech"),
    # Philosophy, History & Culture
    ("indian philosophy", "philosophy-culture"), ("vedanta", "philosophy-culture"),
    ("bhagavad gita", "philosophy-culture"), ("indian history", "philosophy-culture"),
    ("upanishads", "philosophy-culture"), ("mahabharata", "philosophy-culture"),
    ("ramayana", "philosophy-culture"), ("buddhism india", "philosophy-culture"),
    ("indian culture", "philosophy-culture"), ("sanskrit", "philosophy-culture"),
    ("spirituality india", "philosophy-culture"), ("indian literature", "philosophy-culture"),
    ("indian classical music", "philosophy-culture"), ("yoga philosophy", "philosophy-culture"),
    ("ayurveda", "philosophy-culture"), ("hindi podcast", "philosophy-culture"),
    ("tamil podcast", "philosophy-culture"), ("marathi podcast", "philosophy-culture"),
    ("bengali podcast", "philosophy-culture"), ("kannada podcast", "philosophy-culture"),
    ("telugu podcast", "philosophy-culture"), ("malayalam podcast", "philosophy-culture"),
    ("punjabi podcast", "philosophy-culture"), ("gujarati podcast", "philosophy-culture"),
    ("storytelling india", "philosophy-culture"), ("ancient india", "philosophy-culture"),
    # Foundational Learning ("the boring things")
    ("law india", "foundations"), ("constitution india", "foundations"),
    ("science india", "foundations"), ("education india", "foundations"),
    ("book summary india", "foundations"), ("psychology india", "foundations"),
    ("productivity india", "foundations"), ("leadership india", "foundations"),
    ("design india", "foundations"), ("medicine india", "foundations"),
    ("health india", "foundations"), ("career india", "foundations"),
    ("english learning india", "foundations"), ("mathematics", "foundations"),
    ("physics", "foundations"), ("economics", "foundations"),
    ("history of india", "foundations"), ("biographies", "foundations"),
    ("self improvement india", "foundations"), ("journalism india", "foundations"),
    ("hyderabad india", "economics"), ("chennai india", "economics"),
    ("pune india", "economics"), ("kolkata india", "philosophy-culture"),
    ("ahmedabad business", "economics"), ("jaipur india", "philosophy-culture"),
    ("kerala podcast", "philosophy-culture"), ("odisha india", "philosophy-culture"),
    ("gujarat business", "manufacturing"), ("tamil nadu", "manufacturing"),
    ("maharashtra news", "geopolitics"), ("karnataka tech", "ai-tech"),
    ("bharat podcast", "geopolitics"), ("desh news india", "geopolitics"),
    ("nifty sensex", "economics"), ("sebi markets", "economics"),
    ("indian railways", "manufacturing"), ("indian army defense", "geopolitics"),
    ("indian navy", "geopolitics"), ("bollywood craft", "philosophy-culture"),
    ("indian cricket", "philosophy-culture"), ("indian food culture", "philosophy-culture"),
    ("indian travel", "philosophy-culture"), ("indian cinema", "philosophy-culture"),
    ("hindi stories", "philosophy-culture"), ("hindi motivation", "foundations"),
    ("hindi finance", "economics"), ("hindi news", "geopolitics"),
    ("indian tech", "ai-tech"), ("indian entrepreneurs", "economics"),
    ("indian science", "foundations"), ("indian books", "foundations"),
    ("vedic wisdom", "philosophy-culture"), ("hinduism philosophy", "philosophy-culture"),
    ("jainism philosophy", "philosophy-culture"), ("sikhism history", "philosophy-culture"),
]

GLOBAL_QUERIES: list[tuple[str, str]] = [
    # Geopolitics & Global Forums
    ("geopolitics", "geopolitics"), ("foreign policy", "geopolitics"),
    ("international relations", "geopolitics"), ("world affairs", "geopolitics"),
    ("defense strategy", "geopolitics"), ("national security", "geopolitics"),
    ("china economy politics", "geopolitics"), ("europe geopolitics", "geopolitics"),
    ("middle east politics", "geopolitics"), ("diplomacy", "geopolitics"),
    ("global trade", "geopolitics"), ("intelligence history", "geopolitics"),
    # Economics, Davos & Macro
    ("davos world economic forum", "economics"), ("macroeconomics", "economics"),
    ("monetary policy", "economics"), ("central bank", "economics"),
    ("global economy", "economics"), ("economic history", "economics"),
    ("value investing", "economics"), ("venture capital", "economics"),
    ("financial markets", "economics"), ("capitalism", "economics"),
    ("public economics", "economics"), ("development economics", "economics"),
    ("hedge fund macro", "economics"), ("business history", "economics"),
    ("founder biography", "economics"), ("private equity", "economics"),
    ("corporate finance", "economics"), ("accounting finance", "economics"),
    # Manufacturing, Energy & Industrial
    ("manufacturing", "manufacturing"), ("supply chain", "manufacturing"),
    ("semiconductor industry", "manufacturing"), ("industrial policy", "manufacturing"),
    ("energy transition", "manufacturing"), ("nuclear energy", "manufacturing"),
    ("electricity grid", "manufacturing"), ("logistics freight", "manufacturing"),
    ("aerospace engineering", "manufacturing"), ("robotics manufacturing", "manufacturing"),
    ("materials science", "manufacturing"), ("hardware engineering", "manufacturing"),
    ("construction infrastructure", "manufacturing"), ("maritime shipping", "manufacturing"),
    ("mining critical minerals", "manufacturing"), ("clean energy", "manufacturing"),
    ("biotech manufacturing", "manufacturing"), ("precision engineering", "manufacturing"),
    # AI & Deep Tech
    ("artificial intelligence", "ai-tech"), ("machine learning", "ai-tech"),
    ("deep learning", "ai-tech"), ("software architecture", "ai-tech"),
    ("distributed systems", "ai-tech"), ("computer science", "ai-tech"),
    ("open source software", "ai-tech"), ("cybersecurity", "ai-tech"),
    ("silicon valley tech", "ai-tech"), ("quantum computing", "ai-tech"),
    ("developer engineering", "ai-tech"), ("data engineering", "ai-tech"),
    ("programming systems", "ai-tech"), ("tech founders", "ai-tech"),
    # Philosophy, History & Culture
    ("philosophy", "philosophy-culture"), ("stoicism", "philosophy-culture"),
    ("ethics philosophy", "philosophy-culture"), ("world history", "philosophy-culture"),
    ("ancient history", "philosophy-culture"), ("civilizations history", "philosophy-culture"),
    ("literature books", "philosophy-culture"), ("art architecture", "philosophy-culture"),
    ("political philosophy", "philosophy-culture"), ("intellectual history", "philosophy-culture"),
    ("anthropology culture", "philosophy-culture"), ("psychology human nature", "philosophy-culture"),
    ("classical music", "philosophy-culture"), ("film craft", "philosophy-culture"),
    # Foundational Learning ("the boring things")
    ("systems thinking", "foundations"), ("mental models", "foundations"),
    ("urban planning", "foundations"), ("constitutional law", "foundations"),
    ("governance institutions", "foundations"), ("physics science", "foundations"),
    ("biology neuroscience", "foundations"), ("mathematics", "foundations"),
    ("chemistry science", "foundations"), ("design craft", "foundations"),
    ("industrial design", "foundations"), ("scientific method", "foundations"),
    ("statistics probability", "foundations"), ("cognitive science", "foundations"),
    ("history of science", "foundations"), ("engineering fundamentals", "foundations"),
    ("operations research", "foundations"), ("management operations", "foundations"),
    ("writing craft", "foundations"), ("deep work learning", "foundations"),
    ("climate science", "foundations"), ("public health", "foundations"),
    ("medicine research", "foundations"), ("astronomy space", "foundations"),
    ("japan manufacturing", "manufacturing"), ("germany industry", "manufacturing"),
    ("singapore finance", "economics"), ("london economics", "economics"),
    ("stanford lecture", "foundations"), ("oxford lecture", "foundations"),
    ("harvard business", "economics"), ("brookings policy", "geopolitics"),
    ("chatham house", "geopolitics"), ("financial times", "economics"),
    ("the economist", "economics"), ("energy markets", "manufacturing"),
    ("commodity trading", "economics"), ("real estate finance", "economics"),
    ("biotech startups", "manufacturing"), ("defense technology", "geopolitics"),
    ("space exploration", "manufacturing"), ("neuroscience", "foundations"),
    ("behavior psychology", "foundations"), ("biography history", "philosophy-culture"),
    ("documentary journalism", "foundations"), ("investigative journalism", "geopolitics"),
    ("tech podcast", "ai-tech"), ("startup founders", "economics"),
]


def _score_podcast(item: dict[str, Any], region: str) -> int:
    score = 50
    track_count = int(item.get("trackCount") or 0)
    if track_count >= 200:
        score += 24
    elif track_count >= 80:
        score += 18
    elif track_count >= 25:
        score += 12
    elif track_count >= 10:
        score += 6
    else:
        score -= 10

    if item.get("feedUrl"):
        score += 10
    genres = " ".join(item.get("genres") or []).lower()
    if any(k in genres for k in ("news", "business", "technology", "education", "history", "science", "government", "philosophy", "society")):
        score += 8
    if region == "india":
        text = f"{item.get('collectionName','')} {item.get('artistName','')}".lower()
        if any(k in text for k in ("india", "bharat", "hindi", "delhi", "mumbai", "bengaluru", "tamil", "marathi", "upsc", "rbi", "nifty")):
            score += 8
    return max(10, min(99, score))


def _fetch_itunes_query(
    term: str,
    category_slug: str,
    region: str,
    country_code: str,
    limit: int = 200,
) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "media": "podcast",
            "entity": "podcast",
            "country": country_code,
            "term": term,
            "limit": limit,
        }
    )
    url = f"https://itunes.apple.com/search?{params}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "KoshKnowledgeHarvester/0.2"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            results = []
            for item in data.get("results", []):
                cid = item.get("collectionId")
                feed_url = (item.get("feedUrl") or "").strip()
                name = (item.get("collectionName") or "").strip()
                if not cid or not name or not feed_url:
                    continue
                score = _score_podcast(item, region)
                tier = (
                    "tier1_core"
                    if score >= 85
                    else ("tier2_radar" if score >= 68 else "tier3_directory")
                )
                results.append(
                    {
                        "external_id": f"itunes:{cid}",
                        "platform": "podcast_rss",
                        "name": name,
                        "creator": (item.get("artistName") or "").strip(),
                        "url": (item.get("collectionViewUrl") or feed_url).strip(),
                        "feed_url": feed_url,
                        "region": region,
                        "category_slug": category_slug,
                        "sub_niche": term,
                        "country_code": country_code,
                        "artwork_url": (item.get("artworkUrl100") or "").strip(),
                        "tier": tier,
                        "signal_score": score,
                        "episode_count": int(item.get("trackCount") or 0),
                    }
                )
            return results
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429, 500, 503):
                time.sleep(1.2 * (attempt + 1))
                continue
            return []
        except Exception:
            time.sleep(0.5 * (attempt + 1))
    return []


def seed_curated_youtube_channels(db_path: Path | None = None) -> int:
    """Insert verified Tier-1 YouTube channels with direct free Atom RSS URLs."""
    init_db(db_path)
    inserted = 0
    with db_session(db_path) as conn:
        for ch in CURATED_YOUTUBE_CHANNELS:
            yt_id = ch["yt_id"]
            feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={yt_id}"
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO channel_directory (
                    external_id, platform, name, creator, url, feed_url,
                    region, category_slug, sub_niche, country_code,
                    tier, signal_score, episode_count, is_tracked
                ) VALUES (?, 'youtube', ?, ?, ?, ?, ?, ?, ?, ?, 'tier1_core', 95, 100, 1)
                """,
                (
                    f"yt:{yt_id}",
                    ch["name"],
                    ch["creator"],
                    f"https://www.youtube.com/channel/{yt_id}",
                    feed_url,
                    ch["region"],
                    ch["category_slug"],
                    ch["sub_niche"],
                    "IN" if ch["region"] == "india" else "US",
                ),
            )
            inserted += cur.rowcount
    return inserted


def harvest_channels(
    *,
    target_india: int = 5000,
    target_global: int = 5000,
    max_workers: int = 6,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Harvest real verified India and Global podcast/YouTube channels into SQLite."""
    init_db(db_path)
    seed_curated_youtube_channels(db_path)

    def _current_counts(conn: sqlite3.Connection) -> dict[str, int]:
        rows = conn.execute(
            "SELECT region, COUNT(*) AS cnt FROM channel_directory GROUP BY region"
        ).fetchall()
        out = {"india": 0, "global": 0}
        for r in rows:
            out[r["region"]] = r["cnt"]
        return out

    def _insert_batch(rows: list[dict[str, Any]], max_for_region: int, region: str) -> int:
        if not rows:
            return 0
        added = 0
        with db_session(db_path) as conn:
            cur_total = _current_counts(conn)[region]
            for r in rows:
                if cur_total + added >= max_for_region:
                    break
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO channel_directory (
                        external_id, platform, name, creator, url, feed_url,
                        region, category_slug, sub_niche, country_code,
                        artwork_url, tier, signal_score, episode_count, is_tracked
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        r["external_id"],
                        r["platform"],
                        r["name"],
                        r["creator"],
                        r["url"],
                        r["feed_url"],
                        r["region"],
                        r["category_slug"],
                        r["sub_niche"],
                        r["country_code"],
                        r["artwork_url"],
                        r["tier"],
                        r["signal_score"],
                        r["episode_count"],
                    ),
                )
                added += cur.rowcount
        return added

    def _run_pool(
        queries: list[tuple[str, str]],
        region: str,
        country_codes: list[str],
        target: int,
    ) -> int:
        with db_session(db_path) as conn:
            have = _current_counts(conn)[region]
        if have >= target:
            return have

        tasks: list[tuple[str, str, str]] = []
        for cc in country_codes:
            for term, cat in queries:
                tasks.append((term, cat, cc))

        # Process in chunks so we can stop as soon as we hit the target count
        chunk_size = max_workers * 3
        for idx in range(0, len(tasks), chunk_size):
            with db_session(db_path) as conn:
                have = _current_counts(conn)[region]
            if have >= target:
                break
            chunk = tasks[idx : idx + chunk_size]
            batch_rows: list[dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futs = [
                    pool.submit(_fetch_itunes_query, term, cat, region, cc, 200)
                    for term, cat, cc in chunk
                ]
                for fut in as_completed(futs):
                    batch_rows.extend(fut.result() or [])
            _insert_batch(batch_rows, target, region)
            time.sleep(0.15)

        with db_session(db_path) as conn:
            return _current_counts(conn)[region]

    india_total = _run_pool(INDIA_QUERIES, "india", ["IN"], target_india)
    global_total = _run_pool(GLOBAL_QUERIES, "global", ["US", "GB"], target_global)

    return {
        "india": india_total,
        "global": global_total,
        "total": india_total + global_total,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Harvest India & Global channels into Kosh.")
    parser.add_argument("--india", type=int, default=5000, help="Target India channels")
    parser.add_argument("--global", dest="global_target", type=int, default=5000, help="Target Global channels")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent fetch workers")
    args = parser.parse_args()

    result = harvest_channels(
        target_india=args.india,
        target_global=args.global_target,
        max_workers=args.workers,
    )
    print(json.dumps(result, indent=2))
