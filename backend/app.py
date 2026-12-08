"""FastAPI application for Kosh — India-first Knowledge Engine & Reader."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import llm_router, repository as repo
from backend.models import (
    AskRequest,
    DigestCompileRequest,
    EntryCreate,
    EntryUpdate,
    NoteCreate,
    NoteUpdate,
    SourceCreate,
    SourceUpdate,
    SummarizeRequest,
)
from backend.seed import seed_if_empty

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed_if_empty()
    yield


app = FastAPI(
    title="Kosh — Knowledge Place",
    description="India-first podcast, speech, and deep-ideas knowledge database and reader.",
    version="0.1.0",
    lifespan=lifespan,
)


# ---------- Health & Overview ----------


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "kosh-knowledge-engine"}


@app.get("/api/stats")
def get_stats() -> dict[str, Any]:
    return repo.get_stats()


@app.get("/api/categories")
def list_categories() -> list[dict[str, Any]]:
    return repo.list_categories()


# ---------- Entries ----------


@app.get("/api/entries")
def list_entries(
    q: str | None = Query(default=None, description="Full-text search query"),
    region: str | None = Query(default=None),
    category: str | None = Query(default=None),
    media_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    source_id: int | None = Query(default=None),
    bookmarked: bool | None = Query(default=None),
    unread: bool | None = Query(default=None),
    tag: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    if q and q.strip():
        return repo.search_entries(q.strip(), region=region, category=category, limit=limit)
    return repo.list_entries(
        region=region,
        category=category,
        media_type=media_type,
        status=status,
        source_id=source_id,
        bookmarked=bookmarked,
        unread=unread,
        tag=tag,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@app.get("/api/entries/{entry_id}")
def get_entry(entry_id: int) -> dict[str, Any]:
    entry = repo.get_entry(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    return entry


@app.post("/api/entries", status_code=201)
def create_entry(payload: EntryCreate) -> dict[str, Any]:
    return repo.create_entry(payload)


@app.patch("/api/entries/{entry_id}")
def update_entry(entry_id: int, payload: EntryUpdate) -> dict[str, Any]:
    updated = repo.update_entry(entry_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Entry not found")
    return updated


@app.delete("/api/entries/{entry_id}")
def delete_entry(entry_id: int) -> dict[str, bool]:
    deleted = repo.delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"deleted": True}


# ---------- Sources & Discovery Rules ----------


@app.get("/api/sources")
def list_sources(
    source_type: str | None = Query(default=None),
    region: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    return repo.list_sources(source_type=source_type, region=region)


@app.post("/api/sources", status_code=201)
def create_source(payload: SourceCreate) -> dict[str, Any]:
    return repo.create_source(payload)


@app.patch("/api/sources/{source_id}")
def update_source(source_id: int, payload: SourceUpdate) -> dict[str, Any]:
    updated = repo.update_source(source_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Source not found")
    return updated


@app.delete("/api/sources/{source_id}")
def delete_source(source_id: int) -> dict[str, bool]:
    deleted = repo.delete_source(source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found")
    return {"deleted": True}


# ---------- Notes & Highlights ----------


@app.get("/api/notes")
def list_notes(
    entry_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    return repo.list_notes(entry_id=entry_id, query=q)


@app.post("/api/notes", status_code=201)
def create_note(payload: NoteCreate) -> dict[str, Any]:
    if not payload.highlight_text.strip() and not payload.note_text.strip():
        raise HTTPException(
            status_code=400, detail="Provide highlight_text or note_text."
        )
    created = repo.create_note(payload)
    if not created:
        raise HTTPException(status_code=404, detail="Target entry not found")
    return created


@app.patch("/api/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdate) -> dict[str, Any]:
    updated = repo.update_note(note_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Note not found")
    return updated


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int) -> dict[str, bool]:
    deleted = repo.delete_note(note_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"deleted": True}


# ---------- Daily Digest ----------


@app.get("/api/digest")
def get_digest() -> dict[str, Any]:
    digest = repo.get_latest_digest()
    if not digest:
        digest = repo.compile_digest(DigestCompileRequest())
    return digest


@app.post("/api/digest/compile")
def compile_digest(payload: DigestCompileRequest) -> dict[str, Any]:
    return repo.compile_digest(payload)


# ---------- Emerging Patterns & 10,000-Channel Radar ----------


@app.get("/api/patterns")
def get_patterns() -> dict[str, Any]:
    from backend.site_exporter import get_latest_patterns

    return get_latest_patterns() or {}


@app.get("/api/channels/stats")
def get_channels_stats() -> dict[str, Any]:
    from backend.site_exporter import get_channel_directory_stats

    return get_channel_directory_stats()


@app.get("/api/channels")
def list_channels(
    region: str | None = Query(default=None),
    category: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    tier: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    from backend.db import db_session

    clauses: list[str] = []
    params: list[Any] = []
    use_fts = bool(q and q.strip())
    if use_fts:
        import re

        tokens = re.findall(r"[A-Za-z0-9_]+", q.strip())
        if tokens:
            clauses.append("channels_fts MATCH ?")
            params.append(" AND ".join(f'"{t}"*' for t in tokens[:6]))
        else:
            use_fts = False

    if region in ("india", "global"):
        clauses.append("d.region = ?")
        params.append(region)
    if category and category != "all":
        clauses.append("d.category_slug = ?")
        params.append(category)
    if platform in ("youtube", "podcast_rss"):
        clauses.append("d.platform = ?")
        params.append(platform)
    if tier in ("tier1_core", "tier2_radar", "tier3_directory"):
        clauses.append("d.tier = ?")
        params.append(tier)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    from_sql = (
        "FROM channels_fts JOIN channel_directory d ON d.id = channels_fts.rowid"
        if use_fts
        else "FROM channel_directory d"
    )

    with db_session() as conn:
        total = conn.execute(f"SELECT COUNT(*) {from_sql} {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT d.id, d.platform, d.name, d.creator, d.url, d.feed_url,
                   d.region, d.category_slug, d.sub_niche, d.tier,
                   d.signal_score, d.episode_count, d.is_tracked
            {from_sql}
            {where_sql}
            ORDER BY
                CASE WHEN d.platform = 'youtube' THEN 0 ELSE 1 END,
                d.signal_score DESC,
                d.episode_count DESC,
                d.name ASC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": [dict(r) for r in rows],
    }


# ---------- Free Open-Model AI (NVIDIA / OpenRouter / Groq / Mistral / Ollama) ----------


@app.get("/api/ai/status")
def ai_status() -> dict[str, Any]:
    return llm_router.get_provider_status()


@app.post("/api/entries/{entry_id}/summarize")
def ai_summarize_entry(entry_id: int, payload: SummarizeRequest) -> dict[str, Any]:
    entry = repo.get_entry(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    source_text = (entry.get("transcript_text") or "").strip() or (
        entry.get("summary_markdown") or ""
    ).strip()
    if not source_text:
        raise HTTPException(
            status_code=400,
            detail="Add a transcript or notes to this entry before summarizing.",
        )
    try:
        summary = llm_router.summarize_transcript(
            title=entry["title"],
            speaker=entry.get("speaker", ""),
            transcript_text=source_text,
            region=entry.get("region", "india"),
            category_name=entry.get("category_name") or "",
            preferred_provider=payload.provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    updated = repo.update_entry(
        entry_id,
        EntryUpdate(
            tldr=summary["tldr"],
            summary_markdown=summary["summary_markdown"],
            key_takeaways=summary["key_takeaways"],
            mental_models=summary["mental_models"],
            contrarian_takes=summary["contrarian_takes"],
            tags=summary["tags"] or entry.get("tags", []),
            status="summarized",
        ),
    )
    return {
        "provider": summary["provider"],
        "model": summary["model"],
        "entry": updated,
    }


@app.post("/api/entries/{entry_id}/ask")
def ai_ask_entry(entry_id: int, payload: AskRequest) -> dict[str, Any]:
    entry = repo.get_entry(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    context = "\n\n".join(
        part
        for part in [
            f"Title: {entry['title']}",
            f"Speaker: {entry.get('speaker', '')} ({entry.get('organization', '')})",
            f"TL;DR: {entry.get('tldr', '')}",
            "Key Takeaways:\n- " + "\n- ".join(entry.get("key_takeaways", []))
            if entry.get("key_takeaways")
            else "",
            "Mental Models:\n- " + "\n- ".join(entry.get("mental_models", []))
            if entry.get("mental_models")
            else "",
            f"Summary:\n{entry.get('summary_markdown', '')}",
            f"Transcript:\n{entry.get('transcript_text', '')}",
        ]
        if part.strip()
    )
    try:
        return llm_router.ask_knowledge_context(
            question=payload.question,
            context_text=context,
            preferred_provider=payload.provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/library/ask")
def ai_ask_library(payload: AskRequest) -> dict[str, Any]:
    matches = repo.search_entries(payload.question, limit=4)
    if not matches:
        matches = repo.list_entries(limit=4)
    chunks = []
    for item in matches:
        full = repo.get_entry(item["id"]) or item
        chunks.append(
            f"## {full['title']} ({full.get('speaker', '')}, {full.get('region', '').upper()})\n"
            f"TL;DR: {full.get('tldr', '')}\n"
            f"Key Takeaways: {'; '.join(full.get('key_takeaways', []))}\n"
            f"Mental Models: {'; '.join(full.get('mental_models', []))}\n"
            f"Excerpt: {(full.get('transcript_text') or '')[:1500]}"
        )
    try:
        result = llm_router.ask_knowledge_context(
            question=payload.question,
            context_text="\n\n---\n\n".join(chunks),
            preferred_provider=payload.provider,
        )
        result["sources"] = [
            {"id": m["id"], "title": m["title"], "region": m["region"]} for m in matches
        ]
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ---------- Static Editorial Frontend ----------

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend not built yet")
    return FileResponse(index_file)
