"""Cloud model prices are read from the model list, in the right unit.

OpenRouter publishes ``pricing: {prompt, completion}`` as USD *per token*
strings. A field called "per million" that stores the per-token value is off by
10^6, and a zero would read as measured. The parser converts once, here, and
omits the key when the endpoint publishes no price.
"""
from __future__ import annotations

from adverge.routing.provider_client import parse_models

OPENROUTER = {
    "data": [
        {"id": "deepseek/deepseek-v4.1-flash",
         "name": "DeepSeek V4.1 Flash",
         "pricing": {"prompt": "0.00000002",
                     "completion": "0.0000002",
                     "input_cache_read": "0.000000001"}},
        {"id": "local/example", "name": "Local example"},
    ]
}


def test_per_token_prices_become_per_million():
    rows = {row["id"]: row for row in parse_models(OPENROUTER)}
    assert rows["deepseek/deepseek-v4.1-flash"]["usd_per_million_input"] == 0.02
    assert rows["deepseek/deepseek-v4.1-flash"]["usd_per_million_output"] == 0.2


def test_a_model_with_no_published_price_carries_no_price_key():
    rows = {row["id"]: row for row in parse_models(OPENROUTER)}
    assert "usd_per_million_input" not in rows["local/example"]
    assert "usd_per_million_output" not in rows["local/example"]


def test_a_non_numeric_price_is_omitted_not_zero():
    rows = parse_models({"data": [{"id": "x", "pricing": {"prompt": "free"}}]})
    assert rows[0].get("usd_per_million_input") is None
    assert "usd_per_million_input" not in rows[0]


def test_a_negative_price_is_refused():
    rows = parse_models({"data": [{"id": "x", "pricing": {"prompt": -1}}]})
    assert "usd_per_million_input" not in rows[0]
