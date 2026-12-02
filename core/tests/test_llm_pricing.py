"""#145 OpenRouter Pricing-Tracking.

provider_from_model() muss openrouter/-Präfix erkennen.
cost_micros() darf für OpenRouter keine Exception werfen (Option A: None).
"""
from __future__ import annotations

from hydrahive.llm._pricing import Pricing, cost_micros, lookup, provider_from_model


def test_openrouter_prefix_erkannt():
    assert provider_from_model("openrouter/mistralai/mistral-large") == "openrouter"


def test_openrouter_prefix_erkannt_kurz():
    assert provider_from_model("openrouter/x-ai/grok-4.20") == "openrouter"


def test_andere_provider_unveraendert():
    assert provider_from_model("claude-sonnet-4-6") == "anthropic"
    assert provider_from_model("gpt-4o") == "openai"
    assert provider_from_model("unknown-model-xyz") == "other"


def test_claude_opus_5_pricing_is_current():
    assert lookup("anthropic", "claude-opus-5") == Pricing(
        input=0.5,
        output=2.5,
        cache_read=0.05,
        cache_creation=0.625,
    )


def test_cost_micros_openrouter_gibt_none_nicht_crash():
    result = cost_micros(
        "openrouter", "openrouter/mistralai/mistral-large",
        prompt_tokens=1000, completion_tokens=500,
        cache_read_tokens=0, cache_creation_tokens=0,
    )
    assert result is None


def test_micros_pro_dollar_passt_zur_preistabelle():
    """Sonnet 4: 1 Mio. Input-Token = 3 USD (Tabelle: 0,3 Micros/Token) → 300.000 Micros → 3,00 USD.
    Teilen durch 1e6 ergäbe 0,30 USD (Faktor 10 zu klein)."""
    from hydrahive.llm._pricing import MICROS_PER_USD, micros_to_usd

    m = cost_micros("anthropic", "claude-sonnet-4-6", prompt_tokens=1_000_000, completion_tokens=0,
                    cache_read_tokens=0, cache_creation_tokens=0)
    assert m == 300_000 and MICROS_PER_USD == 100_000
    assert micros_to_usd(m) == 3.0
