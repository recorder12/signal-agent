"""Claude and Gemini API prices, USD per million tokens.

Sources: https://platform.claude.com/docs/en/about-claude/pricing and
https://aistudio.google.com/docs/pricing (checked 2026-12-25).
Gemini 3.8 Flash uses the higher price that starts on 2027-01-01.
Update this table when prices change: the budget guard depends on it.
"""
from __future__ import annotations

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"
WEB_SEARCH_USD = 0.01  # for each search Claude makes
GEMINI_LITE = "gemini-3.5-flash-lite"
GEMINI_FLASH = "gemini-3.8-flash"
NEON = "gemini-4-neon"        # checked 2026-12-28

# model -> [(max prompt tokens for this tier, input price, output price)]
PRICES: dict[str, list[tuple[float, float, float]]] = {
    HAIKU: [(100_000, 0.10, 0.50), (float("inf"), 0.50, 2.50)],
    SONNET: [(float("inf"), 2.0, 10.0)],
    OPUS: [(float("inf"), 4.0, 20.0)],
    GEMINI_LITE: [(float("inf"), 0.30, 2.50)],
    GEMINI_FLASH: [(float("inf"), 1.50, 7.50)],
    NEON: [(float("inf"), 3.0, 15.0)],
}


CACHE_WRITE = 1.25  # five-minute cache, relative to the input price
CACHE_READ = {HAIKU: 0.10, SONNET: 0.05, OPUS: 0.05}


def cost_usd(model: str, input_tokens: int, output_tokens: int,
             cache_write: int = 0, cache_read: int = 0) -> float:
    if model not in PRICES:
        # An unknown price must never be treated as free.
        raise ValueError(f"No price listed for {model}; add it to pricing.py first")
    billed_in = input_tokens + cache_write * CACHE_WRITE + cache_read * CACHE_READ.get(model, 1.0)
    for limit, price_in, price_out in PRICES[model]:
        if input_tokens + cache_write + cache_read <= limit:
            return (billed_in * price_in + output_tokens * price_out) / 1_000_000
    raise AssertionError("unreachable")


def worst_case_usd(model: str, prompt: str, max_output_tokens: int) -> float:
    """Upper bound for one call, computed before it is sent.

    A token covers at least one byte of text, so the byte length bounds the
    prompt tokens. The margin covers the few tokens the API adds itself.
    """
    prompt_bound = len(prompt.encode("utf-8")) + 1_000
    # Assume every token is a cache write, the most expensive kind of input.
    return cost_usd(model, 0, max_output_tokens, cache_write=prompt_bound)
