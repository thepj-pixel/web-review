# Kosh — Knowledge Place

> *Learning the boring things to make beautiful work.*

An India-first, global-lens knowledge engine that tracks **5,000 India + 5,000 Global** podcasts & channels, filters out noise to pick **only the truly intriguing, pattern-revealing talks**, pulls real transcripts, summarizes them using **flagship free open models (NVIDIA Nemotron 3 Ultra 550B / Nemotron 3.5 Super 120B / GLM 5.3 / OpenRouter Free / Groq 120B / Ollama)**, and auto-publishes a clean editorial web app to **GitHub Pages** every day.

## Live Web App (GitHub Pages)

Once GitHub Pages is enabled for `main` → `/docs`, open Kosh from any phone or browser at:

- **`https://thepj-pixel.github.io/web-review/`**

## Architecture

1. **10,000-Channel Free Harvester (`backend/channel_harvester.py`)**
   - Populates SQLite `channel_directory` (with FTS5 full-text search) with **5,000 verified India** + **5,000 verified Global** YouTube Atom feeds & Podcast RSS feeds across Geopolitics, Economics & Davos, Manufacturing & Supply Chains, AI & Deep Tech, Philosophy & Culture, and Foundational Learning.
2. **Intrigue Filter, Real Transcripts & Pattern Engine (`backend/discovery_engine.py`)**
   - Never wastes tokens summarizing every random upload.
   - Scans priority feeds (`feedparser`), uses **NVIDIA Nemotron 3 Ultra 550B** to rank candidates on intellectual depth & intrigue, pulls real YouTube captions (`youtube-transcript-api`) for the standout picks, generates structured briefs (TL;DR, Key Takeaways, Mental Models, Contrarian Takes, Quotes), and synthesizes daily **Cross-Talk Emerging Patterns**.
3. **Flagship Free Open-Model Router (`backend/llm_router.py`)**
   - Automatic fallback chain (Google disabled by default via `ENABLE_GOOGLE_AI=false`):
     1. **NVIDIA NIM**: `nvidia/nemotron-3-ultra-550b-a55b` (550B flagship)
     2. **NVIDIA NIM Backup**: `nvidia/nemotron-3.5-super-vl-120b-a12b` (120B flagship)
     3. **OpenRouter Free Lane**: `nvidia/nemotron-3-ultra-550b-a55b:free`
     4. **Groq Free Tier**: `openai/gpt-oss-120b`
     5. **NVIDIA GLM 5.3**: `z-ai/glm-5.3-flash`
     6. **Mistral Free** / **Ollama Local**
4. **Dual-Mode Editorial Reader & Topic Chat (`frontend/` & `docs/`)**
   - Works both as a **static zero-server GitHub Pages web app** (`docs/` exported via `backend/site_exporter.py`) and as a **live FastAPI + SQLite app** (`./run.sh`).
   - Includes **Topic Chat** (chat across any topic in your library) + **Chat About This Talk** inside every brief, **one-click Copy Summary (Markdown) / Copy TL;DR / Copy Transcript / Download `.md` / Share Link**, and reading font-size controls (`A−` / `A+`).
5. **Hands-Free GitHub Actions Schedules**
   - **Every 2 hours (`.github/workflows/daily_update.yml`):** Hydrates SQLite from `docs/data/`, scans rotating priority feeds, filters genuinely intriguing talks via NVIDIA Nemotron 3 Ultra 550B, pulls transcripts, refreshes Emerging Patterns, and publishes to GitHub Pages.
   - **Once daily (`.github/workflows/daily_channel_expand.yml`):** Searches unexplored sub-niches to add **+100 to +500 brand-new non-repeating India & Global channels** each day. If fewer than 100 new channels can be found, displays an alert banner in the web app and opens a GitHub Issue notification automatically.

## Local Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env  # add your free NVIDIA / OpenRouter / Groq keys
python3 -m backend.channel_harvester --india 5000 --global 5000
python3 -m backend.discovery_engine --feeds 24 --top 5
python3 -m backend.site_exporter
./run.sh
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
