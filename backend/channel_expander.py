"""Daily Non-Repeating Channel Expansion Engine for Kosh.

Goal:
- Each day, map out genuinely NEW, never-before-seen India & Global channels/podcasts
  and add 100–500 unique new channels to `channel_directory`.
- Strictly deduplicates by external_id, normalized feed_url, and (name, creator).
- Tracks every searched (storefront, query) pair in `docs/data/discovery_state.json`
  so queries are never blindly repeated.
- Uses NVIDIA Nemotron 3 Ultra 550B (when available) to invent fresh deep sub-niche
  queries each day, backed by a deep multi-storefront curated taxonomy.
- If fewer than `min_new` (default 100) new channels can be discovered, records an
  explicit alert in `docs/data/discovery_status.json` (surfaced in the web UI and
  as a GitHub Issue alert by GitHub Actions).
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend import llm_router
from backend.channel_harvester import _fetch_itunes_query
from backend.db import db_session, init_db

BASE_DIR = Path(__file__).resolve().parent.parent
DOCS_DATA_DIR = BASE_DIR / "docs" / "data"
STATE_FILE = DOCS_DATA_DIR / "discovery_state.json"
STATUS_FILE = DOCS_DATA_DIR / "discovery_status.json"

# Deep long-tail niches not covered by the initial 10K harvest
DEEP_INDIA_NICHES: list[tuple[str, str]] = [
    ("indian maritime", "geopolitics"), ("indian navy strategy", "geopolitics"),
    ("himalayan geopolitics", "geopolitics"), ("india middle east", "geopolitics"),
    ("india africa trade", "geopolitics"), ("india asean", "geopolitics"),
    ("india japan", "geopolitics"), ("indian judiciary law", "foundations"),
    ("supreme court india", "foundations"), ("indian railways freight", "manufacturing"),
    ("indian ports shipping", "manufacturing"), ("solar wind india", "manufacturing"),
    ("green hydrogen india", "manufacturing"), ("indian steel metals", "manufacturing"),
    ("indian chemicals", "manufacturing"), ("indian textiles export", "manufacturing"),
    ("indian defence startups", "manufacturing"), ("indian drones robotics", "ai-tech"),
    ("indian telecom 5g", "ai-tech"), ("indian digital public infrastructure", "ai-tech"),
    ("upi fintech", "economics"), ("indian banking nbfc", "economics"),
    ("indian bond market", "economics"), ("indian private equity", "economics"),
    ("indian msme business", "economics"), ("indian family business", "economics"),
    ("indian retail consumer", "economics"), ("indian rural economy", "economics"),
    ("indian agritech", "manufacturing"), ("indian water resources", "foundations"),
    ("indian urban transit", "foundations"), ("indian architecture heritage", "philosophy-culture"),
    ("chola empire history", "philosophy-culture"), ("maratha history", "philosophy-culture"),
    ("mughal history india", "philosophy-culture"), ("indian freedom movement", "philosophy-culture"),
    ("nyaya logic philosophy", "philosophy-culture"), ("samkhya yoga", "philosophy-culture"),
    ("kashmir shaivism", "philosophy-culture"), ("bhakti poetry", "philosophy-culture"),
    ("carnatic music", "philosophy-culture"), ("hindustani classical", "philosophy-culture"),
    ("indian theatre arts", "philosophy-culture"), ("indian wildlife ecology", "foundations"),
    ("indian public health", "foundations"), ("indian education reform", "foundations"),
    ("bengaluru hardware", "manufacturing"), ("chennai auto manufacturing", "manufacturing"),
    ("surat diamond textile", "manufacturing"), ("coimbatore engineering", "manufacturing"),
    ("indore business", "economics"), ("kochi startups", "economics"),
    ("lucknow history culture", "philosophy-culture"), ("varanasi philosophy", "philosophy-culture"),
    ("assam northeast india", "geopolitics"), ("ladakh himalaya", "geopolitics"),
    ("punjab agriculture economy", "economics"), ("bihar governance history", "foundations"),
    ("rajasthan heritage", "philosophy-culture"), ("goa design culture", "philosophy-culture"),
]

DEEP_GLOBAL_NICHES: list[tuple[str, str]] = [
    ("semiconductor lithography", "manufacturing"), ("factory automation", "manufacturing"),
    ("power grid engineering", "manufacturing"), ("small modular nuclear", "manufacturing"),
    ("battery supply chain", "manufacturing"), ("mining metallurgy", "manufacturing"),
    ("maritime container shipping", "manufacturing"), ("aviation engineering", "manufacturing"),
    ("civil engineering bridges", "foundations"), ("water engineering", "foundations"),
    ("industrial chemistry", "manufacturing"), ("precision machining cnc", "manufacturing"),
    ("sovereign wealth funds", "economics"), ("central bank digital", "economics"),
    ("international trade law", "geopolitics"), ("energy geopolitics", "geopolitics"),
    ("arctic geopolitics", "geopolitics"), ("african economics", "economics"),
    ("latin america economy", "economics"), ("southeast asia startups", "economics"),
    ("korean technology industry", "manufacturing"), ("taiwan semiconductor", "manufacturing"),
    ("swiss engineering craft", "foundations"), ("nordic governance", "foundations"),
    ("industrial design furniture", "foundations"), ("typography graphic design", "foundations"),
    ("watchmaking horology", "foundations"), ("woodworking craftsmanship", "foundations"),
    ("compiler engineering", "ai-tech"), ("database internals", "ai-tech"),
    ("operating systems kernel", "ai-tech"), ("hardware chip design", "ai-tech"),
    ("ai alignment research", "ai-tech"), ("reinforcement learning", "ai-tech"),
    ("computational biology", "ai-tech"), ("robotics control systems", "ai-tech"),
    ("epistemology logic", "philosophy-culture"), ("philosophy of science", "philosophy-culture"),
    ("ancient greece rome", "philosophy-culture"), ("silk road history", "philosophy-culture"),
    ("economic history empires", "economics"), ("monetary history gold", "economics"),
    ("forensic accounting", "foundations"), ("corporate governance", "foundations"),
    ("antitrust competition law", "foundations"), ("urban zoning housing", "foundations"),
    ("epidemiology public health", "foundations"), ("geology earth science", "foundations"),
    ("oceanography marine", "foundations"), ("complexity systems science", "foundations"),
    ("game theory strategy", "foundations"), ("decision theory", "foundations"),
]

INDIA_STOREFRONTS = ["IN", "SG", "AE", "GB"]
GLOBAL_STOREFRONTS = ["US", "GB", "CA", "AU", "SG", "DE", "JP", "IE"]


def _norm_url(url: str) -> str:
    cleaned = (url or "").strip().lower()
    cleaned = re.sub(r"^https?://(www\.)?", "", cleaned)
    return cleaned.rstrip("/")


def _norm_key(name: str, creator: str) -> str:
    n = re.sub(r"[^a-z0-9]+", "", (name or "").lower())
    c = re.sub(r"[^a-z0-9]+", "", (creator or "").lower())
    return f"{n}::{c}"


def _load_json(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _generate_llm_fresh_queries(
    already_searched: set[str],
    count: int = 16,
) -> list[tuple[str, str, str]]:
    """Ask flagship NVIDIA LLM to propose fresh unexplored India & Global search queries."""
    sample_used = list(already_searched)[-30:]
    prompt = (
        f"Propose {count} fresh, specific podcast search queries (half focused on India, half Global) "
        f"to discover niche high-signal shows on geopolitics, economics, manufacturing, AI, philosophy, "
        f"and foundational 'boring' systems (grids, ports, law, logistics, craft, accounting, science). "
        f"Avoid repeating these already-searched queries: {sample_used}. "
        f'Return ONLY JSON: {{"queries": [{{"term": "short 2-3 word query", "region": "india|global", '
        f'"category_slug": "geopolitics|economics|manufacturing|ai-tech|philosophy-culture|foundations"}}]}}'
    )
    try:
        res = llm_router.chat_complete(
            [
                {"role": "system", "content": "Return ONLY strict JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=1400,
        )
        parsed = llm_router._extract_json_object(res["content"])
        valid_cats = {
            "geopolitics",
            "economics",
            "manufacturing",
            "ai-tech",
            "philosophy-culture",
            "foundations",
        }
        out: list[tuple[str, str, str]] = []
        for item in parsed.get("queries", []):
            term = str(item.get("term", "")).strip()
            region = "india" if str(item.get("region", "")).lower() == "india" else "global"
            cat = str(item.get("category_slug", "foundations")).strip().lower()
            if cat not in valid_cats:
                cat = "foundations"
            if len(term) >= 4:
                out.append((term, cat, region))
        return out
    except Exception:
        return []


def expand_channel_catalog(
    *,
    min_new: int = 100,
    max_new: int = 500,
    max_queries: int = 36,
    use_llm_queries: bool = True,
    db_path: Path | None = None,
    state_file: Path | None = None,
    status_file: Path | None = None,
) -> dict[str, Any]:
    """Discover brand-new non-repeating India & Global channels (target 100–500/day)."""
    init_db(db_path)
    st_path = state_file or STATE_FILE
    stat_path = status_file or STATUS_FILE

    state_data = _load_json(st_path, {"searched": []})
    searched_set: set[str] = set(state_data.get("searched", []))

    # Load all existing deduplication keys from SQLite
    with db_session(db_path) as conn:
        existing_ext: set[str] = set()
        existing_feeds: set[str] = set()
        existing_pairs: set[str] = set()
        for r in conn.execute(
            "SELECT external_id, feed_url, name, creator FROM channel_directory"
        ).fetchall():
            existing_ext.add(r["external_id"])
            if r["feed_url"]:
                existing_feeds.add(_norm_url(r["feed_url"]))
            existing_pairs.add(_norm_key(r["name"], r["creator"]))

    # Assemble candidate unseen (term, category_slug, region, storefront) tasks
    candidate_tasks: list[tuple[str, str, str, str]] = []

    if use_llm_queries:
        for term, cat, region in _generate_llm_fresh_queries(searched_set, count=16):
            cc = "IN" if region == "india" else "US"
            sig = f"{cc}:{term.lower()}"
            if sig not in searched_set:
                candidate_tasks.append((term, cat, region, cc))

    # Interleave unseen India & Global deep niches across rotating storefronts
    india_pool: list[tuple[str, str, str, str]] = []
    for cc in INDIA_STOREFRONTS:
        for term, cat in DEEP_INDIA_NICHES:
            if f"{cc}:{term.lower()}" not in searched_set:
                india_pool.append((term, cat, "india", cc))

    global_pool: list[tuple[str, str, str, str]] = []
    for cc in GLOBAL_STOREFRONTS:
        for term, cat in DEEP_GLOBAL_NICHES:
            if f"{cc}:{term.lower()}" not in searched_set:
                global_pool.append((term, cat, "global", cc))

    for i in range(max(len(india_pool), len(global_pool))):
        if i < len(india_pool):
            candidate_tasks.append(india_pool[i])
        if i < len(global_pool):
            candidate_tasks.append(global_pool[i])
        if len(candidate_tasks) >= max_queries * 2:
            break

    added_india = 0
    added_global = 0
    queries_tried = 0
    batch_size = 6

    for idx in range(0, min(len(candidate_tasks), max_queries), batch_size):
        if added_india + added_global >= max_new:
            break
        batch = candidate_tasks[idx : idx + batch_size]
        fetched_rows: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {
                pool.submit(_fetch_itunes_query, term, cat, region, cc, 200): (term, cc)
                for term, cat, region, cc in batch
            }
            for fut in as_completed(futs):
                term, cc = futs[fut]
                searched_set.add(f"{cc}:{term.lower()}")
                queries_tried += 1
                fetched_rows.extend(fut.result() or [])

        with db_session(db_path) as conn:
            for r in fetched_rows:
                if added_india + added_global >= max_new:
                    break
                nf = _norm_url(r["feed_url"])
                nk = _norm_key(r["name"], r["creator"])
                if (
                    r["external_id"] in existing_ext
                    or (nf and nf in existing_feeds)
                    or nk in existing_pairs
                ):
                    continue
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
                if cur.rowcount > 0:
                    existing_ext.add(r["external_id"])
                    if nf:
                        existing_feeds.add(nf)
                    existing_pairs.add(nk)
                    if r["region"] == "india":
                        added_india += 1
                    else:
                        added_global += 1
        time.sleep(0.15)

    with db_session(db_path) as conn:
        totals = dict(
            conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN region = 'india' THEN 1 ELSE 0 END) AS india,
                    SUM(CASE WHEN region = 'global' THEN 1 ELSE 0 END) AS global
                FROM channel_directory
                """
            ).fetchone()
        )

    added_total = added_india + added_global
    needs_attention = added_total < min_new
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    alert_message = ""
    if needs_attention:
        alert_message = (
            f"Daily channel discovery found only {added_total} new unique channels today "
            f"(target: {min_new}–{max_new}) across {queries_tried} unexplored queries. "
            f"Catalog now has {totals['total']:,} total channels ({totals['india']:,} India, "
            f"{totals['global']:,} Global). Add new niches, regional languages, or YouTube discovery topics to keep expanding."
        )

    prev_status = _load_json(stat_path, {"history": []})
    history = list(prev_status.get("history", []))
    history.insert(
        0,
        {
            "run_at": now_iso,
            "added_total": added_total,
            "added_india": added_india,
            "added_global": added_global,
            "queries_tried": queries_tried,
            "needs_attention": needs_attention,
        },
    )
    history = history[:14]

    status_payload = {
        "last_run_at": now_iso,
        "added_today": added_total,
        "added_india": added_india,
        "added_global": added_global,
        "target_min": min_new,
        "target_max": max_new,
        "queries_tried": queries_tried,
        "total_searched_queries": len(searched_set),
        "total_channels": totals["total"] or 0,
        "total_india": totals["india"] or 0,
        "total_global": totals["global"] or 0,
        "needs_attention": needs_attention,
        "alert_message": alert_message,
        "history": history,
    }

    _save_json(st_path, {"searched": sorted(searched_set), "updated_at": now_iso})
    _save_json(stat_path, status_payload)
    return status_payload


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Discover 100-500 brand-new non-repeating channels daily.")
    parser.add_argument("--min-new", type=int, default=100, help="Alert threshold for minimum new channels")
    parser.add_argument("--max-new", type=int, default=500, help="Maximum new channels to add in one daily run")
    parser.add_argument("--max-queries", type=int, default=36, help="Max fresh queries to scan")
    parser.add_argument("--no-llm", action="store_true", help="Skip LLM fresh query ideation")
    args = parser.parse_args()

    res = expand_channel_catalog(
        min_new=args.min_new,
        max_new=args.max_new,
        max_queries=args.max_queries,
        use_llm_queries=not args.no_llm,
    )
    print(json.dumps(res, indent=2))
