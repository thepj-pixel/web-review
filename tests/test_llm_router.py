"""Unit tests for the free open-model LLM fallback router."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from backend import llm_router


class LLMRouterTests(unittest.TestCase):
    def test_google_disabled_by_default_and_keys_never_leaked(self) -> None:
        with patch.dict(
            os.environ,
            {
                "KOSH_PROVIDER_ORDER": "nvidia,openrouter,groq,mistral,ollama,gemini",
                "NVIDIA_API_KEY": "nvapi-secret-test",
                "OPENROUTER_API_KEY": "sk-or-secret-test",
                "GROQ_API_KEY": "gsk-secret-test",
                "ENABLE_GOOGLE_AI": "false",
            },
            clear=False,
        ):
            status = llm_router.get_provider_status()
            self.assertFalse(status["google_enabled"])
            names = [p["name"] for p in status["providers"]]
            self.assertEqual(names, ["nvidia", "openrouter", "groq", "mistral", "ollama"])
            self.assertNotIn("gemini", names)
            serialized = str(status)
            self.assertNotIn("nvapi-secret-test", serialized)
            self.assertNotIn("sk-or-secret-test", serialized)

    def test_extract_json_handles_fenced_and_raw_json(self) -> None:
        raw = 'Here is the brief:\n```json\n{"tldr": "Short", "tags": ["india"]}\n```'
        parsed = llm_router._extract_json_object(raw)
        self.assertEqual(parsed["tldr"], "Short")
        self.assertEqual(parsed["tags"], ["india"])

    def test_automatic_fallback_on_provider_failure(self) -> None:
        calls: list[str] = []

        def fake_call(spec, _messages, **_kwargs):
            calls.append(spec.name)
            if spec.name == "nvidia":
                raise RuntimeError("rate limited")
            return "Fallback answer works."

        with patch.dict(
            os.environ,
            {
                "KOSH_PROVIDER_ORDER": "nvidia,groq",
                "NVIDIA_API_KEY": "nv-test",
                "GROQ_API_KEY": "gsk-test",
            },
            clear=False,
        ):
            with patch.object(llm_router, "_call_openai_compatible", side_effect=fake_call):
                result = llm_router.chat_complete([{"role": "user", "content": "hi"}])
                self.assertEqual(calls, ["nvidia", "groq"])
                self.assertEqual(result["provider"], "groq")
                self.assertEqual(result["content"], "Fallback answer works.")


if __name__ == "__main__":
    unittest.main()
