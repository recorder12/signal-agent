"""Direct HTTP calls to Gemini and Claude. No SDK and no agent framework."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .budget import Budget
from .pricing import GEMINI_LITE, cost_usd, worst_case_usd


# Claude caches a prompt start of 512 tokens or more. Shorter text gains nothing.
CACHE_MIN_CHARS = 2400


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
    """Paid tier. Like Claude, it cannot be called without its own budget."""

    def __init__(self, api_key: str, budget: Budget, model: str = GEMINI_LITE, post=_post):
        if budget.provider != "gemini":
            raise ValueError("Gemini needs its own budget")
        self.api_key, self.budget, self.model, self.post = api_key, budget, model, post

    def ask(self, instructions: str, content: str, max_output_tokens: int = 4096) -> Reply:
        reservation = self.budget.reserve(worst_case_usd(self.model, instructions + content, max_output_tokens))
        try:
            data = self.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                {"x-goog-api-key": self.api_key},
                {"systemInstruction": {"parts": [{"text": instructions}]},
                 "contents": [{"parts": [{"text": content}]}],
                 "generationConfig": {"maxOutputTokens": max_output_tokens,
                                      "responseMimeType": "application/json"}})
        except Rejected:
            self.budget.release(reservation)
            raise
        # A timeout, a 5xx or a reply without usage keeps its reservation.
        usage = data.get("usageMetadata")
        if not usage:
            raise ModelError("Gemini reply had no usage data")
        tokens_in = usage.get("promptTokenCount", 0)
        tokens_out = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        cost = cost_usd(self.model, tokens_in, tokens_out)
        self.budget.settle(reservation, cost)
        self.budget.receipt(self.model, str(data.get("responseId") or ""), instructions, cost)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError) as e:
            raise ModelError("Gemini returned no text") from e
        return Reply(text, self.model, tokens_in, tokens_out, cost)


class Claude:
    """Every call goes through the budget. There is no way to call it without one."""

    def __init__(self, api_key: str, model: str, budget: Budget, post=_post):
        if budget.provider != "claude":
            raise ValueError("Claude needs its own budget")
        self.api_key, self.model, self.budget, self.post = api_key, model, budget, post

    def ask(self, instructions: str, content: str, max_output_tokens: int = 4096) -> Reply:
        reservation = self.budget.reserve(worst_case_usd(self.model, instructions + content, max_output_tokens))
        system: dict = {"type": "text", "text": instructions}
        if len(instructions) >= CACHE_MIN_CHARS:
            system["cache_control"] = {"type": "ephemeral"}
        try:
            data = self.post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                {"model": self.model, "max_tokens": max_output_tokens,
                 "system": [system], "messages": [{"role": "user", "content": content}]})
        except Rejected:
            self.budget.release(reservation)
            raise
        # A timeout or 5xx keeps its reservation: the call may have been billed.
        usage = data.get("usage", {})
        fresh = usage.get("input_tokens", 0)
        written = usage.get("cache_creation_input_tokens", 0)
        read = usage.get("cache_read_input_tokens", 0)
        tokens_out = usage.get("output_tokens", 0)
        if not usage:
            raise ModelError("Claude reply had no usage data")
        cost = cost_usd(self.model, fresh, tokens_out, written, read)
        self.budget.settle(reservation, cost)
        self.budget.receipt(self.model, str(data.get("id") or ""), instructions, cost)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        if not text:
            raise ModelError("Claude returned no text")
        return Reply(text, self.model, fresh + written + read, tokens_out, cost)
