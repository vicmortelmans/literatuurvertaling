"""Minimale OpenAI-compatibele client voor OpenRouter en OpenAI.

Geen SDK: alleen requests. Logt elke call met tokens en kosten.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import requests

from common import LOGS_DIR, cost_usd, load_env, log_api, now_iso, total_spent_usd


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, model: str, base_url: str | None = None,
                 temperature: float = 0.3, max_tokens: int = 12000,
                 timeout: int = 600, max_retries: int = 3,
                 stage: str = "", section: str = "", tag: str = "",
                 reasoning: dict | None = None, request_delay: float = 0.0,
                 cost_limit: float = 0.0):
        load_env()
        self.model = model
        self.stage = stage
        self.section = section
        self.tag = tag
        self.reasoning = reasoning
        self.request_delay = request_delay
        self.cost_limit = cost_limit
        self.last_usage: dict = {}
        self.last_cost: float = 0.0
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max_retries

        if base_url and "openrouter" in base_url:
            self.base_url = base_url.rstrip("/")
            self.api_key = os.environ.get("OPENROUTER_API_KEY", "")
            self.provider = "openrouter"
        elif model.startswith("anthropic/"):
            self.base_url = "https://api.anthropic.com/v1"
            self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
            self.provider = "anthropic"
        elif model.startswith("google/"):
            self.base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
            self.api_key = os.environ.get("GOOGLE_API_KEY", "")
            self.provider = "google"
        else:
            self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
            self.api_key = os.environ.get("OPENAI_API_KEY", "")
            self.provider = "openai"

    def _headers(self) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.provider == "openrouter":
            headers["HTTP-Referer"] = "https://localhost/literatuurvertaling"
            headers["X-Title"] = "literatuurvertaling"
        return headers

    def chat(self, system: str, user: str) -> str:
        if not self.api_key:
            raise LLMError(
                f"Geen API-key gevonden voor provider '{self.provider}'. "
                "Zet OPENROUTER_API_KEY in .env."
            )
        if self.cost_limit and total_spent_usd() >= self.cost_limit:
            raise LLMError(
                f"Kostenplafond bereikt: ${total_spent_usd():.2f} van ${self.cost_limit:.2f}. "
                "Verhoog cost_limit_usd in config/models.yaml of controleer het tegoed."
            )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.reasoning:
            payload["reasoning"] = self.reasoning
        digest = hashlib.sha256((system + "\x00" + user).encode()).hexdigest()[:16]
        last_error = None
        for attempt in range(1, self.max_retries + 1):
            if self.request_delay:
                time.sleep(self.request_delay)
            started = time.time()
            try:
                resp = requests.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                last_error = f"netwerkfout: {exc}"
            else:
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"].get("content") or ""
                    if not content.strip():
                        last_error = (
                            "lege respons (waarschijnlijk is het tokenbudget opgegaan aan "
                            f"redeneren; finish_reason={data['choices'][0].get('finish_reason')})"
                        )
                        break
                    usage = data.get("usage") or {}
                    details = usage.get("completion_tokens_details") or {}
                    record = {
                        "ts": now_iso(),
                        "provider": self.provider,
                        "model": self.model,
                        "stage": self.stage,
                        "section": self.section,
                        "tag": self.tag,
                        "prompt_sha": digest,
                        "prompt_tokens": usage.get("prompt_tokens", 0),
                        "completion_tokens": usage.get("completion_tokens", 0),
                        "reasoning_tokens": details.get("reasoning_tokens", 0),
                        "cost_usd": cost_usd(
                            self.model,
                            usage.get("prompt_tokens", 0),
                            usage.get("completion_tokens", 0),
                        ),
                        "latency_s": round(time.time() - started, 1),
                        "attempt": attempt,
                    }
                    log_api(record)
                    self.last_usage = usage
                    self.last_cost = record["cost_usd"]
                    return content

                last_error = f"HTTP {resp.status_code}: {resp.text[:500]}"
                if resp.status_code in (400, 401, 403, 404):
                    break
                if resp.status_code in (402, 429):
                    header = resp.headers.get("Retry-After", "")
                    retry_after = int(header) if header.isdigit() else 0
                    wait = min(300, max(retry_after, 10 * attempt))
                    print(
                        f"  {resp.status_code} van {self.provider}; wacht {wait}s "
                        f"(poging {attempt}/{self.max_retries})",
                        file=sys.stderr, flush=True,
                    )
                    time.sleep(wait)
                    continue
            sleep = min(60, 2 ** attempt)
            time.sleep(sleep)

        record = {
            "ts": now_iso(), "provider": self.provider, "model": self.model,
            "stage": self.stage, "section": self.section, "tag": self.tag,
            "prompt_sha": digest,
            "error": last_error,
        }
        log_api(record)
        raise LLMError(f"API-call mislukt ({self.model}): {last_error}")


class MockClient:
    """Levert deterministische pseudo-vertalingen: test de pijplijn gratis."""

    def __init__(self, *args, **kwargs):
        self.model = "mock/dry-run"
        self.provider = "mock"
        self.last_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.last_cost = 0.0

    def chat(self, system: str, user: str) -> str:
        # De gebruikersprompt bevat de blokken in <p id="...">vorm.
        import re

        blocks = re.findall(r'<(p|verse) id="([^"]+)">(.*?)</\1>', user, flags=re.S)
        if not blocks:
            return "OK"
        out = []
        for tag, bid, text in blocks:
            if tag == "verse":
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                out.append(f'<verse id="{bid}">' + "\n".join("[NL] " + ln for ln in lines) + "</verse>")
            else:
                out.append(f'<p id="{bid}">[NL] {text}</p>')
        return "\n".join(out)
