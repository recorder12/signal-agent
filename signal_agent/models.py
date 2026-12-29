"""Direct HTTP calls to Gemini and Claude. No SDK and no agent framework."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .budget import Budget
from .pricing import GEMINI_LITE, WEB_SEARCH_USD, cost_usd, worst_case_usd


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


def _post(url: str, headers: dict[str, str], body: dict, timeout: int = 300) -> dict:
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
        """Thinking counts toward the limit here too, so an answer that was cut off is asked for once more with twice the room."""
        try:
            return self._ask(instructions, content, max_output_tokens)
        except CutOff:
            return self._ask(instructions, content, max_output_tokens * 2)

    def _ask(self, instructions: str, content: str, max_output_tokens: int) -> Reply:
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
        self.budget.receipt(self.model, str(data.get("responseId") or ""), instructions, cost, (tokens_in, tokens_out))
        if (data.get("candidates") or [{}])[0].get("finishReason") == "MAX_TOKENS":
            raise CutOff(f"Gemini's answer was cut off at {max_output_tokens} tokens")
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError) as e:
            raise ModelError("Gemini returned no text") from e
        return Reply(text, self.model, tokens_in, tokens_out, cost)


class CutOff(ModelError):
    """The answer used up its limit."""


class Claude:
    """Every call goes through the budget. There is no way to call it without one."""

    def __init__(self, api_key: str, model: str, budget: Budget, post=_post):
        if budget.provider != "claude":
            raise ValueError("Claude needs its own budget")
        self.api_key, self.model, self.budget, self.post = api_key, model, budget, post

    def ask(self, instructions: str, content: str, max_output_tokens: int = 4096) -> Reply:
        """Thinking counts toward the limit, so an answer can be cut off or missing. Then it is asked once more, with twice the room and less thinking."""
        try:
            return self._ask(instructions, content, max_output_tokens)
        except CutOff:
            return self._ask(instructions, content, max_output_tokens * 2, "low")

    def _ask(self, instructions: str, content: str, max_output_tokens: int, effort: str | None = None) -> Reply:
        reservation = self.budget.reserve(worst_case_usd(self.model, instructions + content, max_output_tokens))
        system: dict = {"type": "text", "text": instructions}
        if len(instructions) >= CACHE_MIN_CHARS:
            system["cache_control"] = {"type": "ephemeral"}
        try:
            data = self.post(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                {"model": self.model, "max_tokens": max_output_tokens,
                 "system": [system], "messages": [{"role": "user", "content": content}]} | ({"output_config": {"effort": effort}} if effort else {}))
        except Rejected:
            self.budget.release(reservation)
            raise
        used, cost = self._pay(reservation, data, instructions)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        if data.get("stop_reason") == "max_tokens":
            raise CutOff(f"Claude's answer was cut off at {max_output_tokens} tokens")
        if not text:
            raise ModelError(f"Claude returned no text, stop reason {data.get('stop_reason')}")
        return Reply(text, self.model, *used, cost)

    def _pay(self, reservation: float, data: dict, instructions: str) -> tuple[tuple[int, int], float]:
        # A timeout or 5xx keeps its reservation: the call may have been billed.
        usage = data.get("usage", {})
        if not usage:
            raise ModelError("Claude reply had no usage data")
        fresh = usage.get("input_tokens", 0)
        written = usage.get("cache_creation_input_tokens", 0)
        read = usage.get("cache_read_input_tokens", 0)
        tokens_out = usage.get("output_tokens", 0)
        searches = (usage.get("server_tool_use") or {}).get("web_search_requests", 0)
        cost = cost_usd(self.model, fresh, tokens_out, written, read) + searches * WEB_SEARCH_USD
        self.budget.settle(reservation, cost)
        self.budget.receipt(self.model, str(data.get("id") or ""), instructions, cost, (fresh + written + read, tokens_out), searches)
        return (fresh + written + read, tokens_out), cost

    def search(self, instructions: str, content: str, searches: int = 3, max_output_tokens: int = 2048) -> tuple[Reply, dict[str, str]]:
        """Like ask, with web search, for prompts that answer in JSON. Also returns {address: title} of every page the search found."""
        messages, found = [{"role": "user", "content": content}], {}
        tokens_in = tokens_out = total = 0
        for last in (False, True):
            limit = max_output_tokens * (2 if last else 1)
            # Pages found on the way count as input, so far more is reserved than the question itself needs.
            reservation = self.budget.reserve(worst_case_usd(self.model, instructions + content, limit)
                                              + cost_usd(self.model, 150_000, 0) + (0 if last else searches * WEB_SEARCH_USD))
            try:
                data = self.post(
                    "https://api.anthropic.com/v1/messages",
                    {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                    {"model": self.model, "max_tokens": limit, "system": instructions, "messages": messages,
                     "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": searches}]}
                    | ({"tool_choice": {"type": "none"}} if last else {}))
            except Rejected:
                self.budget.release(reservation)
                raise
            used, cost = self._pay(reservation, data, instructions)
            tokens_in, tokens_out, total = tokens_in + used[0], tokens_out + used[1], total + cost
            blocks = data.get("content", [])
            for b in blocks:
                if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
                    found.update({r["url"]: r.get("title") or r["url"] for r in b["content"] if r.get("url")})
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            if "{" in text and "}" in text and data.get("stop_reason") != "max_tokens":
                return Reply(text, self.model, tokens_in, tokens_out, total), found
            # It can use up its searches and stop without an answer, or be cut off. It is asked once more, with what it found and twice the room.
            messages = messages + [{"role": "assistant", "content": blocks}, {"role": "user", "content": "Stop searching. Answer now with only the JSON."}]
        raise ModelError(f"Claude gave no answer after searching, stop reason {data.get('stop_reason')}")
