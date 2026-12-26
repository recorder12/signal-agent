"""Direct HTTP calls to Gemini and Claude. No SDK and no agent framework."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .budget import Budget
from .pricing import cost_usd, worst_case_usd


class ModelError(Exception):
    pass


class Rejected(ModelError):
    """The provider refused the request, so nothing was billed."""


@dataclass
class Reply:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


def _post(url: str, headers: dict[str, str], body: dict, timeout: int = 120) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"content-type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        kind = Rejected if 400 <= e.code < 500 else ModelError
        raise kind(f"HTTP {e.code}: {detail}") from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise ModelError(str(e)) from e


class Gemini:
    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite", post=_post):
        self.api_key, self.model, self.post = api_key, model, post

    def ask(self, prompt: str, max_output_tokens: int = 4096) -> Reply:
        data = self.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.api_key},
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"maxOutputTokens": max_output_tokens,
                                  "responseMimeType": "application/json"}})
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError) as e:
            raise ModelError("Gemini returned no text") from e
        usage = data.get("usageMetadata", {})
        return Reply(text, self.model, usage.get("promptTokenCount", 0),
                     usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0))


class Claude:
    """Every call goes through the budget. There is no way to call it without one."""

    def __init__(self, api_key: str, model: str, budget: Budget, post=_post):
        self.api_key, self.model, self.budget, self.post = api_key, model, budget, post

    def ask(self, prompt: str, max_output_tokens: int = 4096) -> Reply:
        reservation = self.budget.reserve(worst_case_usd(self.model, prompt, max_output_tokens))
        try:
            data = self.post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                {"model": self.model, "max_tokens": max_output_tokens,
                 "messages": [{"role": "user", "content": prompt}]})
        except Rejected:
            self.budget.release(reservation)
            raise
        # A timeout or 5xx keeps its reservation: the call may have been billed.
        usage = data.get("usage", {})
        tokens_in = (usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                     + usage.get("cache_creation_input_tokens", 0))
        tokens_out = usage.get("output_tokens", 0)
        if not usage:
            raise ModelError("Claude reply had no usage data")
        cost = cost_usd(self.model, tokens_in, tokens_out)
        self.budget.settle(reservation, cost)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        if not text:
            raise ModelError("Claude returned no text")
        return Reply(text, self.model, tokens_in, tokens_out, cost)
