"""Pydantic models for Kosh Knowledge Engine API."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

RegionType = Literal["india", "global"]
MediaType = Literal["podcast", "speech", "clip", "lecture", "interview"]
EntryStatus = Literal["queued", "transcribed", "summarized", "failed"]
SourceType = Literal[
    "youtube_channel", "podcast_rss", "event_feed", "keyword_watch", "manual"
]


class QuoteItem(BaseModel):
    quote: str
    speaker: str = ""
    timestamp_sec: int | None = None


class ChapterItem(BaseModel):
    title: str
    timestamp_sec: int = 0
    summary: str = ""


class TranscriptSegment(BaseModel):
    start: int = 0
    duration: int = 0
    text: str


class EntryCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=300)
    speaker: str = ""
    organization: str = ""
    url: str = ""
    source_id: int | None = None
    media_type: MediaType = "podcast"
    region: RegionType = "india"
    category_slug: str = "foundations"
    published_at: str | None = None
    duration_seconds: int = Field(default=0, ge=0)
    tldr: str = ""
    summary_markdown: str = ""
    key_takeaways: list[str] = Field(default_factory=list)
    mental_models: list[str] = Field(default_factory=list)
    contrarian_takes: list[str] = Field(default_factory=list)
    notable_quotes: list[QuoteItem] = Field(default_factory=list)
    chapters: list[ChapterItem] = Field(default_factory=list)
    transcript_text: str = ""
    transcript_segments: list[TranscriptSegment] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    status: EntryStatus | None = None


class EntryUpdate(BaseModel):
    title: str | None = None
    speaker: str | None = None
    organization: str | None = None
    url: str | None = None
    media_type: MediaType | None = None
    region: RegionType | None = None
    category_slug: str | None = None
    tldr: str | None = None
    summary_markdown: str | None = None
    key_takeaways: list[str] | None = None
    mental_models: list[str] | None = None
    contrarian_takes: list[str] | None = None
    tags: list[str] | None = None
    transcript_text: str | None = None
    is_read: bool | None = None
    is_bookmarked: bool | None = None
    is_featured_digest: bool | None = None
    status: EntryStatus | None = None


class SourceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    source_type: SourceType = "youtube_channel"
    url: str = ""
    channel_id: str = ""
    feed_url: str = ""
    region: RegionType = "india"
    category_slug: str = "foundations"
    keywords: list[str] = Field(default_factory=list)
    description: str = ""


class SourceUpdate(BaseModel):
    name: str | None = None
    url: str | None = None
    feed_url: str | None = None
    region: RegionType | None = None
    category_slug: str | None = None
    keywords: list[str] | None = None
    description: str | None = None
    is_active: bool | None = None


class NoteCreate(BaseModel):
    entry_id: int
    highlight_text: str = ""
    note_text: str = ""
    timestamp_sec: int | None = None
    tags: list[str] = Field(default_factory=list)


class NoteUpdate(BaseModel):
    highlight_text: str | None = None
    note_text: str | None = None
    timestamp_sec: int | None = None
    tags: list[str] | None = None


class DigestCompileRequest(BaseModel):
    digest_date: str | None = None
    title: str | None = None
    max_entries: int = Field(default=5, ge=1, le=12)
    region: Literal["all", "india", "global"] = "all"


class SummarizeRequest(BaseModel):
    provider: str | None = None


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1200)
    provider: str | None = None


def safe_json_loads(raw: str | None, fallback: Any) -> Any:
    import json

    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return fallback
