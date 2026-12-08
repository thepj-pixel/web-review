/**
 * Kosh — Editorial Knowledge Place Frontend
 * Dual-mode ES6 client:
 *   - Server mode: FastAPI + SQLite FTS5 + NVIDIA 550B / OpenRouter / Groq (`/api/...`)
 *   - Static mode: GitHub Pages (`./data/*.json`) + localStorage notes/bookmarks
 *                  + optional browser-only OpenRouter/Groq key for live Topic & Talk Chat
 */

const FONT_SIZES = ["sm", "md", "lg", "xl"];

const BROWSER_PROVIDERS = {
  openrouter: {
    label: "OpenRouter Free (Nemotron 3 Ultra 550B)",
    url: "https://openrouter.ai/api/v1/chat/completions",
    model: "nvidia/nemotron-3-ultra-550b-a55b:free",
    placeholder: "sk-or-v1-...",
  },
  openrouter_fast: {
    label: "OpenRouter Free (Nemotron 3.5 Lightning)",
    url: "https://openrouter.ai/api/v1/chat/completions",
    model: "nvidia/nemotron-3.5-lightning:free",
    placeholder: "sk-or-v1-...",
  },
  groq: {
    label: "Groq Free (GPT-OSS 120B — Ultra Fast)",
    url: "https://api.groq.com/openai/v1/chat/completions",
    model: "openai/gpt-oss-120b",
    placeholder: "gsk_...",
  },
};

const state = {
  mode: "server", // "server" | "static"
  view: "brief", // brief | patterns | chat | feed | radar | reader | sources | library
  previousView: "brief",
  region: "all", // all | india | global
  category: "all",
  mediaType: "all",
  statusFilter: "all", // all | unread | bookmarked
  sort: "newest",
  searchQuery: "",
  tagFilter: "",
  sourceTypeFilter: "all",
  libraryTab: "bookmarks", // bookmarks | notes
  notesQuery: "",
  readerTab: "brief", // brief | transcript | ask | notes
  readerFont: localStorage.getItem("kosh_reader_font") || "md",
  transcriptFilter: "",
  currentEntryId: null,
  currentEntry: null,
  // Chat (multi-turn per entry + global topic chat)
  aiStatus: null,
  selectedProvider: "",
  aiLoading: false,
  entryChats: {}, // { [entryId]: [{role, content, meta}] }
  topicChatCategory: "all",
  topicChatRegion: "all",
  topicChatMessages: [],
  topicChatSources: [],
  // Radar (10K+ channel directory)
  radarRegion: "india",
  radarCategory: "all",
  radarPlatform: "all",
  radarTier: "all",
  radarQuery: "",
  radarPage: 0,
  radarPageSize: 60,
  radarTotal: 0,
  radarItems: [],
  radarStats: null,
  discoveryStatus: null,
  // Data
  categories: [],
  stats: null,
  digest: null,
  patterns: null,
  entries: [],
  sources: [],
  notes: [],
};

const staticCache = {
  entries: null,
  sources: null,
  notes: null,
  channelsIndia: null,
  channelsGlobal: null,
  entryDetails: new Map(),
};

function loadLocal(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveLocal(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // ignore storage quota errors
  }
}

const localPrefs = {
  flags: loadLocal("kosh_entry_flags_v1", {}),
  notes: loadLocal("kosh_local_notes_v1", []),
  customEntries: loadLocal("kosh_local_entries_v1", []),
  customSources: loadLocal("kosh_local_sources_v1", []),
  browserAI: loadLocal("kosh_browser_ai_v1", { provider: "groq", apiKey: "" }),
};

function applyLocalFlags(entry) {
  const f = localPrefs.flags[entry.id];
  if (!f) return entry;
  return {
    ...entry,
    is_read: f.is_read ?? entry.is_read,
    is_bookmarked: f.is_bookmarked ?? entry.is_bookmarked,
  };
}

// ---------- Network Layer ----------

async function fetchJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err.detail) detail = typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json();
}

async function detectMode() {
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      if (data && data.status === "ok") {
        state.mode = "server";
        return;
      }
    }
  } catch {
    // static GitHub Pages mode
  }
  state.mode = "static";
}

async function getStaticEntries() {
  if (!staticCache.entries) {
    const raw = await fetchJson("./data/entries.json");
    staticCache.entries = Array.isArray(raw) ? raw : [];
  }
  return [...localPrefs.customEntries, ...staticCache.entries].map(applyLocalFlags);
}

async function getStaticChannels(region) {
  const unpack = (arr) =>
    arr.map((c) => ({
      id: c.id,
      platform: c.p === "yt" ? "youtube" : "podcast_rss",
      name: c.n,
      creator: c.c,
      url: c.u,
      feed_url: c.f,
      region: c.r,
      category_slug: c.cat,
      sub_niche: c.sub,
      tier: c.t,
      signal_score: c.s,
      episode_count: c.ep,
    }));

  if (region === "india") {
    if (!staticCache.channelsIndia) {
      staticCache.channelsIndia = unpack(await fetchJson("./data/channels_india.json"));
    }
    return staticCache.channelsIndia;
  }
  if (region === "global") {
    if (!staticCache.channelsGlobal) {
      staticCache.channelsGlobal = unpack(await fetchJson("./data/channels_global.json"));
    }
    return staticCache.channelsGlobal;
  }
  const [ind, glb] = await Promise.all([
    getStaticChannels("india"),
    getStaticChannels("global"),
  ]);
  return [...ind, ...glb];
}

// ---------- Formatting, Clipboard & Export Helpers ----------

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function sanitizeSnippet(raw) {
  const safe = escapeHtml(raw);
  return safe
    .replace(/&lt;mark&gt;/g, "<mark>")
    .replace(/&lt;\/mark&gt;/g, "</mark>")
    .replace(/\s+([.,;:!?])/g, "$1");
}

function pluralize(count, singular, plural) {
  return `${Number(count).toLocaleString()} ${count === 1 ? singular : plural}`;
}

function formatDuration(seconds) {
  const s = Number(seconds) || 0;
  if (s <= 0) return "—";
  const hrs = Math.floor(s / 3600);
  const mins = Math.round((s % 3600) / 60);
  if (hrs > 0) return `${hrs}h ${mins}m`;
  return `${mins} min`;
}

function formatTimestamp(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return "";
  const total = Math.max(0, Math.floor(Number(seconds)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

function formatDate(iso) {
  if (!iso) return "";
  const parts = String(iso).slice(0, 10).split("-");
  if (parts.length !== 3) return iso;
  const dt = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  return dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

function formatDateTimeShort(iso) {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function renderMarkdown(md) {
  if (!md || !md.trim()) return "";
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let inUl = false;
  let inOl = false;

  const formatInline = (text) =>
    escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`(.+?)`/g, "<code>$1</code>");

  const closeLists = () => {
    if (inUl) { html.push("</ul>"); inUl = false; }
    if (inOl) { html.push("</ol>"); inOl = false; }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) { closeLists(); continue; }
    if (line.startsWith("### ")) { closeLists(); html.push(`<h3>${formatInline(line.slice(4))}</h3>`); }
    else if (line.startsWith("## ")) { closeLists(); html.push(`<h3>${formatInline(line.slice(3))}</h3>`); }
    else if (/^[-*]\s+/.test(line)) {
      if (inOl) { html.push("</ol>"); inOl = false; }
      if (!inUl) { html.push("<ul>"); inUl = true; }
      html.push(`<li>${formatInline(line.replace(/^[-*]\s+/, ""))}</li>`);
    } else if (/^\d+\.\s+/.test(line)) {
      if (inUl) { html.push("</ul>"); inUl = false; }
      if (!inOl) { html.push("<ol>"); inOl = true; }
      html.push(`<li>${formatInline(line.replace(/^\d+\.\s+/, ""))}</li>`);
    } else {
      closeLists();
      html.push(`<p>${formatInline(line)}</p>`);
    }
  }
  closeLists();
  return html.join("\n");
}

async function copyText(text, successMsg = "Copied to clipboard.") {
  try {
    await navigator.clipboard.writeText(text);
    showToast(successMsg);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    showToast(successMsg);
  }
}

function buildSummaryMarkdown(entry, { includeNotes = false } = {}) {
  const lines = [
    `# ${entry.title}`,
    "",
    `- **Speaker / Show:** ${[entry.speaker, entry.organization].filter(Boolean).join(" — ") || "—"}`,
    `- **Region & Topic:** ${entry.region === "india" ? "India Focus" : "Global Lens"} · ${entry.category_name || categoryNameBySlug(entry.category_slug)}`,
    `- **Published:** ${entry.published_at || "—"} · ${formatDuration(entry.duration_seconds)} talk (${entry.read_time_minutes} min read)`,
    entry.url ? `- **Original Source:** ${entry.url}` : "",
    "",
  ].filter((x) => x !== "");

  if (entry.tldr) {
    lines.push("## TL;DR", "", entry.tldr, "");
  }
  if (entry.key_takeaways?.length) {
    lines.push("## Key Takeaways", "", ...entry.key_takeaways.map((t) => `- ${t}`), "");
  }
  if (entry.mental_models?.length) {
    lines.push("## Mental Models & Boring Fundamentals", "", ...entry.mental_models.map((m) => `- ${m}`), "");
  }
  if (entry.contrarian_takes?.length) {
    lines.push("## Contrarian Takes", "", ...entry.contrarian_takes.map((c) => `- ${c}`), "");
  }
  if (entry.summary_markdown) {
    lines.push("## Deep-Dive Brief", "", entry.summary_markdown, "");
  }
  if (entry.notable_quotes?.length) {
    lines.push(
      "## Notable Quotes",
      "",
      ...entry.notable_quotes.map((q) => `> “${q.quote}” — ${q.speaker || entry.speaker || "Speaker"}`),
      ""
    );
  }
  if (includeNotes && entry.notes?.length) {
    lines.push(
      "## My Notes & Highlights",
      "",
      ...entry.notes.map((n) =>
        [
          n.highlight_text ? `> “${n.highlight_text}”` : "",
          n.note_text ? `- ${n.note_text}` : "",
        ]
          .filter(Boolean)
          .join("\n")
      ),
      ""
    );
  }
  return lines.join("\n").trim() + "\n";
}

function downloadMarkdown(filename, content) {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  showToast(`Downloaded ${filename}`);
}

function sourceTypeLabel(type) {
  return {
    youtube_channel: "YouTube Channel",
    podcast_rss: "Podcast RSS",
    event_feed: "Event / Forum",
    keyword_watch: "Daily Keyword Watch",
    manual: "Manual",
  }[type] || type;
}

function mediaTypeLabel(type) {
  return {
    podcast: "Podcast",
    speech: "Speech",
    lecture: "Lecture",
    interview: "Interview",
    clip: "Clip",
  }[type] || type;
}

function categoryNameBySlug(slug) {
  return state.categories.find((c) => c.slug === slug)?.name || slug || "General";
}

let toastTimer = null;
function showToast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2800);
}

// ---------- Direct Browser AI Chat (OpenRouter Free / Groq Free) ----------

async function callBrowserLLM(messages) {
  const cfg = localPrefs.browserAI || {};
  const spec = BROWSER_PROVIDERS[cfg.provider] || BROWSER_PROVIDERS.groq;
  const key = (cfg.apiKey || "").trim();
  if (!key) {
    throw new Error(
      "Paste your free OpenRouter or Groq API key in the bar above (stored only in your browser) to chat live on GitHub Pages."
    );
  }
  const headers = {
    "Content-Type": "application/json",
    Authorization: `Bearer ${key}`,
  };
  if (cfg.provider?.startsWith("openrouter")) {
    headers["HTTP-Referer"] = window.location.href;
    headers["X-Title"] = "Kosh Knowledge Place";
  }
  const res = await fetch(spec.url, {
    method: "POST",
    headers,
    body: JSON.stringify({
      model: spec.model,
      messages,
      temperature: 0.3,
      max_tokens: 1600,
    }),
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(`${spec.label} error (HTTP ${res.status}): ${errText.slice(0, 140)}`);
  }
  const data = await res.json();
  const content = data?.choices?.[0]?.message?.content?.trim();
  if (!content) throw new Error("Empty model reply — try asking again or switching provider.");
  return { answer: content, provider_label: spec.label, model: spec.model };
}

function buildEntryContextText(entry) {
  return [
    `Title: ${entry.title}`,
    `Speaker: ${entry.speaker || "Unknown"} (${entry.organization || ""})`,
    `Region: ${entry.region} | Category: ${entry.category_name || categoryNameBySlug(entry.category_slug)}`,
    entry.tldr ? `TL;DR: ${entry.tldr}` : "",
    entry.key_takeaways?.length ? `Key Takeaways:\n- ${entry.key_takeaways.join("\n- ")}` : "",
    entry.mental_models?.length ? `Mental Models:\n- ${entry.mental_models.join("\n- ")}` : "",
    entry.contrarian_takes?.length ? `Contrarian Takes:\n- ${entry.contrarian_takes.join("\n- ")}` : "",
    entry.summary_markdown ? `Deep-Dive Summary:\n${entry.summary_markdown}` : "",
    entry.transcript_text ? `Transcript:\n${entry.transcript_text.slice(0, 12000)}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

// ---------- Theme & Hash Routing ----------

function initTheme() {
  applyTheme(localStorage.getItem("kosh_theme") || "light");
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("kosh_theme", theme);
  const label = document.getElementById("theme-toggle-label");
  if (label) label.textContent = theme === "dark" ? "Light Paper" : "Dark Paper";
}

function toggleTheme() {
  applyTheme((document.documentElement.getAttribute("data-theme") || "light") === "dark" ? "light" : "dark");
}

function syncHashFromState() {
  const target =
    state.view === "reader" && state.currentEntryId
      ? `#entry/${state.currentEntryId}`
      : `#${state.view}`;
  if (window.location.hash !== target) {
    history.replaceState(null, "", target);
  }
}

function applyHashToState() {
  const hash = (window.location.hash || "").replace(/^#/, "");
  if (!hash) return;
  if (hash.startsWith("entry/")) {
    const id = Number(hash.slice(6));
    if (id) {
      state.currentEntryId = id;
      state.view = "reader";
    }
    return;
  }
  const valid = ["brief", "patterns", "chat", "feed", "radar", "sources", "library"];
  if (valid.includes(hash)) {
    state.view = hash;
    state.currentEntryId = null;
  }
}

// ---------- Unified Data Loaders ----------

async function refreshMetadata() {
  if (state.mode === "server") {
    const [categories, stats, aiStatus, radarStats, patterns] = await Promise.all([
      fetchJson("/api/categories"),
      fetchJson("/api/stats"),
      fetchJson("/api/ai/status").catch(() => null),
      fetchJson("/api/channels/stats").catch(() => null),
      fetchJson("/api/patterns").catch(() => null),
    ]);
    state.categories = categories;
    state.stats = stats;
    state.aiStatus = aiStatus;
    state.radarStats = radarStats;
    state.patterns = patterns;
    state.discoveryStatus = await fetchJson("/static/../docs/data/discovery_status.json").catch(() => null);
  } else {
    const [categories, stats, radarStats, patterns, discStatus] = await Promise.all([
      fetchJson("./data/categories.json"),
      fetchJson("./data/stats.json"),
      fetchJson("./data/channels_stats.json").catch(() => null),
      fetchJson("./data/patterns.json").catch(() => null),
      fetchJson("./data/discovery_status.json").catch(() => null),
    ]);
    const allEntries = await getStaticEntries();
    state.categories = categories;
    state.stats = {
      ...stats,
      total_entries: allEntries.length,
      unread_entries: allEntries.filter((e) => !e.is_read).length,
      bookmarked_entries: allEntries.filter((e) => e.is_bookmarked).length,
      total_notes: (stats.total_notes || 0) + localPrefs.notes.length,
    };
    state.radarStats = radarStats || stats.channel_directory || null;
    state.patterns = patterns;
    state.discoveryStatus = discStatus;
    state.aiStatus = null;
  }
  renderSidebarMetadata();
  populateModalCategorySelects();
}

function searchStaticEntries(allEntries, query) {
  const q = query.trim().toLowerCase();
  if (!q) return allEntries;
  const tokens = q.split(/\s+/).filter((t) => t.length >= 2);
  const scored = [];
  for (const e of allEntries) {
    const fields = [
      e.title,
      e.speaker,
      e.organization,
      e.tldr,
      ...(e.key_takeaways || []),
      ...(e.mental_models || []),
      ...(e.tags || []),
      e.transcript_preview || "",
    ].filter(Boolean);
    const haystack = fields.join(" ").toLowerCase();
    let score = 0;
    if (haystack.includes(q)) score += 5;
    for (const tok of tokens) {
      if (haystack.includes(tok)) score += 1;
    }
    if (score > 0) {
      let snippet = "";
      for (const f of fields) {
        const idx = f.toLowerCase().indexOf(tokens[0] || q);
        if (idx !== -1) {
          const start = Math.max(0, idx - 50);
          const end = Math.min(f.length, idx + 110);
          const raw = (start > 0 ? "… " : "") + f.slice(start, end) + (end < f.length ? " …" : "");
          const re = new RegExp(`(${(tokens[0] || q).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "ig");
          snippet = escapeHtml(raw).replace(re, "<mark>$1</mark>");
          break;
        }
      }
      scored.push({ entry: { ...e, match_snippet: snippet }, score });
    }
  }
  scored.sort((a, b) => b.score - a.score);
  return scored.map((s) => s.entry);
}

async function loadCurrentView() {
  const main = document.getElementById("main-content");
  syncHashFromState();
  try {
    if (state.view === "brief") {
      if (state.mode === "server") {
        state.digest = await fetchJson("/api/digest");
      } else {
        const d = await fetchJson("./data/digest.json");
        state.digest = { ...d, entries: (d.entries || []).map(applyLocalFlags) };
      }
      renderBriefView();
    } else if (state.view === "patterns") {
      state.patterns =
        state.mode === "server"
          ? await fetchJson("/api/patterns")
          : await fetchJson("./data/patterns.json");
      renderPatternsView();
    } else if (state.view === "chat") {
      if (state.mode === "static") await getStaticEntries();
      renderTopicChatView();
    } else if (state.view === "feed") {
      if (state.mode === "server") {
        const params = new URLSearchParams();
        if (state.searchQuery.trim()) params.set("q", state.searchQuery.trim());
        if (state.region !== "all") params.set("region", state.region);
        if (state.category !== "all") params.set("category", state.category);
        if (state.mediaType !== "all") params.set("media_type", state.mediaType);
        if (state.statusFilter === "unread") params.set("unread", "true");
        if (state.statusFilter === "bookmarked") params.set("bookmarked", "true");
        if (state.tagFilter) params.set("tag", state.tagFilter);
        params.set("sort", state.sort);
        state.entries = await fetchJson(`/api/entries?${params.toString()}`);
      } else {
        let list = await getStaticEntries();
        if (state.searchQuery.trim()) list = searchStaticEntries(list, state.searchQuery);
        if (state.region !== "all") list = list.filter((e) => e.region === state.region);
        if (state.category !== "all") list = list.filter((e) => e.category_slug === state.category);
        if (state.mediaType !== "all") list = list.filter((e) => e.media_type === state.mediaType);
        if (state.statusFilter === "unread") list = list.filter((e) => !e.is_read);
        if (state.statusFilter === "bookmarked") list = list.filter((e) => e.is_bookmarked);
        if (state.tagFilter) list = list.filter((e) => (e.tags || []).includes(state.tagFilter));
        if (state.sort === "shortest") list.sort((a, b) => a.read_time_minutes - b.read_time_minutes);
        else if (state.sort === "longest") list.sort((a, b) => b.duration_seconds - a.duration_seconds);
        else list.sort((a, b) => String(b.published_at).localeCompare(String(a.published_at)));
        state.entries = list;
      }
      renderFeedView();
    } else if (state.view === "radar") {
      const offset = state.radarPage * state.radarPageSize;
      if (state.mode === "server") {
        const params = new URLSearchParams({ limit: String(state.radarPageSize), offset: String(offset) });
        if (state.radarRegion !== "all") params.set("region", state.radarRegion);
        if (state.radarCategory !== "all") params.set("category", state.radarCategory);
        if (state.radarPlatform !== "all") params.set("platform", state.radarPlatform);
        if (state.radarTier !== "all") params.set("tier", state.radarTier);
        if (state.radarQuery.trim()) params.set("q", state.radarQuery.trim());
        const res = await fetchJson(`/api/channels?${params.toString()}`);
        state.radarTotal = res.total;
        state.radarItems = res.items;
      } else {
        let rows = await getStaticChannels(state.radarRegion);
        if (state.radarCategory !== "all") rows = rows.filter((c) => c.category_slug === state.radarCategory);
        if (state.radarPlatform !== "all") rows = rows.filter((c) => c.platform === state.radarPlatform);
        if (state.radarTier !== "all") rows = rows.filter((c) => c.tier === state.radarTier);
        const q = state.radarQuery.trim().toLowerCase();
        if (q) {
          rows = rows.filter(
            (c) =>
              c.name.toLowerCase().includes(q) ||
              (c.creator || "").toLowerCase().includes(q) ||
              (c.sub_niche || "").toLowerCase().includes(q)
          );
        }
        state.radarTotal = rows.length;
        state.radarItems = rows.slice(offset, offset + state.radarPageSize);
      }
      renderRadarView();
    } else if (state.view === "reader" && state.currentEntryId) {
      if (state.mode === "server") {
        state.currentEntry = await fetchJson(`/api/entries/${state.currentEntryId}`);
      } else {
        const custom = localPrefs.customEntries.find((e) => e.id === state.currentEntryId);
        if (custom) {
          state.currentEntry = applyLocalFlags({
            ...custom,
            notes: localPrefs.notes.filter((n) => n.entry_id === custom.id),
          });
        } else {
          if (!staticCache.entryDetails.has(state.currentEntryId)) {
            const detail = await fetchJson(`./data/entries/${state.currentEntryId}.json`);
            staticCache.entryDetails.set(state.currentEntryId, detail);
          }
          const base = staticCache.entryDetails.get(state.currentEntryId);
          const extraNotes = localPrefs.notes.filter((n) => n.entry_id === state.currentEntryId);
          state.currentEntry = applyLocalFlags({
            ...base,
            notes: [...extraNotes, ...(base.notes || [])],
          });
        }
      }
      renderReaderView();
    } else if (state.view === "sources") {
      if (state.mode === "server") {
        const params = new URLSearchParams();
        if (state.sourceTypeFilter !== "all") params.set("source_type", state.sourceTypeFilter);
        if (state.region !== "all") params.set("region", state.region);
        state.sources = await fetchJson(`/api/sources?${params.toString()}`);
      } else {
        if (!staticCache.sources) staticCache.sources = await fetchJson("./data/sources.json");
        let list = [...localPrefs.customSources, ...staticCache.sources];
        if (state.sourceTypeFilter !== "all") list = list.filter((s) => s.source_type === state.sourceTypeFilter);
        if (state.region !== "all") list = list.filter((s) => s.region === state.region);
        state.sources = list;
      }
      renderSourcesView();
    } else if (state.view === "library") {
      if (state.mode === "server") {
        const [bookmarked, notes] = await Promise.all([
          fetchJson("/api/entries?bookmarked=true"),
          fetchJson(state.notesQuery ? `/api/notes?q=${encodeURIComponent(state.notesQuery)}` : "/api/notes"),
        ]);
        state.entries = bookmarked;
        state.notes = notes;
      } else {
        const all = await getStaticEntries();
        state.entries = all.filter((e) => e.is_bookmarked);
        if (!staticCache.notes) staticCache.notes = await fetchJson("./data/notes.json");
        let allNotes = [...localPrefs.notes, ...staticCache.notes];
        if (state.notesQuery.trim()) {
          const q = state.notesQuery.trim().toLowerCase();
          allNotes = allNotes.filter(
            (n) =>
              (n.highlight_text || "").toLowerCase().includes(q) ||
              (n.note_text || "").toLowerCase().includes(q) ||
              (n.entry_title || "").toLowerCase().includes(q)
          );
        }
        state.notes = allNotes;
      }
      renderLibraryView();
    }
  } catch (err) {
    main.innerHTML = `<div class="empty-state"><h3>Could not load view</h3><p>${escapeHtml(err.message)}</p></div>`;
  }
  updateReadingProgress();
}

// ---------- Sidebar ----------

function renderSidebarMetadata() {
  const s = state.stats;
  if (s) {
    const briefCount = state.digest?.entries?.length ?? s.unread_entries;
    document.getElementById("badge-unread").textContent = briefCount;
    document.getElementById("badge-patterns").textContent = state.patterns?.patterns?.length || 0;
    document.getElementById("badge-total").textContent = s.total_entries;
    document.getElementById("badge-radar").textContent = state.radarStats?.total
      ? state.radarStats.total.toLocaleString()
      : "0";
    document.getElementById("badge-sources").textContent = s.active_sources;
    document.getElementById("badge-library").textContent = s.bookmarked_entries + s.total_notes;

    const totalHours = (s.total_duration_seconds / 3600).toFixed(1);
    document.getElementById(
      "distill-stat-value"
    ).textContent = `${totalHours} hrs → ${s.total_read_minutes} min read`;
  }

  document.querySelectorAll(".nav-item").forEach((btn) => {
    const isCurrent =
      btn.dataset.nav === state.view ||
      (state.view === "reader" && btn.dataset.nav === state.previousView);
    btn.classList.toggle("active", isCurrent);
  });

  document.querySelectorAll(".region-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.region === state.region);
  });

  const listEl = document.getElementById("category-list");
  const allBtn = `
    <button class="cat-item ${state.category === "all" && state.view === "feed" ? "active" : ""}" data-category="all">
      <span class="cat-item-label">All Topics</span>
      <span class="nav-count">${s ? s.total_entries : ""}</span>
    </button>
  `;
  const catBtns = state.categories
    .map(
      (c) => `
      <button class="cat-item ${state.category === c.slug ? "active" : ""}" data-category="${escapeHtml(c.slug)}" title="${escapeHtml(c.description)}">
        <span class="cat-item-label">${escapeHtml(c.name)}</span>
        <span class="nav-count">${c.entry_count}</span>
      </button>
    `
    )
    .join("");
  listEl.innerHTML = allBtn + catBtns;
}

function populateModalCategorySelects() {
  const options = state.categories
    .map((c) => `<option value="${escapeHtml(c.slug)}">${escapeHtml(c.name)}</option>`)
    .join("");
  const entrySelect = document.getElementById("entry-category-select");
  const sourceSelect = document.getElementById("source-category-select");
  if (entrySelect && !entrySelect.dataset.loaded) { entrySelect.innerHTML = options; entrySelect.dataset.loaded = "1"; }
  if (sourceSelect && !sourceSelect.dataset.loaded) { sourceSelect.innerHTML = options; sourceSelect.dataset.loaded = "1"; }
}

// ---------- Entry Card ----------

function renderEntryCard(entry, { isBrief = false } = {}) {
  const regionBadge =
    entry.region === "india"
      ? `<span class="badge badge-india">India</span>`
      : `<span class="badge badge-global">Global</span>`;
  const firstTakeaway = entry.key_takeaways?.[0];

  return `
    <article class="entry-card ${entry.is_read ? "is-read" : ""}" data-entry-id="${entry.id}">
      <div class="entry-meta-top">
        <div class="entry-meta-left">
          ${regionBadge}
          ${entry.category_name ? `<span class="badge badge-neutral">${escapeHtml(entry.category_name)}</span>` : ""}
          <span class="badge badge-neutral">${escapeHtml(mediaTypeLabel(entry.media_type))}</span>
        </div>
        <div class="mono-meta">
          ${formatDate(entry.published_at)} · ${formatDuration(entry.duration_seconds)} → <strong>${entry.read_time_minutes} min read</strong>
        </div>
      </div>

      <button class="entry-title-btn" data-open-entry="${entry.id}">
        ${escapeHtml(entry.title)}
      </button>

      ${
        entry.speaker || entry.organization
          ? `<p class="entry-speaker-line">${escapeHtml(
              [entry.speaker, entry.organization].filter(Boolean).join(" — ")
            )}</p>`
          : ""
      }

      ${
        entry.match_snippet
          ? `<div class="search-snippet">Matched: ${sanitizeSnippet(entry.match_snippet)}</div>`
          : ""
      }

      ${
        entry.tldr
          ? `<p class="entry-tldr">${escapeHtml(entry.tldr)}</p>`
          : `<p class="entry-tldr"><em>No summary yet — open to read transcript or add notes.</em></p>`
      }

      ${
        isBrief && firstTakeaway
          ? `<div class="brief-highlight-bullet"><strong>Key Signal:</strong>${escapeHtml(firstTakeaway)}</div>`
          : ""
      }

      <div class="entry-footer">
        <div class="tag-row">
          ${(entry.tags || [])
            .slice(0, 4)
            .map((t) => `<button class="tag-chip" data-filter-tag="${escapeHtml(t)}">#${escapeHtml(t)}</button>`)
            .join("")}
        </div>
        <div class="entry-actions">
          <button class="action-chip" data-copy-card-summary="${entry.id}" title="Copy formatted summary">Copy</button>
          <button class="action-chip" data-open-entry-chat="${entry.id}" title="Chat about this talk">Chat</button>
          <button class="action-chip ${entry.is_bookmarked ? "active" : ""}" data-toggle-bookmark="${entry.id}">
            ${entry.is_bookmarked ? "Saved" : "Save"}
          </button>
          <button class="action-chip ${entry.is_read ? "active" : ""}" data-toggle-read="${entry.id}">
            ${entry.is_read ? "Read ✓" : "Mark Read"}
          </button>
          <button class="btn btn-secondary btn-sm" data-open-entry="${entry.id}">
            Read Brief →
          </button>
        </div>
      </div>
    </article>
  `;
}

// ---------- View 1: Daily Brief ----------

function renderBriefView() {
  const main = document.getElementById("main-content");
  const d = state.digest;
  const s = state.stats || {};
  renderSidebarMetadata();

  const filteredEntries = (d?.entries || []).filter(
    (e) => state.region === "all" || e.region === state.region
  );
  const briefHours = (
    filteredEntries.reduce((acc, e) => acc + (e.duration_seconds || 0), 0) / 3600
  ).toFixed(1);
  const briefReadMins = filteredEntries.reduce((acc, e) => acc + (e.read_time_minutes || 0), 0);
  const radarCount = state.radarStats?.total || 0;
  const lastSync = s.exported_at ? `Updated ${formatDateTimeShort(s.exported_at)} · Auto-sync every 2 hrs` : "Auto-sync every 2 hrs";

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Live Feed · ${escapeHtml(lastSync)}</div>
        <h1 class="view-title">${escapeHtml(d?.title || "Morning Knowledge Brief")}</h1>
        <p class="view-subtitle">${escapeHtml(
          d?.overview || "High-signal talks across India and the world distilled for calm reading."
        )}</p>
      </div>
      <div class="view-header-actions">
        <button id="open-chat-btn" class="btn btn-primary" type="button">Topic Chat</button>
        <button id="browse-all-btn" class="btn btn-secondary" type="button">Browse All →</button>
      </div>
    </section>

    ${
      state.discoveryStatus?.needs_attention
        ? `<div class="alert-banner">
            <strong>Channel Discovery Alert</strong>
            <p>${escapeHtml(state.discoveryStatus.alert_message)}</p>
          </div>`
        : ""
    }

    <section class="metric-strip" aria-label="Knowledge Base Summary">
      <div class="metric-cell">
        <span class="metric-value">${briefHours} hrs</span>
        <span class="metric-label">Talks in current brief</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${briefReadMins} min</span>
        <span class="metric-label">Distilled reading time</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${s.india_entries ?? 0} / ${s.global_entries ?? 0}</span>
        <span class="metric-label">India / Global briefs</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${radarCount.toLocaleString()}</span>
        <span class="metric-label">Channels in Radar</span>
      </div>
    </section>

    <div class="entry-list">
      ${
        filteredEntries.length
          ? filteredEntries.map((e) => renderEntryCard(e, { isBrief: true })).join("")
          : `<div class="empty-state">
              <h3>No entries in this focus lens</h3>
              <p>Switch Focus Lens to All to view the full briefing.</p>
            </div>`
      }
    </div>
  `;

  document.getElementById("open-chat-btn")?.addEventListener("click", () => navigate("chat"));
  document.getElementById("browse-all-btn")?.addEventListener("click", () => navigate("feed"));
}

// ---------- View 2: Emerging Patterns ----------

function renderPatternsView() {
  const main = document.getElementById("main-content");
  const p = state.patterns;
  const items = p?.patterns || [];

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Cross-Talk Synthesis · ${escapeHtml(formatDate(p?.report_date || ""))}</div>
        <h1 class="view-title">${escapeHtml(p?.headline || "Emerging Patterns Across India & Global Talks")}</h1>
        <p class="view-subtitle">${escapeHtml(
          p?.summary || "Recurring forces, hidden bottlenecks, and counter-intuitive shifts connecting multiple talks."
        )}</p>
      </div>
      <div class="view-header-actions">
        ${items.length ? `<button id="copy-patterns-btn" class="btn btn-secondary btn-sm" type="button">Copy Patterns</button>` : ""}
        ${p?.model_used ? `<span class="badge badge-neutral">${escapeHtml(p.model_used)}</span>` : ""}
      </div>
    </section>

    <div class="entry-list">
      ${
        items.length
          ? items
              .map(
                (item, idx) => `
            <article class="entry-card">
              <div class="entry-meta-top">
                <div class="entry-meta-left">
                  <span class="badge badge-india">Pattern 0${idx + 1}</span>
                  <span class="badge badge-neutral">${escapeHtml(item.region_scope || "India & Global")}</span>
                </div>
              </div>
              <h2 class="entry-title-btn" style="cursor:default;">${escapeHtml(item.title)}</h2>
              <p class="entry-tldr">${escapeHtml(item.thesis)}</p>
              ${
                item.why_it_matters
                  ? `<div class="brief-highlight-bullet"><strong>Why It Matters:</strong>${escapeHtml(item.why_it_matters)}</div>`
                  : ""
              }
              ${
                (item.evidence_entry_ids || []).length
                  ? `<div class="entry-footer">
                      <div class="tag-row">
                        <span class="mono-meta" style="align-self:center;margin-right:4px;">Connected Talks:</span>
                        ${item.evidence_entry_ids
                          .map((eid) => `<button class="action-chip" data-open-entry="${eid}">Open Brief #${eid} →</button>`)
                          .join("")}
                      </div>
                    </div>`
                  : ""
              }
            </article>
          `
              )
              .join("")
          : `<div class="empty-state"><h3>No pattern report synthesized yet</h3><p>Patterns regenerate automatically with every feed update.</p></div>`
      }
    </div>
  `;

  document.getElementById("copy-patterns-btn")?.addEventListener("click", () => {
    const md = [
      `# ${p.headline}`,
      "",
      p.summary || "",
      "",
      ...items.map(
        (it, i) => `## ${i + 1}. ${it.title} (${it.region_scope || "India & Global"})\n${it.thesis}\n\n**Why it matters:** ${it.why_it_matters || ""}\n`
      ),
    ].join("\n");
    copyText(md, "Copied Emerging Patterns brief!");
  });
}

// ---------- View 3: Multi-Turn Topic Chat ----------

function renderBrowserKeyBar() {
  if (state.mode === "server") {
    const configured = (state.aiStatus?.providers || []).filter((p) => p.configured);
    return `
      <div class="chat-config-bar">
        <div class="chat-config-row">
          <span class="mono-label">Backend AI Ready:</span>
          <select id="server-provider-select">
            <option value="">Auto Fallback (NVIDIA 550B → Super 120B → Groq)</option>
            ${configured
              .map(
                (p) =>
                  `<option value="${escapeHtml(p.name)}" ${
                    state.selectedProvider === p.name ? "selected" : ""
                  }>${escapeHtml(p.label)} (${escapeHtml(p.model)})</option>`
              )
              .join("")}
          </select>
        </div>
      </div>
    `;
  }
  const cfg = localPrefs.browserAI || { provider: "groq", apiKey: "" };
  const hasKey = Boolean((cfg.apiKey || "").trim());
  const spec = BROWSER_PROVIDERS[cfg.provider] || BROWSER_PROVIDERS.groq;
  return `
    <div class="chat-config-bar">
      <div class="chat-config-row" style="justify-content:space-between;">
        <span class="mono-label">Free Direct Browser AI (Key Stays Only in Your Browser)</span>
        <span class="badge ${hasKey ? "badge-india" : "badge-neutral"}">${hasKey ? "Connected" : "Add Free Key to Chat Live"}</span>
      </div>
      <div class="chat-config-row">
        <select id="browser-provider-select" aria-label="Browser AI Provider">
          ${Object.entries(BROWSER_PROVIDERS)
            .map(
              ([k, v]) =>
                `<option value="${k}" ${cfg.provider === k ? "selected" : ""}>${escapeHtml(v.label)}</option>`
            )
            .join("")}
        </select>
        <input
          id="browser-api-key-input"
          type="password"
          value="${escapeHtml(cfg.apiKey || "")}"
          placeholder="Paste free key (${escapeHtml(spec.placeholder)}) — saved only locally"
          autocomplete="off"
        />
        <button id="save-browser-key-btn" type="button" class="btn btn-secondary btn-sm">Save Key</button>
        ${hasKey ? `<button id="clear-browser-key-btn" type="button" class="btn btn-danger-ghost btn-sm">Clear</button>` : ""}
      </div>
    </div>
  `;
}

function wireBrowserKeyBar(rerenderFn) {
  document.getElementById("server-provider-select")?.addEventListener("change", (ev) => {
    state.selectedProvider = ev.target.value;
  });
  document.getElementById("browser-provider-select")?.addEventListener("change", (ev) => {
    localPrefs.browserAI = { ...localPrefs.browserAI, provider: ev.target.value };
    saveLocal("kosh_browser_ai_v1", localPrefs.browserAI);
    rerenderFn();
  });
  document.getElementById("save-browser-key-btn")?.addEventListener("click", () => {
    const key = document.getElementById("browser-api-key-input").value.trim();
    const provider = document.getElementById("browser-provider-select").value;
    localPrefs.browserAI = { provider, apiKey: key };
    saveLocal("kosh_browser_ai_v1", localPrefs.browserAI);
    showToast(key ? "Free API key saved locally in your browser." : "Key cleared.");
    rerenderFn();
  });
  document.getElementById("clear-browser-key-btn")?.addEventListener("click", () => {
    localPrefs.browserAI = { ...localPrefs.browserAI, apiKey: "" };
    saveLocal("kosh_browser_ai_v1", localPrefs.browserAI);
    showToast("Browser API key removed.");
    rerenderFn();
  });
}

function renderTopicChatView() {
  const main = document.getElementById("main-content");
  const msgs = state.topicChatMessages;
  const starterPrompts = [
    "What boring infrastructure bottlenecks keep showing up across India's growth talks?",
    "Compare the geopolitics & Davos talks — what's the big pattern for India in 2026?",
    "Give me 5 actionable mental models from the latest talks that I can apply to my work.",
    "Summarize the AI & manufacturing talks in simple bullet points I can copy.",
  ];

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Interactive Knowledge Studio</div>
        <h1 class="view-title">Chat About Any Topic</h1>
        <p class="view-subtitle">
          Ask questions across all distilled podcasts, Davos speeches, and lectures — grounded in your Kosh library with clickable source citations and one-click copy.
        </p>
      </div>
      <div class="view-header-actions">
        ${msgs.length ? `<button id="clear-topic-chat-btn" class="btn btn-ghost btn-sm" type="button">New Chat</button>` : ""}
      </div>
    </section>

    <div class="chat-panel">
      ${renderBrowserKeyBar()}

      <div class="filter-bar" style="margin-bottom:0;">
        <div class="filter-pills">
          ${[
            ["all", "All Regions"],
            ["india", "India Focus"],
            ["global", "Global Lens"],
          ]
            .map(
              ([v, l]) =>
                `<button class="pill-btn ${state.topicChatRegion === v ? "active" : ""}" data-tchat-region="${v}">${l}</button>`
            )
            .join("")}
        </div>
        <select id="tchat-category-select" class="sort-select" aria-label="Filter chat topic">
          <option value="all" ${state.topicChatCategory === "all" ? "selected" : ""}>All Topics</option>
          ${state.categories
            .map(
              (c) =>
                `<option value="${escapeHtml(c.slug)}" ${
                  state.topicChatCategory === c.slug ? "selected" : ""
                }>${escapeHtml(c.name)}</option>`
            )
            .join("")}
        </select>
      </div>

      ${
        !msgs.length
          ? `<div class="chat-prompt-chips">
              ${starterPrompts
                .map((p) => `<button class="action-chip" data-tchat-prompt="${escapeHtml(p)}">${escapeHtml(p)}</button>`)
                .join("")}
            </div>`
          : ""
      }

      <div class="chat-messages">
        ${msgs
          .map(
            (m, i) => `
          <div class="chat-bubble ${m.role === "user" ? "chat-bubble-user" : "chat-bubble-assistant"}">
            <div class="chat-bubble-meta">
              <span>${m.role === "user" ? "You" : escapeHtml(m.meta || "Kosh AI")}</span>
            </div>
            <div class="prose-body">${m.role === "user" ? `<p>${escapeHtml(m.content)}</p>` : renderMarkdown(m.content)}</div>
            ${
              m.role === "assistant"
                ? `<div class="chat-bubble-actions">
                    <button class="action-chip" data-copy-tchat="${i}">Copy Reply</button>
                    ${(m.sources || [])
                      .map((src) => `<button class="action-chip" data-open-entry="${src.id}">Source: ${escapeHtml(src.title.slice(0, 38))}…</button>`)
                      .join("")}
                  </div>`
                : ""
            }
          </div>
        `
          )
          .join("")}
      </div>

      <form id="topic-chat-form" class="chat-composer">
        <textarea id="topic-chat-input" rows="3" placeholder="Ask anything across your India & Global podcasts, speeches, and patterns…"></textarea>
        <div class="chat-composer-footer">
          <button id="copy-topic-context-btn" type="button" class="btn btn-ghost btn-sm">Copy Context Prompt</button>
          <button type="submit" class="btn btn-primary btn-sm" ${state.aiLoading ? "disabled" : ""}>
            ${state.aiLoading ? "Thinking…" : "Send Message →"}
          </button>
        </div>
      </form>
    </div>
  `;

  wireBrowserKeyBar(renderTopicChatView);

  document.getElementById("clear-topic-chat-btn")?.addEventListener("click", () => {
    state.topicChatMessages = [];
    renderTopicChatView();
  });
  document.querySelectorAll("[data-tchat-region]").forEach((btn) => {
    btn.addEventListener("click", () => { state.topicChatRegion = btn.dataset.tchatRegion; renderTopicChatView(); });
  });
  document.getElementById("tchat-category-select")?.addEventListener("change", (ev) => {
    state.topicChatCategory = ev.target.value;
  });
  document.querySelectorAll("[data-tchat-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => sendTopicChatMessage(btn.dataset.tchatPrompt));
  });
  document.querySelectorAll("[data-copy-tchat]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const msg = state.topicChatMessages[Number(btn.dataset.copyTchat)];
      if (msg) copyText(msg.content, "Copied AI reply!");
    });
  });

  document.getElementById("copy-topic-context-btn")?.addEventListener("click", async () => {
    const q = document.getElementById("topic-chat-input").value.trim() || "Synthesize the key patterns across these talks.";
    const { contextText } = await gatherTopicContext(q);
    copyText(`Here is context from my Kosh Knowledge Base:\n\n${contextText}\n\nQuestion: ${q}`, "Copied full topic context prompt!");
  });

  document.getElementById("topic-chat-form")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const input = document.getElementById("topic-chat-input");
    const q = input.value.trim();
    if (!q) return;
    input.value = "";
    sendTopicChatMessage(q);
  });
}

async function gatherTopicContext(question) {
  let pool = state.mode === "server" ? await fetchJson("/api/entries?limit=50") : await getStaticEntries();
  if (state.topicChatRegion !== "all") pool = pool.filter((e) => e.region === state.topicChatRegion);
  if (state.topicChatCategory !== "all") pool = pool.filter((e) => e.category_slug === state.topicChatCategory);
  let matches = searchStaticEntries(pool, question).slice(0, 5);
  if (!matches.length) matches = pool.slice(0, 5);
  const contextText = matches
    .map(
      (e) =>
        `## ${e.title} (${e.speaker || ""}, ${e.region.toUpperCase()})\n` +
        `TL;DR: ${e.tldr || ""}\n` +
        `Key Takeaways: ${(e.key_takeaways || []).join("; ")}\n` +
        `Mental Models: ${(e.mental_models || []).join("; ")}\n` +
        `Excerpt: ${(e.transcript_preview || "").slice(0, 800)}`
    )
    .join("\n\n---\n\n");
  return { matches, contextText };
}

async function sendTopicChatMessage(question) {
  state.topicChatMessages.push({ role: "user", content: question });
  state.aiLoading = true;
  renderTopicChatView();
  try {
    if (state.mode === "server") {
      const res = await fetchJson("/api/library/ask", {
        method: "POST",
        body: JSON.stringify({ question, provider: state.selectedProvider || null }),
      });
      state.topicChatMessages.push({
        role: "assistant",
        content: res.answer,
        meta: `${res.provider_label || res.provider} · ${res.model}`,
        sources: res.sources || [],
      });
    } else {
      const { matches, contextText } = await gatherTopicContext(question);
      const history = state.topicChatMessages.slice(-6).map((m) => ({ role: m.role, content: m.content }));
      const messages = [
        {
          role: "system",
          content:
            "You are Kosh's research partner ('learning the boring things to make beautiful work'). " +
            "Answer clearly in clean markdown using the provided library talks, highlighting India & Global patterns and practical mental models.\n\n" +
            `Library Context:\n${contextText}`,
        },
        ...history,
      ];
      const res = await callBrowserLLM(messages);
      state.topicChatMessages.push({
        role: "assistant",
        content: res.answer,
        meta: `${res.provider_label}`,
        sources: matches.map((m) => ({ id: m.id, title: m.title })),
      });
    }
  } catch (err) {
    state.topicChatMessages.push({
      role: "assistant",
      content: `**Could not reach AI provider:** ${err.message}\n\nTip: Paste your free OpenRouter or Groq key above (stored only in your browser) or click **Copy Context Prompt**.`,
      meta: "Info",
    });
  } finally {
    state.aiLoading = false;
    renderTopicChatView();
  }
}

// ---------- View 4: All Entries Feed ----------

function renderFeedView() {
  const main = document.getElementById("main-content");
  const activeCat = state.categories.find((c) => c.slug === state.category);
  const heading = state.searchQuery
    ? `Search results for “${state.searchQuery}”`
    : activeCat
      ? activeCat.name
      : "Knowledge Index";
  const subtitle = state.searchQuery
    ? `${pluralize(state.entries.length, "matching entry", "matching entries")} across titles, summaries, mental models, and full transcripts.`
    : activeCat
      ? activeCat.description
      : "Browse every distilled podcast, keynote, speech, and foundational lecture.";

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">${
          state.region === "all"
            ? "India & Global Archive"
            : state.region === "india"
              ? "India Focus Archive"
              : "Global Lens Archive"
        }</div>
        <h1 class="view-title">${escapeHtml(heading)}</h1>
        <p class="view-subtitle">${escapeHtml(subtitle)}</p>
      </div>
      ${
        state.tagFilter
          ? `<div class="view-header-actions">
              <button id="clear-tag-btn" class="btn btn-secondary btn-sm">Tag: #${escapeHtml(state.tagFilter)} &times;</button>
            </div>`
          : ""
      }
    </section>

    <div class="filter-bar">
      <div class="filter-pills">
        ${[["all", "All"], ["unread", "Unread"], ["bookmarked", "Saved"]]
          .map(([v, l]) => `<button class="pill-btn ${state.statusFilter === v ? "active" : ""}" data-status-filter="${v}">${l}</button>`)
          .join("")}
        ${[["podcast", "Podcasts"], ["speech", "Speeches"], ["lecture", "Lectures"], ["interview", "Interviews"]]
          .map(([v, l]) => `<button class="pill-btn ${state.mediaType === v ? "active" : ""}" data-media-filter="${v}">${l}</button>`)
          .join("")}
      </div>

      <select id="feed-sort-select" class="sort-select" aria-label="Sort entries">
        <option value="newest" ${state.sort === "newest" ? "selected" : ""}>Newest first</option>
        <option value="shortest" ${state.sort === "shortest" ? "selected" : ""}>Shortest read</option>
        <option value="longest" ${state.sort === "longest" ? "selected" : ""}>Longest talk</option>
      </select>
    </div>

    <div class="entry-list">
      ${
        state.entries.length
          ? state.entries.map((e) => renderEntryCard(e)).join("")
          : `<div class="empty-state">
              <h3>No matching entries found</h3>
              <p>Try clearing filters, searching a broader term, or adding a new talk URL.</p>
              <button id="reset-feed-filters-btn" class="btn btn-secondary" type="button">Reset Filters</button>
            </div>`
      }
    </div>
  `;

  document.getElementById("clear-tag-btn")?.addEventListener("click", () => { state.tagFilter = ""; loadCurrentView(); });
  document.querySelectorAll("[data-status-filter]").forEach((btn) => {
    btn.addEventListener("click", () => { state.statusFilter = btn.dataset.statusFilter; loadCurrentView(); });
  });
  document.querySelectorAll("[data-media-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.dataset.mediaFilter;
      state.mediaType = state.mediaType === val ? "all" : val;
      loadCurrentView();
    });
  });
  document.getElementById("feed-sort-select")?.addEventListener("change", (e) => { state.sort = e.target.value; loadCurrentView(); });
  document.getElementById("reset-feed-filters-btn")?.addEventListener("click", () => {
    state.region = "all"; state.category = "all"; state.mediaType = "all"; state.statusFilter = "all"; state.tagFilter = ""; state.searchQuery = "";
    document.getElementById("global-search-input").value = "";
    document.getElementById("clear-search-btn").hidden = true;
    renderSidebarMetadata();
    loadCurrentView();
  });
}

// ---------- View 5: 10K+ Channel Radar ----------

function renderRadarView() {
  const main = document.getElementById("main-content");
  const rs = state.radarStats || { total: 0, india: 0, global: 0, youtube: 0, podcast_rss: 0, tier1_core: 0 };
  const ds = state.discoveryStatus;
  const totalPages = Math.max(1, Math.ceil(state.radarTotal / state.radarPageSize));
  const startNum = state.radarTotal ? state.radarPage * state.radarPageSize + 1 : 0;
  const endNum = Math.min(state.radarTotal, (state.radarPage + 1) * state.radarPageSize);

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Daily Expanding Catalog · +100 to +500 New Channels / Day</div>
        <h1 class="view-title">Channel Radar (${(rs.total || 0).toLocaleString()} Indexed)</h1>
        <p class="view-subtitle">
          Verified non-repeating Indian &amp; Global YouTube channels and podcast RSS feeds. Every day Kosh searches unexplored niches to add 100–500 brand-new channels and alerts you if discovery ever slows down.
        </p>
      </div>
    </section>

    ${
      ds?.needs_attention
        ? `<div class="alert-banner">
            <strong>Low-Yield Discovery Alert</strong>
            <p>${escapeHtml(ds.alert_message)}</p>
          </div>`
        : ds
          ? `<div class="pipeline-callout">
              <div>
                <strong>Last Daily Channel Expansion: +${ds.added_today} brand-new unique channels</strong>
                <p>+${ds.added_india} India · +${ds.added_global} Global · ${ds.queries_tried} fresh queries explored on ${formatDateTimeShort(ds.last_run_at)} (0 duplicates).</p>
              </div>
              <span class="badge badge-india">Healthy Growth</span>
            </div>`
          : ""
    }

    <section class="metric-strip">
      <div class="metric-cell">
        <span class="metric-value">${(rs.total || 0).toLocaleString()}</span>
        <span class="metric-label">Total unique channels</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${(rs.india || 0).toLocaleString()}</span>
        <span class="metric-label">India channels &amp; podcasts</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${(rs.global || 0).toLocaleString()}</span>
        <span class="metric-label">Global channels &amp; podcasts</span>
      </div>
      <div class="metric-cell">
        <span class="metric-value">${(rs.tier1_core || 0).toLocaleString()}</span>
        <span class="metric-label">Tier-1 high-signal core</span>
      </div>
    </section>

    <div class="transcript-toolbar">
      <input
        id="radar-search-input"
        class="transcript-filter-input"
        type="search"
        value="${escapeHtml(state.radarQuery)}"
        placeholder="Search ${(rs.total || 0).toLocaleString()} channels by name, host, or niche…"
      />
      <select id="radar-category-select" class="sort-select" aria-label="Filter channel category">
        <option value="all" ${state.radarCategory === "all" ? "selected" : ""}>All Categories</option>
        ${state.categories
          .map((c) => `<option value="${escapeHtml(c.slug)}" ${state.radarCategory === c.slug ? "selected" : ""}>${escapeHtml(c.name)}</option>`)
          .join("")}
      </select>
    </div>

    <div class="filter-bar">
      <div class="filter-pills">
        ${[
          ["india", `India (${(rs.india || 0).toLocaleString()})`],
          ["global", `Global (${(rs.global || 0).toLocaleString()})`],
          ["all", "All Regions"],
        ]
          .map(([val, label]) => `<button class="pill-btn ${state.radarRegion === val ? "active" : ""}" data-radar-region="${val}">${label}</button>`)
          .join("")}
        ${[["all", "All Platforms"], ["youtube", "YouTube"], ["podcast_rss", "Podcast RSS"]]
          .map(([val, label]) => `<button class="pill-btn ${state.radarPlatform === val ? "active" : ""}" data-radar-platform="${val}">${label}</button>`)
          .join("")}
        <button class="pill-btn ${state.radarTier === "tier1_core" ? "active" : ""}" data-radar-tier="tier1_core">Tier-1 Core</button>
      </div>
      <span class="mono-meta">Showing ${startNum}–${endNum} of ${state.radarTotal.toLocaleString()}</span>
    </div>

    <div class="sources-grid">
      ${
        state.radarItems.length
          ? state.radarItems
              .map(
                (ch) => `
            <article class="source-card">
              <div>
                <div class="entry-meta-left">
                  <span class="badge ${ch.region === "india" ? "badge-india" : "badge-global"}">${ch.region === "india" ? "India" : "Global"}</span>
                  <span class="badge badge-neutral">${ch.platform === "youtube" ? "YouTube" : "Podcast RSS"}</span>
                  <span class="badge badge-neutral">${escapeHtml(categoryNameBySlug(ch.category_slug))}</span>
                </div>
                <h3 class="source-title">${escapeHtml(ch.name)}</h3>
                <p class="source-desc">${escapeHtml([ch.creator, ch.sub_niche ? `Niche: ${ch.sub_niche}` : ""].filter(Boolean).join(" · "))}</p>
              </div>
              <div class="source-footer">
                <span class="mono-meta">Signal ${ch.signal_score}/99${ch.episode_count ? ` · ${ch.episode_count} eps` : ""}</span>
                <div class="entry-actions">
                  ${ch.url ? `<a class="action-chip" href="${escapeHtml(ch.url)}" target="_blank" rel="noopener noreferrer">Open ↗</a>` : ""}
                  ${ch.feed_url ? `<a class="action-chip" href="${escapeHtml(ch.feed_url)}" target="_blank" rel="noopener noreferrer">RSS</a>` : ""}
                </div>
              </div>
            </article>
          `
              )
              .join("")
          : `<div class="empty-state"><h3>No matching channels</h3><p>Try a broader keyword or switch region/category.</p></div>`
      }
    </div>

    ${
      totalPages > 1
        ? `<div class="filter-bar" style="margin-top:22px;">
            <button id="radar-prev-btn" class="btn btn-secondary btn-sm" ${state.radarPage <= 0 ? "disabled" : ""}>← Previous</button>
            <span class="mono-meta">Page ${state.radarPage + 1} of ${totalPages.toLocaleString()}</span>
            <button id="radar-next-btn" class="btn btn-secondary btn-sm" ${state.radarPage + 1 >= totalPages ? "disabled" : ""}>Next →</button>
          </div>`
        : ""
    }
  `;

  let radarTimer = null;
  document.getElementById("radar-search-input")?.addEventListener("input", (ev) => {
    state.radarQuery = ev.target.value;
    state.radarPage = 0;
    clearTimeout(radarTimer);
    radarTimer = setTimeout(() => {
      loadCurrentView().then(() => {
        const inp = document.getElementById("radar-search-input");
        if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }
      });
    }, 220);
  });
  document.getElementById("radar-category-select")?.addEventListener("change", (ev) => { state.radarCategory = ev.target.value; state.radarPage = 0; loadCurrentView(); });
  document.querySelectorAll("[data-radar-region]").forEach((btn) => btn.addEventListener("click", () => { state.radarRegion = btn.dataset.radarRegion; state.radarPage = 0; loadCurrentView(); }));
  document.querySelectorAll("[data-radar-platform]").forEach((btn) => btn.addEventListener("click", () => { state.radarPlatform = btn.dataset.radarPlatform; state.radarPage = 0; loadCurrentView(); }));
  document.querySelector("[data-radar-tier]")?.addEventListener("click", () => { state.radarTier = state.radarTier === "tier1_core" ? "all" : "tier1_core"; state.radarPage = 0; loadCurrentView(); });
  document.getElementById("radar-prev-btn")?.addEventListener("click", () => { if (state.radarPage > 0) { state.radarPage -= 1; window.scrollTo(0, 0); loadCurrentView(); } });
  document.getElementById("radar-next-btn")?.addEventListener("click", () => { if (state.radarPage + 1 < totalPages) { state.radarPage += 1; window.scrollTo(0, 0); loadCurrentView(); } });
}

// ---------- View 6: Deep-Dive Reader (Copy, Export, Font Size & Multi-Turn Talk Chat) ----------

function renderReaderView() {
  const main = document.getElementById("main-content");
  const e = state.currentEntry;
  if (!e) return;

  const regionBadge =
    e.region === "india"
      ? `<span class="badge badge-india">India Focus</span>`
      : `<span class="badge badge-global">Global Lens</span>`;

  let tabBody = "";

  if (state.readerTab === "brief") {
    tabBody = `
      ${
        e.tldr
          ? `<div class="tldr-box">
              <div class="tldr-box-label">Executive TL;DR</div>
              <p>${escapeHtml(e.tldr)}</p>
            </div>`
          : ""
      }
      ${
        e.key_takeaways?.length
          ? `<section class="reader-section">
              <h2>Key Takeaways</h2>
              <ul class="insight-list">${e.key_takeaways.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul>
            </section>`
          : ""
      }
      ${
        e.mental_models?.length
          ? `<section class="reader-section">
              <h2>Mental Models &amp; Boring Fundamentals</h2>
              <div class="model-list">${e.mental_models.map((m) => `<div class="model-card">${escapeHtml(m)}</div>`).join("")}</div>
            </section>`
          : ""
      }
      ${
        e.contrarian_takes?.length
          ? `<section class="reader-section">
              <h2>Contrarian &amp; Counter-Consensus Takes</h2>
              <ul class="insight-list">${e.contrarian_takes.map((c) => `<li>${escapeHtml(c)}</li>`).join("")}</ul>
            </section>`
          : ""
      }
      ${
        e.summary_markdown
          ? `<section class="reader-section">
              <h2>Deep-Dive Brief</h2>
              <div class="prose-body">${renderMarkdown(e.summary_markdown)}</div>
            </section>`
          : ""
      }
      ${
        e.chapters?.length
          ? `<section class="reader-section">
              <h2>Chapters</h2>
              <div class="chapter-list">
                ${e.chapters
                  .map(
                    (ch) => `
                  <div class="chapter-row">
                    <span class="timestamp-pill">${formatTimestamp(ch.timestamp_sec)}</span>
                    <div>
                      <div class="chapter-title">${escapeHtml(ch.title)}</div>
                      <div class="chapter-summary">${escapeHtml(ch.summary)}</div>
                    </div>
                  </div>`
                  )
                  .join("")}
              </div>
            </section>`
          : ""
      }
      ${
        e.notable_quotes?.length
          ? `<section class="reader-section">
              <h2>Notable Quotes</h2>
              ${e.notable_quotes
                .map(
                  (q, idx) => `
                <figure class="quote-block">
                  <blockquote>“${escapeHtml(q.quote)}”</blockquote>
                  <figcaption class="quote-attribution">
                    <span>— ${escapeHtml(q.speaker || e.speaker || "Speaker")} ${
                      q.timestamp_sec !== null && q.timestamp_sec !== undefined ? `· ${formatTimestamp(q.timestamp_sec)}` : ""
                    }</span>
                    <div class="entry-actions">
                      <button class="action-chip" data-copy-quote-idx="${idx}">Copy</button>
                      <button class="action-chip" data-save-quote-idx="${idx}">Save to Notes</button>
                    </div>
                  </figcaption>
                </figure>`
                )
                .join("")}
            </section>`
          : ""
      }
    `;
  } else if (state.readerTab === "transcript") {
    const filterTerm = state.transcriptFilter.trim().toLowerCase();
    const segments = e.transcript_segments?.length
      ? e.transcript_segments
      : (e.transcript_text || "").split(/\n{2,}/).filter(Boolean).map((text, idx) => ({ start: idx * 60, text }));
    const visibleSegments = filterTerm ? segments.filter((seg) => seg.text.toLowerCase().includes(filterTerm)) : segments;
    const highlightMatch = (text) => {
      const safe = escapeHtml(text);
      if (!filterTerm) return safe;
      const re = new RegExp(`(${filterTerm.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi");
      return safe.replace(re, "<mark>$1</mark>");
    };

    tabBody = `
      <div class="transcript-toolbar">
        <input id="transcript-filter-input" class="transcript-filter-input" type="search" value="${escapeHtml(state.transcriptFilter)}" placeholder="Filter inside this transcript…" />
        <button id="copy-transcript-btn" class="btn btn-secondary btn-sm" type="button">Copy Transcript</button>
        <span class="mono-meta">${pluralize(visibleSegments.length, "segment", "segments")}</span>
      </div>
      ${
        visibleSegments.length
          ? `<div class="transcript-list">
              ${visibleSegments
                .map(
                  (seg, idx) => `
                <div class="transcript-seg">
                  <span class="timestamp-pill">${formatTimestamp(seg.start)}</span>
                  <p class="transcript-seg-text">${highlightMatch(seg.text)}</p>
                  <button class="action-chip" data-save-seg-idx="${idx}">+ Note</button>
                </div>`
                )
                .join("")}
            </div>`
          : `<div class="empty-state"><h3>No transcript segments available</h3><p>Captions appear here automatically whenever YouTube transcripts are present.</p></div>`
      }
    `;
  } else if (state.readerTab === "ask") {
    const chatMsgs = state.entryChats[e.id] || [];
    const quickPrompts = [
      "Explain the boring fundamentals in this talk simply.",
      "What are the 3 most practical takeaways for India?",
      "Challenge the speaker's strongest assumption.",
      "Give me a crisp 5-bullet summary I can share with a friend.",
    ];
    tabBody = `
      <div class="chat-panel">
        ${renderBrowserKeyBar()}

        ${
          !chatMsgs.length
            ? `<div class="chat-prompt-chips">
                ${quickPrompts
                  .map((p) => `<button class="action-chip" data-echat-prompt="${escapeHtml(p)}">${escapeHtml(p)}</button>`)
                  .join("")}
              </div>`
            : ""
        }

        <div class="chat-messages">
          ${chatMsgs
            .map(
              (m, i) => `
            <div class="chat-bubble ${m.role === "user" ? "chat-bubble-user" : "chat-bubble-assistant"}">
              <div class="chat-bubble-meta"><span>${m.role === "user" ? "You" : escapeHtml(m.meta || "Kosh AI")}</span></div>
              <div class="prose-body">${m.role === "user" ? `<p>${escapeHtml(m.content)}</p>` : renderMarkdown(m.content)}</div>
              ${
                m.role === "assistant"
                  ? `<div class="chat-bubble-actions">
                      <button class="action-chip" data-copy-echat="${i}">Copy Reply</button>
                      <button class="action-chip" data-save-echat-note="${i}">Save Reply to Notes</button>
                    </div>`
                  : ""
              }
            </div>`
            )
            .join("")}
        </div>

        <form id="ask-entry-form" class="chat-composer">
          <textarea id="ask-entry-input" rows="3" placeholder="Chat about this talk — ask follow-ups, debate an idea, or request a custom breakdown…"></textarea>
          <div class="chat-composer-footer">
            <div class="utility-group">
              <button id="copy-entry-context-btn" type="button" class="btn btn-ghost btn-sm">Copy Context Prompt</button>
              ${state.mode === "server" ? `<button id="ai-summarize-btn" type="button" class="btn btn-secondary btn-sm">Re-Summarize</button>` : ""}
              ${chatMsgs.length ? `<button id="clear-echat-btn" type="button" class="btn btn-ghost btn-sm">Clear Chat</button>` : ""}
            </div>
            <button id="ask-entry-submit" type="submit" class="btn btn-primary btn-sm" ${state.aiLoading ? "disabled" : ""}>
              ${state.aiLoading ? "Thinking…" : "Send →"}
            </button>
          </div>
        </form>
      </div>
    `;
  } else if (state.readerTab === "notes") {
    const notes = e.notes || [];
    tabBody = `
      <form id="entry-note-form" class="note-composer">
        <label class="field">
          <span>Highlighted Quote (optional)</span>
          <textarea id="note-highlight-input" rows="2" placeholder="Paste or capture a standout quote…"></textarea>
        </label>
        <label class="field">
          <span>Your Note / Synthesis</span>
          <textarea id="note-body-input" rows="3" placeholder="What idea, mental model, or boring fundamental do you want to remember?"></textarea>
        </label>
        <div class="form-grid-2">
          <label class="field">
            <span>Timestamp (seconds, optional)</span>
            <input id="note-ts-input" type="number" min="0" placeholder="e.g., 1140" />
          </label>
          <label class="field">
            <span>Tags (comma-separated)</span>
            <input id="note-tags-input" type="text" placeholder="mental-model, india, apply" />
          </label>
        </div>
        <div class="modal-actions">
          <button id="save-note-btn" type="submit" class="btn btn-primary btn-sm">Save Highlight &amp; Note</button>
        </div>
      </form>

      <div class="note-list">
        ${
          notes.length
            ? notes
                .map(
                  (n) => `
              <article class="note-card">
                ${n.highlight_text ? `<blockquote class="note-quote">“${escapeHtml(n.highlight_text)}”</blockquote>` : ""}
                ${n.note_text ? `<p class="note-body">${escapeHtml(n.note_text)}</p>` : ""}
                <div class="note-footer">
                  <div class="tag-row">
                    ${n.timestamp_sec !== null && n.timestamp_sec !== undefined ? `<span class="timestamp-pill">${formatTimestamp(n.timestamp_sec)}</span>` : ""}
                    ${(n.tags || []).map((t) => `<span class="tag-chip">#${escapeHtml(t)}</span>`).join("")}
                  </div>
                  <button class="btn btn-danger-ghost btn-sm" data-delete-note="${n.id}">Delete</button>
                </div>
              </article>`
                )
                .join("")
            : `<div class="empty-state"><h3>No notes yet</h3><p>Save standout quotes from the Brief, Transcript, or Chat tabs.</p></div>`
        }
      </div>
    `;
  }

  main.innerHTML = `
    <div class="reader-shell" data-font="${escapeHtml(state.readerFont)}">
      <div class="reader-nav-row">
        <button id="reader-back-btn" class="btn btn-ghost btn-sm" type="button">← Back</button>
        <div class="entry-actions">
          <button id="reader-bookmark-btn" class="action-chip ${e.is_bookmarked ? "active" : ""}" type="button">
            ${e.is_bookmarked ? "Saved" : "Save"}
          </button>
          <button id="reader-read-btn" class="action-chip ${e.is_read ? "active" : ""}" type="button">
            ${e.is_read ? "Read ✓" : "Mark Read"}
          </button>
          ${e.url ? `<a class="btn btn-secondary btn-sm" href="${escapeHtml(e.url)}" target="_blank" rel="noopener noreferrer">Original ↗</a>` : ""}
        </div>
      </div>

      <header class="reader-header">
        <div class="entry-meta-left">
          ${regionBadge}
          ${e.category_name ? `<span class="badge badge-neutral">${escapeHtml(e.category_name)}</span>` : ""}
          <span class="badge badge-neutral">${escapeHtml(mediaTypeLabel(e.media_type))}</span>
          <span class="mono-meta">${formatDate(e.published_at)}</span>
        </div>
        <h1 class="reader-title">${escapeHtml(e.title)}</h1>
        <div class="reader-byline">
          ${e.speaker ? `<strong>${escapeHtml(e.speaker)}</strong>` : ""}
          ${e.organization ? `<span>· ${escapeHtml(e.organization)}</span>` : ""}
          <span class="mono-meta">· ${formatDuration(e.duration_seconds)} talk → ${e.read_time_minutes} min read</span>
        </div>
        <div class="tag-row">
          ${(e.tags || []).map((t) => `<button class="tag-chip" data-filter-tag="${escapeHtml(t)}">#${escapeHtml(t)}</button>`).join("")}
        </div>
      </header>

      <!-- Essential Copy / Export / Font Utility Bar -->
      <div class="reader-utility-bar">
        <div class="utility-group">
          <button id="copy-full-summary-btn" class="btn btn-secondary btn-sm" type="button">Copy Summary</button>
          <button id="copy-tldr-btn" class="action-chip" type="button">Copy TL;DR</button>
          <button id="download-md-btn" class="action-chip" type="button">Download .md</button>
          <button id="copy-link-btn" class="action-chip" type="button">Copy Link</button>
        </div>
        <div class="utility-group">
          <span class="mono-meta">Text:</span>
          <button id="font-dec-btn" class="action-chip" type="button" aria-label="Decrease reading font size">A−</button>
          <button id="font-inc-btn" class="action-chip" type="button" aria-label="Increase reading font size">A+</button>
        </div>
      </div>

      <div class="reader-tabs" role="tablist">
        <button class="reader-tab ${state.readerTab === "brief" ? "active" : ""}" data-reader-tab="brief">Brief &amp; Insights</button>
        <button class="reader-tab ${state.readerTab === "transcript" ? "active" : ""}" data-reader-tab="transcript">Transcript</button>
        <button class="reader-tab ${state.readerTab === "ask" ? "active" : ""}" data-reader-tab="ask">Chat About This Talk</button>
        <button class="reader-tab ${state.readerTab === "notes" ? "active" : ""}" data-reader-tab="notes">My Notes (${(e.notes || []).length})</button>
      </div>

      <div id="reader-tab-panel">${tabBody}</div>
    </div>
  `;

  // Essential Reader Utility Buttons
  document.getElementById("reader-back-btn")?.addEventListener("click", () => navigate(state.previousView || "feed"));
  document.getElementById("reader-bookmark-btn")?.addEventListener("click", () => toggleEntryField(e.id, "is_bookmarked", !e.is_bookmarked));
  document.getElementById("reader-read-btn")?.addEventListener("click", () => toggleEntryField(e.id, "is_read", !e.is_read));
  document.getElementById("copy-full-summary-btn")?.addEventListener("click", () => copyText(buildSummaryMarkdown(e), "Full Markdown summary copied!"));
  document.getElementById("copy-tldr-btn")?.addEventListener("click", () => {
    const share = `${e.title}\n\n${e.tldr || ""}${e.url ? `\n\nSource: ${e.url}` : ""}`;
    copyText(share, "TL;DR copied!");
  });
  document.getElementById("download-md-btn")?.addEventListener("click", () => {
    const slug = (e.slug || `kosh-entry-${e.id}`).slice(0, 60);
    downloadMarkdown(`${slug}.md`, buildSummaryMarkdown(e, { includeNotes: true }));
  });
  document.getElementById("copy-link-btn")?.addEventListener("click", () => {
    const link = `${window.location.origin}${window.location.pathname}#entry/${e.id}`;
    copyText(link, "Direct link copied!");
  });
  document.getElementById("font-dec-btn")?.addEventListener("click", () => adjustReaderFont(-1));
  document.getElementById("font-inc-btn")?.addEventListener("click", () => adjustReaderFont(1));

  document.querySelectorAll("[data-reader-tab]").forEach((btn) => {
    btn.addEventListener("click", () => { state.readerTab = btn.dataset.readerTab; renderReaderView(); });
  });

  document.querySelectorAll("[data-copy-quote-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const q = e.notable_quotes[Number(btn.dataset.copyQuoteIdx)];
      if (q) copyText(`“${q.quote}” — ${q.speaker || e.speaker || ""}`, "Quote copied!");
    });
  });

  document.querySelectorAll("[data-save-quote-idx]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const q = e.notable_quotes[Number(btn.dataset.saveQuoteIdx)];
      if (!q) return;
      await createNoteAction({
        entry_id: e.id,
        entry_title: e.title,
        highlight_text: q.quote,
        note_text: q.speaker ? `Quote by ${q.speaker}` : "",
        timestamp_sec: q.timestamp_sec,
        tags: ["quote"],
      });
    });
  });

  const txInput = document.getElementById("transcript-filter-input");
  if (txInput) {
    txInput.addEventListener("input", (ev) => {
      state.transcriptFilter = ev.target.value;
      renderReaderView();
      const refocused = document.getElementById("transcript-filter-input");
      if (refocused) { refocused.focus(); refocused.setSelectionRange(refocused.value.length, refocused.value.length); }
    });
  }
  document.getElementById("copy-transcript-btn")?.addEventListener("click", () => {
    const text = e.transcript_segments?.length
      ? e.transcript_segments.map((s) => `[${formatTimestamp(s.start)}] ${s.text}`).join("\n\n")
      : e.transcript_text || "";
    if (!text.trim()) { showToast("No transcript text available."); return; }
    copyText(text, "Transcript copied!");
  });

  document.querySelectorAll("[data-save-seg-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const filterTerm = state.transcriptFilter.trim().toLowerCase();
      const allSegs = e.transcript_segments?.length
        ? e.transcript_segments
        : (e.transcript_text || "").split(/\n{2,}/).filter(Boolean).map((text, idx) => ({ start: idx * 60, text }));
      const visible = filterTerm ? allSegs.filter((seg) => seg.text.toLowerCase().includes(filterTerm)) : allSegs;
      const seg = visible[Number(btn.dataset.saveSegIdx)];
      if (!seg) return;
      state.readerTab = "notes";
      renderReaderView();
      document.getElementById("note-highlight-input").value = seg.text;
      document.getElementById("note-ts-input").value = seg.start ?? "";
      document.getElementById("note-body-input").focus();
    });
  });

  // Multi-Turn Talk Chat Handlers
  if (state.readerTab === "ask") {
    wireBrowserKeyBar(renderReaderView);
    document.querySelectorAll("[data-echat-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => sendEntryChatMessage(e, btn.dataset.echatPrompt));
    });
    document.querySelectorAll("[data-copy-echat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const msg = (state.entryChats[e.id] || [])[Number(btn.dataset.copyEchat)];
        if (msg) copyText(msg.content, "Copied AI reply!");
      });
    });
    document.querySelectorAll("[data-save-echat-note]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = (state.entryChats[e.id] || [])[Number(btn.dataset.saveEchatNote)];
        if (msg) {
          await createNoteAction({
            entry_id: e.id,
            entry_title: e.title,
            highlight_text: "",
            note_text: msg.content,
            tags: ["ai-insight"],
          });
        }
      });
    });
    document.getElementById("clear-echat-btn")?.addEventListener("click", () => {
      state.entryChats[e.id] = [];
      renderReaderView();
    });
    document.getElementById("copy-entry-context-btn")?.addEventListener("click", () => {
      const q = document.getElementById("ask-entry-input").value.trim() || "Let's discuss the deepest insights and blind spots of this talk.";
      copyText(`${buildEntryContextText(e)}\n\nQuestion: ${q}`, "Copied talk context prompt!");
    });
    document.getElementById("ask-entry-form")?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const input = document.getElementById("ask-entry-input");
      const q = input.value.trim();
      if (!q) return;
      input.value = "";
      sendEntryChatMessage(e, q);
    });
    document.getElementById("ai-summarize-btn")?.addEventListener("click", async () => {
      state.aiLoading = true;
      renderReaderView();
      try {
        const res = await fetchJson(`/api/entries/${e.id}/summarize`, {
          method: "POST",
          body: JSON.stringify({ provider: state.selectedProvider || null }),
        });
        state.currentEntry = res.entry;
        state.readerTab = "brief";
        showToast(`Summarized with ${res.provider} (${res.model}).`);
      } catch (err) {
        showToast(err.message);
      } finally {
        state.aiLoading = false;
        renderReaderView();
      }
    });
  }

  document.getElementById("entry-note-form")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const highlight_text = document.getElementById("note-highlight-input").value.trim();
    const note_text = document.getElementById("note-body-input").value.trim();
    const tsRaw = document.getElementById("note-ts-input").value.trim();
    const tagsRaw = document.getElementById("note-tags-input").value;
    if (!highlight_text && !note_text) { showToast("Add a highlight or a note first."); return; }
    await createNoteAction({
      entry_id: e.id,
      entry_title: e.title,
      highlight_text,
      note_text,
      timestamp_sec: tsRaw ? Number(tsRaw) : null,
      tags: tagsRaw.split(",").map((s) => s.trim()).filter(Boolean),
    });
  });

  document.querySelectorAll("[data-delete-note]").forEach((btn) => {
    btn.addEventListener("click", () => deleteNoteAction(Number(btn.dataset.deleteNote)));
  });
}

function adjustReaderFont(delta) {
  const idx = FONT_SIZES.indexOf(state.readerFont);
  const next = FONT_SIZES[Math.max(0, Math.min(FONT_SIZES.length - 1, (idx === -1 ? 1 : idx) + delta))];
  state.readerFont = next;
  localStorage.setItem("kosh_reader_font", next);
  renderReaderView();
}

async function sendEntryChatMessage(entry, question) {
  if (!state.entryChats[entry.id]) state.entryChats[entry.id] = [];
  state.entryChats[entry.id].push({ role: "user", content: question });
  state.aiLoading = true;
  renderReaderView();

  try {
    if (state.mode === "server") {
      const res = await fetchJson(`/api/entries/${entry.id}/ask`, {
        method: "POST",
        body: JSON.stringify({ question, provider: state.selectedProvider || null }),
      });
      state.entryChats[entry.id].push({
        role: "assistant",
        content: res.answer,
        meta: `${res.provider_label || res.provider} · ${res.model}`,
      });
    } else {
      const history = state.entryChats[entry.id].slice(-6).map((m) => ({ role: m.role, content: m.content }));
      const messages = [
        {
          role: "system",
          content:
            "You are Kosh's reading partner. Discuss this specific talk clearly and insightfully in markdown, " +
            "grounded in its summary and transcript. Highlight practical mental models and India/Global relevance.\n\n" +
            buildEntryContextText(entry),
        },
        ...history,
      ];
      const res = await callBrowserLLM(messages);
      state.entryChats[entry.id].push({
        role: "assistant",
        content: res.answer,
        meta: res.provider_label,
      });
    }
  } catch (err) {
    state.entryChats[entry.id].push({
      role: "assistant",
      content: `**Could not reach AI provider:** ${err.message}\n\nTip: Paste your free OpenRouter or Groq key above (stored only in your browser) or click **Copy Context Prompt**.`,
      meta: "Info",
    });
  } finally {
    state.aiLoading = false;
    renderReaderView();
  }
}

// ---------- View 7: Sources & Watches ----------

function renderSourcesView() {
  const main = document.getElementById("main-content");
  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Priority Feeds &amp; Daily Keyword Watches</div>
        <h1 class="view-title">Sources &amp; Keyword Watches</h1>
        <p class="view-subtitle">
          Priority channels, Indian &amp; global podcasts, Davos/Raisina event feeds, and automated keyword rules.
        </p>
      </div>
      <div class="view-header-actions">
        <button id="add-source-inline-btn" class="btn btn-primary" type="button">+ Add Source / Watch</button>
      </div>
    </section>

    <div class="pipeline-callout">
      <div>
        <strong>Automated 2-Hour Feed Sync + Daily New Channel Discovery</strong>
        <p>Every 2 hours, GitHub Actions scans rotating priority feeds, filters for genuinely intriguing talks with NVIDIA Nemotron 3 Ultra 550B, pulls transcripts, updates patterns, and publishes live. Once daily, it discovers +100 to +500 brand-new non-repeating channels.</p>
      </div>
      <span class="badge badge-india">Every 2 Hours</span>
    </div>

    <div class="filter-bar">
      <div class="filter-pills">
        ${[
          ["all", "All Sources"],
          ["youtube_channel", "YouTube Channels"],
          ["podcast_rss", "Podcast RSS"],
          ["event_feed", "Event Feeds"],
          ["keyword_watch", "Keyword Watches"],
        ]
          .map(([val, label]) => `<button class="pill-btn ${state.sourceTypeFilter === val ? "active" : ""}" data-source-filter="${val}">${label}</button>`)
          .join("")}
      </div>
    </div>

    <div class="sources-grid">
      ${
        state.sources.length
          ? state.sources
              .map(
                (src) => `
            <article class="source-card ${src.is_active ? "" : "is-paused"}">
              <div>
                <div class="entry-meta-left">
                  <span class="badge ${src.region === "india" ? "badge-india" : "badge-global"}">${src.region === "india" ? "India" : "Global"}</span>
                  <span class="badge badge-neutral">${escapeHtml(sourceTypeLabel(src.source_type))}</span>
                  ${src.category_name ? `<span class="badge badge-neutral">${escapeHtml(src.category_name)}</span>` : ""}
                </div>
                <h3 class="source-title">${escapeHtml(src.name)}</h3>
                <p class="source-desc">${escapeHtml(src.description || "No description provided.")}</p>
                ${
                  (src.keywords || []).length
                    ? `<div class="tag-row" style="margin-top:10px;">${src.keywords.map((k) => `<span class="tag-chip">${escapeHtml(k)}</span>`).join("")}</div>`
                    : ""
                }
              </div>
              <div class="source-footer">
                <span class="mono-meta">${pluralize(src.entry_count || 0, "entry", "entries")} · ${src.is_active ? "Active" : "Paused"}</span>
                <div class="entry-actions">
                  ${src.url ? `<a class="action-chip" href="${escapeHtml(src.url)}" target="_blank" rel="noopener noreferrer">Open ↗</a>` : ""}
                </div>
              </div>
            </article>`
              )
              .join("")
          : `<div class="empty-state"><h3>No sources in this view</h3><p>Add a channel, podcast RSS, or keyword watch.</p></div>`
      }
    </div>
  `;

  document.getElementById("add-source-inline-btn")?.addEventListener("click", () => openModal("source"));
  document.querySelectorAll("[data-source-filter]").forEach((btn) => {
    btn.addEventListener("click", () => { state.sourceTypeFilter = btn.dataset.sourceFilter; loadCurrentView(); });
  });
}

// ---------- View 8: My Library ----------

function renderLibraryView() {
  const main = document.getElementById("main-content");
  const body =
    state.libraryTab === "bookmarks"
      ? `<div class="entry-list">
          ${
            state.entries.length
              ? state.entries.map((e) => renderEntryCard(e)).join("")
              : `<div class="empty-state"><h3>No saved talks yet</h3><p>Click “Save” on any talk to build your reading shelf.</p></div>`
          }
        </div>`
      : `
        <div class="transcript-toolbar">
          <input id="library-notes-search" class="transcript-filter-input" type="search" value="${escapeHtml(state.notesQuery)}" placeholder="Filter your saved quotes and notes…" />
          <button id="copy-all-notes-btn" class="btn btn-secondary btn-sm" type="button">Copy All Notes</button>
          <span class="mono-meta">${pluralize(state.notes.length, "note", "notes")}</span>
        </div>
        <div class="note-list">
          ${
            state.notes.length
              ? state.notes
                  .map(
                    (n) => `
                <article class="note-card">
                  ${n.highlight_text ? `<blockquote class="note-quote">“${escapeHtml(n.highlight_text)}”</blockquote>` : ""}
                  ${n.note_text ? `<p class="note-body">${escapeHtml(n.note_text)}</p>` : ""}
                  <div class="note-footer">
                    <div>
                      <button class="action-chip" data-open-entry="${n.entry_id}">From: ${escapeHtml(n.entry_title || "Entry")}</button>
                      ${n.timestamp_sec !== null && n.timestamp_sec !== undefined ? `<span class="timestamp-pill" style="margin-left:6px;">${formatTimestamp(n.timestamp_sec)}</span>` : ""}
                    </div>
                    <div class="entry-actions">
                      ${(n.tags || []).map((t) => `<span class="tag-chip">#${escapeHtml(t)}</span>`).join("")}
                      <button class="btn btn-danger-ghost btn-sm" data-delete-lib-note="${n.id}">Delete</button>
                    </div>
                  </div>
                </article>`
                  )
                  .join("")
              : `<div class="empty-state"><h3>No highlights or notes yet</h3><p>Save standout quotes while reading or chatting.</p></div>`
          }
        </div>
      `;

  main.innerHTML = `
    <section class="view-header">
      <div>
        <div class="view-eyebrow">Personal Knowledge Graph</div>
        <h1 class="view-title">My Library &amp; Notes</h1>
        <p class="view-subtitle">Your saved talks, highlighted quotes, and personal syntheses.</p>
      </div>
    </section>

    <div class="library-tabs">
      <button class="pill-btn ${state.libraryTab === "bookmarks" ? "active" : ""}" data-library-tab="bookmarks">Saved Talks (${state.entries.length})</button>
      <button class="pill-btn ${state.libraryTab === "notes" ? "active" : ""}" data-library-tab="notes">Highlights &amp; Notes (${state.notes.length})</button>
    </div>
    ${body}
  `;

  document.querySelectorAll("[data-library-tab]").forEach((btn) => {
    btn.addEventListener("click", () => { state.libraryTab = btn.dataset.libraryTab; renderLibraryView(); });
  });
  let debounce = null;
  document.getElementById("library-notes-search")?.addEventListener("input", (ev) => {
    state.notesQuery = ev.target.value;
    clearTimeout(debounce);
    debounce = setTimeout(() => loadCurrentView(), 200);
  });
  document.getElementById("copy-all-notes-btn")?.addEventListener("click", () => {
    const md = state.notes
      .map((n) => `### ${n.entry_title || "Note"}\n${n.highlight_text ? `> “${n.highlight_text}”\n` : ""}${n.note_text || ""}\n`)
      .join("\n");
    copyText(md || "No notes yet.", "Copied all notes!");
  });
  document.querySelectorAll("[data-delete-lib-note]").forEach((btn) => {
    btn.addEventListener("click", () => deleteNoteAction(Number(btn.dataset.deleteLibNote)));
  });
}

// ---------- Mutations ----------

async function toggleEntryField(entryId, field, value) {
  if (state.mode === "server") {
    await fetchJson(`/api/entries/${entryId}`, { method: "PATCH", body: JSON.stringify({ [field]: value }) });
  } else {
    localPrefs.flags[entryId] = { ...(localPrefs.flags[entryId] || {}), [field]: value };
    saveLocal("kosh_entry_flags_v1", localPrefs.flags);
  }
  await refreshMetadata();
  await loadCurrentView();
  if (field === "is_bookmarked") showToast(value ? "Saved to My Library." : "Removed from Saved.");
  if (field === "is_read") showToast(value ? "Marked as read." : "Marked as unread.");
}

async function createNoteAction(payload) {
  if (state.mode === "server") {
    await fetchJson("/api/notes", { method: "POST", body: JSON.stringify(payload) });
  } else {
    localPrefs.notes.unshift({ id: Date.now(), ...payload, created_at: new Date().toISOString() });
    saveLocal("kosh_local_notes_v1", localPrefs.notes);
  }
  await refreshMetadata();
  await loadCurrentView();
  showToast("Saved to your Knowledge Library.");
}

async function deleteNoteAction(noteId) {
  if (state.mode === "server") {
    await fetchJson(`/api/notes/${noteId}`, { method: "DELETE" });
  } else {
    localPrefs.notes = localPrefs.notes.filter((n) => n.id !== noteId);
    saveLocal("kosh_local_notes_v1", localPrefs.notes);
  }
  await refreshMetadata();
  await loadCurrentView();
  showToast("Note deleted.");
}

// ---------- Navigation & Modals ----------

function openEntry(entryId, initialTab = "brief") {
  if (state.view !== "reader") state.previousView = state.view;
  state.currentEntryId = Number(entryId);
  state.readerTab = initialTab;
  state.transcriptFilter = "";
  state.view = "reader";
  window.scrollTo({ top: 0, behavior: "smooth" });
  renderSidebarMetadata();
  loadCurrentView();
}

function navigate(view) {
  state.view = view;
  if (view !== "reader") state.currentEntryId = null;
  closeMobileSidebar();
  window.scrollTo({ top: 0, behavior: "instant" });
  renderSidebarMetadata();
  loadCurrentView();
}

function openModal(tab = "entry") { document.getElementById("add-modal").hidden = false; switchModalTab(tab); }
function closeModal() { document.getElementById("add-modal").hidden = true; }
function switchModalTab(tab) {
  document.querySelectorAll(".modal-tab").forEach((btn) => {
    const active = btn.dataset.modalTab === tab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.getElementById("create-entry-form").hidden = tab !== "entry";
  document.getElementById("create-source-form").hidden = tab !== "source";
}

async function handleCreateEntry(ev) {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  const payload = {
    title: String(fd.get("title") || "").trim(),
    url: String(fd.get("url") || "").trim(),
    speaker: String(fd.get("speaker") || "").trim(),
    organization: String(fd.get("organization") || "").trim(),
    duration_seconds: Math.max(0, Math.round(Number(fd.get("duration_minutes") || 0) * 60)),
    region: fd.get("region"),
    category_slug: fd.get("category_slug"),
    media_type: fd.get("media_type"),
    tldr: String(fd.get("tldr") || "").trim(),
    key_takeaways: String(fd.get("takeaways") || "").split("\n").map((s) => s.trim()).filter(Boolean),
    transcript_text: String(fd.get("transcript_text") || "").trim(),
    tags: String(fd.get("tags") || "").split(",").map((s) => s.trim()).filter(Boolean),
  };

  let createdId;
  if (state.mode === "server") {
    const created = await fetchJson("/api/entries", { method: "POST", body: JSON.stringify(payload) });
    createdId = created.id;
  } else {
    createdId = Date.now();
    localPrefs.customEntries.unshift({
      id: createdId,
      ...payload,
      category_name: categoryNameBySlug(payload.category_slug),
      published_at: new Date().toISOString().slice(0, 10),
      read_time_minutes: 3,
      status: payload.tldr ? "summarized" : "queued",
      is_read: false,
      is_bookmarked: false,
      mental_models: [],
      contrarian_takes: [],
      notable_quotes: [],
      chapters: [],
      transcript_segments: [],
    });
    saveLocal("kosh_local_entries_v1", localPrefs.customEntries);
  }
  ev.target.reset();
  closeModal();
  await refreshMetadata();
  showToast("Saved to your Knowledge Place.");
  openEntry(createdId);
}

async function handleCreateSource(ev) {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  const payload = {
    name: String(fd.get("name") || "").trim(),
    source_type: fd.get("source_type"),
    url: String(fd.get("url") || "").trim(),
    feed_url: String(fd.get("feed_url") || "").trim(),
    region: fd.get("region"),
    category_slug: fd.get("category_slug"),
    keywords: String(fd.get("keywords") || "").split(",").map((s) => s.trim()).filter(Boolean),
    description: String(fd.get("description") || "").trim(),
  };
  if (state.mode === "server") {
    await fetchJson("/api/sources", { method: "POST", body: JSON.stringify(payload) });
  } else {
    localPrefs.customSources.unshift({
      id: Date.now(),
      ...payload,
      category_name: categoryNameBySlug(payload.category_slug),
      is_active: true,
      entry_count: 0,
    });
    saveLocal("kosh_local_sources_v1", localPrefs.customSources);
  }
  ev.target.reset();
  closeModal();
  await refreshMetadata();
  showToast("Added source to your discovery list.");
  navigate("sources");
}

function openMobileSidebar() {
  document.getElementById("sidebar").classList.add("open");
  document.getElementById("sidebar-backdrop").hidden = false;
}
function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebar-backdrop").hidden = true;
}

function updateReadingProgress() {
  const bar = document.getElementById("reading-progress");
  if (state.view !== "reader") { bar.style.width = "0%"; return; }
  const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
  const pct = maxScroll > 0 ? Math.min(100, Math.round((window.scrollY / maxScroll) * 100)) : 0;
  bar.style.width = `${pct}%`;
}

function bindGlobalEvents() {
  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", (ev) => { ev.preventDefault(); navigate(el.dataset.nav); });
  });
  document.querySelectorAll(".region-btn").forEach((btn) => {
    btn.addEventListener("click", () => { state.region = btn.dataset.region; renderSidebarMetadata(); loadCurrentView(); });
  });
  document.getElementById("category-list").addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-category]");
    if (!btn) return;
    state.category = btn.dataset.category;
    state.tagFilter = "";
    navigate("feed");
  });

  document.getElementById("main-content").addEventListener("click", async (ev) => {
    const openBtn = ev.target.closest("[data-open-entry]");
    if (openBtn) { openEntry(openBtn.dataset.openEntry, "brief"); return; }

    const chatBtn = ev.target.closest("[data-open-entry-chat]");
    if (chatBtn) { openEntry(chatBtn.dataset.openEntryChat, "ask"); return; }

    const copyCardBtn = ev.target.closest("[data-copy-card-summary]");
    if (copyCardBtn) {
      const id = Number(copyCardBtn.dataset.copyCardSummary);
      const pool = [...(state.digest?.entries || []), ...(state.entries || [])];
      const found = pool.find((x) => x.id === id);
      if (found) copyText(buildSummaryMarkdown(found), "Summary copied!");
      return;
    }

    const bmBtn = ev.target.closest("[data-toggle-bookmark]");
    if (bmBtn) { await toggleEntryField(Number(bmBtn.dataset.toggleBookmark), "is_bookmarked", !bmBtn.classList.contains("active")); return; }

    const readBtn = ev.target.closest("[data-toggle-read]");
    if (readBtn) { await toggleEntryField(Number(readBtn.dataset.toggleRead), "is_read", !readBtn.classList.contains("active")); return; }

    const tagBtn = ev.target.closest("[data-filter-tag]");
    if (tagBtn) { state.tagFilter = tagBtn.dataset.filterTag; state.category = "all"; navigate("feed"); }
  });

  const searchInput = document.getElementById("global-search-input");
  const clearBtn = document.getElementById("clear-search-btn");
  let searchTimer = null;
  searchInput.addEventListener("input", () => {
    state.searchQuery = searchInput.value;
    clearBtn.hidden = !state.searchQuery;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      if (state.view !== "feed") { state.view = "feed"; renderSidebarMetadata(); }
      loadCurrentView();
    }, 220);
  });
  document.getElementById("search-form").addEventListener("submit", (ev) => { ev.preventDefault(); state.searchQuery = searchInput.value; navigate("feed"); });
  clearBtn.addEventListener("click", () => { searchInput.value = ""; state.searchQuery = ""; clearBtn.hidden = true; loadCurrentView(); searchInput.focus(); });

  document.getElementById("theme-toggle-btn").addEventListener("click", toggleTheme);
  document.getElementById("open-add-modal-btn").addEventListener("click", () => openModal("entry"));
  document.getElementById("close-add-modal-btn").addEventListener("click", closeModal);
  document.querySelectorAll("[data-close-modal]").forEach((btn) => btn.addEventListener("click", closeModal));
  document.getElementById("add-modal").addEventListener("click", (ev) => { if (ev.target.id === "add-modal") closeModal(); });
  document.querySelectorAll(".modal-tab").forEach((btn) => btn.addEventListener("click", () => switchModalTab(btn.dataset.modalTab)));
  document.getElementById("create-entry-form").addEventListener("submit", handleCreateEntry);
  document.getElementById("create-source-form").addEventListener("submit", handleCreateSource);
  document.getElementById("open-sidebar-btn").addEventListener("click", openMobileSidebar);
  document.getElementById("close-sidebar-btn").addEventListener("click", closeMobileSidebar);
  document.getElementById("sidebar-backdrop").addEventListener("click", closeMobileSidebar);
  window.addEventListener("scroll", updateReadingProgress, { passive: true });
  window.addEventListener("hashchange", () => { applyHashToState(); renderSidebarMetadata(); loadCurrentView(); });

  document.addEventListener("keydown", (ev) => {
    const tag = document.activeElement?.tagName;
    const isTyping = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (ev.key === "Escape") { closeModal(); closeMobileSidebar(); return; }
    if (isTyping) return;
    if (ev.key === "/") { ev.preventDefault(); searchInput.focus(); }
    else if (ev.key.toLowerCase() === "n") { ev.preventDefault(); openModal("entry"); }
    else if (ev.key.toLowerCase() === "d") { ev.preventDefault(); toggleTheme(); }
  });
}

async function bootstrap() {
  initTheme();
  bindGlobalEvents();
  applyHashToState();
  await detectMode();
  await refreshMetadata();
  await loadCurrentView();
}

bootstrap();
