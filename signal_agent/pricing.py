"""Claude API prices, USD per million tokens.

Source: https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-25).
Update this table when prices change: the budget guard depends on it.
"""
from __future__ import annotations

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"
OPUS = "claude-opus-5-6"

# model -> [(max prompt tokens for this tier, input price, output price)]
PRICES: dict[str, list[tuple[float, float, float]]] = {
    HAIKU: [(100_000, 0.10, 0.50), (float("inf"), 0.50, 2.50)],
    SONNET: [(float("inf"), 2.0, 10.0)],
    OPUS: [(float("inf"), 4.0, 20.0)],
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    if model not in PRICES:
        # An unknown price must never be treated as free.
        raise ValueError(f"No price listed for {model}; add it to pricing.py first")
    for limit, price_in, price_out in PRICES[model]:
        if input_tokens <= limit:
            return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
    raise AssertionError("unreachable")


def worst_case_usd(model: str, prompt: str, max_output_tokens: int) -> float:
    """Upper bound for one call, computed before it is sent.

    A token covers at least one byte of text, so the byte length bounds the
    prompt tokens. The margin covers the few tokens the API adds itself.
    """
    prompt_bound = len(prompt.encode("utf-8")) + 1_000
    return cost_usd(model, prompt_bound, max_output_tokens)
