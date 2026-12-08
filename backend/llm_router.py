"""Multi-provider free open-model LLM router for Kosh.

Supports OpenAI-compatible free endpoints with automatic fallback:
  1. NVIDIA NIM (primary open-model free tier)
  2. OpenRouter (:free lane)
  3. Groq (fast open-model free tier)
  4. Mistral (free tier)
  5. Ollama (100% free local open models)
Google Gemini is disabled by default unless ENABLE_GOOGLE_AI=true.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def load_dotenv(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    target = env_path or ENV_PATH
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    label: str
    base_url: str
    model: str
    api_key: str
    requires_key: bool = True
    extra_headers: dict[str, str] | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) if self.requires_key else bool(self.base_url)


def get_configured_providers() -> list[ProviderSpec]:
    """Return ordered list of free open-model providers from environment."""
    load_dotenv()

    order_raw = os.environ.get(
        "KOSH_PROVIDER_ORDER",
        "nvidia,nvidia_super,openrouter,groq,nvidia_glm,mistral,ollama",
    )
    order = [p.strip().lower() for p in order_raw.split(",") if p.strip()]

    enable_google = os.environ.get("ENABLE_GOOGLE_AI", "false").lower() in (
        "1",
        "true",
        "yes",
    )

    nvidia_key = os.environ.get("NVIDIA_API_KEY", "").strip()
    specs: dict[str, ProviderSpec] = {
        "nvidia": ProviderSpec(
            name="nvidia",
            label="NVIDIA NIM — Nemotron 3 Ultra 550B",
            base_url="https://integrate.api.nvidia.com/v1/chat/completions",
            model=os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b"),
            api_key=nvidia_key,
        ),
        "nvidia_super": ProviderSpec(
            name="nvidia_super",
            label="NVIDIA NIM — Nemotron 3.5 Super 120B",
            base_url="https://integrate.api.nvidia.com/v1/chat/completions",
            model=os.environ.get(
                "NVIDIA_SUPER_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"
            ),
            api_key=nvidia_key,
        ),
        "nvidia_glm": ProviderSpec(
            name="nvidia_glm",
            label="NVIDIA NIM — GLM 5.3 / Mistral Large 4",
            base_url="https://integrate.api.nvidia.com/v1/chat/completions",
            model=os.environ.get("NVIDIA_GLM_MODEL", "z-ai/glm-5.3-flash"),
            api_key=nvidia_key,
        ),
        "openrouter": ProviderSpec(
            name="openrouter",
            label="OpenRouter Free — Nemotron 3 Ultra 550B",
            base_url="https://openrouter.ai/api/v1/chat/completions",
            model=os.environ.get(
                "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"
            ),
            api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
            extra_headers={
                "HTTP-Referer": "https://github.com/thepj-pixel/web-review",
                "X-Title": "Kosh Knowledge Place",
            },
        ),
        "groq": ProviderSpec(
            name="groq",
            label="Groq Free — GPT-OSS 120B",
            base_url="https://api.groq.com/openai/v1/chat/completions",
            model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
            api_key=os.environ.get("GROQ_API_KEY", "").strip(),
        ),
        "mistral": ProviderSpec(
            name="mistral",
            label="Mistral (Free Tier)",
            base_url="https://api.mistral.ai/v1/chat/completions",
            model=os.environ.get("MISTRAL_MODEL", "mistral-small-latest"),
            api_key=os.environ.get("MISTRAL_API_KEY", "").strip(),
        ),
        "ollama": ProviderSpec(
            name="ollama",
            label="Ollama (Local Free Models)",
            base_url=os.environ.get(
                "OLLAMA_BASE_URL", "http://localhost:11434/v1"
            ).rstrip("/")
            + "/chat/completions",
            model=os.environ.get("OLLAMA_MODEL", "llama3.2"),
            api_key="ollama",
            requires_key=False,
        ),
    }

    if enable_google and "gemini" in order:
        specs["gemini"] = ProviderSpec(
            name="gemini",
            label="Google Gemini (Opt-in Fallback)",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            model=os.environ.get("GEMINI_MODEL", "gemini-2.0-flash"),
            api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        )

    ordered: list[ProviderSpec] = []
    for name in order:
        if name in specs:
            ordered.append(specs[name])
    return ordered


def get_provider_status() -> dict[str, Any]:
    """Return safe public status of configured providers (never exposes keys)."""
    providers = get_configured_providers()
    return {
        "google_enabled": os.environ.get("ENABLE_GOOGLE_AI", "false").lower()
        in ("1", "true", "yes"),
        "providers": [
            {
                "name": p.name,
                "label": p.label,
                "model": p.model,
                "configured": p.is_configured,
                "local": not p.requires_key,
            }
            for p in providers
        ],
    }


def _call_openai_compatible(
    spec: ProviderSpec,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.25,
    max_tokens: int = 2400,
    timeout: int = 25,
) -> str:
    payload = {
        "model": spec.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {spec.api_key}",
        "User-Agent": "KoshKnowledgeEngine/0.1",
    }
    if spec.extra_headers:
        headers.update(spec.extra_headers)

    req = urllib.request.Request(
        spec.base_url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"{spec.name} returned no completion choices")
    content = choices[0].get("message", {}).get("content", "")
    if not content:
        raise RuntimeError(f"{spec.name} returned empty content")
    return content.strip()


def chat_complete(
    messages: list[dict[str, str]],
    *,
    preferred_provider: str | None = None,
    temperature: float = 0.25,
    max_tokens: int = 2400,
) -> dict[str, Any]:
    """Call the first working free open-model provider with automatic fallback."""
    providers = [p for p in get_configured_providers() if p.is_configured]
    if preferred_provider:
        preferred = preferred_provider.strip().lower()
        providers.sort(key=lambda p: 0 if p.name == preferred else 1)

    if not providers:
        raise RuntimeError(
            "No AI providers configured. Add NVIDIA_API_KEY, OPENROUTER_API_KEY, "
            "GROQ_API_KEY, MISTRAL_API_KEY, or run Ollama locally."
        )

    errors: list[str] = []
    for spec in providers:
        try:
            text = _call_openai_compatible(
                spec,
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return {
                "provider": spec.name,
                "provider_label": spec.label,
                "model": spec.model,
                "content": text,
            }
        except urllib.error.HTTPError as exc:
            errors.append(f"{spec.name}: HTTP {exc.code}")
        except Exception as exc:
            errors.append(f"{spec.name}: {type(exc).__name__}")

    raise RuntimeError(
        "All configured free LLM providers failed (" + "; ".join(errors) + ")."
    )


def _extract_json_object(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def summarize_transcript(
    *,
    title: str,
    speaker: str,
    transcript_text: str,
    region: str = "india",
    category_name: str = "",
    preferred_provider: str | None = None,
) -> dict[str, Any]:
    """Distill a raw transcript into structured Kosh editorial knowledge JSON."""
    trimmed = transcript_text.strip()[:28000]
    system_prompt = (
        "You are an editorial research analyst for Kosh, an India-first, global-lens "
        "knowledge engine ('learning the boring things to make beautiful work'). "
        "Return ONLY valid JSON with these exact keys: "
        '"tldr" (string, 2-3 crisp sentences), '
        '"summary_markdown" (string, structured markdown with ### headings), '
        '"key_takeaways" (array of 3-5 concise strings), '
        '"mental_models" (array of 2-4 reusable principles or boring fundamentals), '
        '"contrarian_takes" (array of 1-3 non-obvious ideas), '
        '"tags" (array of 3-6 lowercase slug tags).'
    )
    user_prompt = (
        f"Title: {title}\n"
        f"Speaker: {speaker or 'Unknown'}\n"
        f"Region Focus: {region}\n"
        f"Category: {category_name or 'General'}\n\n"
        f"Transcript:\n{trimmed}"
    )
    result = chat_complete(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        preferred_provider=preferred_provider,
        temperature=0.2,
        max_tokens=1800,
    )
    parsed = _extract_json_object(result["content"])
    return {
        "provider": result["provider"],
        "model": result["model"],
        "tldr": str(parsed.get("tldr", "")).strip(),
        "summary_markdown": str(parsed.get("summary_markdown", "")).strip(),
        "key_takeaways": [str(x).strip() for x in parsed.get("key_takeaways", []) if str(x).strip()],
        "mental_models": [str(x).strip() for x in parsed.get("mental_models", []) if str(x).strip()],
        "contrarian_takes": [str(x).strip() for x in parsed.get("contrarian_takes", []) if str(x).strip()],
        "tags": [str(x).strip().lower() for x in parsed.get("tags", []) if str(x).strip()],
    }


def ask_knowledge_context(
    *,
    question: str,
    context_text: str,
    preferred_provider: str | None = None,
) -> dict[str, Any]:
    """Answer a user question grounded in an entry's transcript or library snippets."""
    system_prompt = (
        "You are Kosh's research assistant. Answer clearly, concisely, and directly "
        "using the provided transcript/summary context. Highlight practical mental models "
        "and foundational facts. If the context does not cover part of the question, say so plainly."
    )
    user_prompt = f"Context:\n{context_text[:24000]}\n\nQuestion: {question.strip()}"
    result = chat_complete(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        preferred_provider=preferred_provider,
        temperature=0.3,
        max_tokens=1400,
    )
    return {
        "answer": result["content"],
        "provider": result["provider"],
        "provider_label": result["provider_label"],
        "model": result["model"],
    }
