# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""What a question costs, in US dollars, from the tokens that the API reports.

It is an estimate, for the usage and the monthly limit: the invoice of the provider
is the reference.
"""

import json

# Dollars per million tokens: the list prices of December 2026. The administrator can
# change them (parameter «prices») when they change or when another model is used.
# «cache_write» is the price of what is kept for one hour.
PRICES = {
    "claude-haiku-5-5": {
        "input": 0.1,
        "output": 0.5,
        "cache_write": 0.2,
        "cache_read": 0.01,
        # A prompt longer than this has other prices
        "long": {
            "above": 100000,
            "input": 0.5,
            "output": 2.5,
            "cache_write": 1.0,
            "cache_read": 0.05,
        },
    },
    "claude-sonnet-5-6": {
        "input": 2.0,
        "output": 10.0,
        "cache_write": 4.0,
        "cache_read": 0.1,
    },
}
KINDS = ("input", "output", "cache_write", "cache_read")


def label(model):
    """«claude-haiku-5-5» as people read it: «Claude Haiku 5.5»."""
    words = [word for word in model.split("-") if word]
    names = [word.capitalize() for word in words if not word.isdigit()]
    # The longest number is the day when it came out.
    version = ".".join(word for word in words if word.isdigit() and len(word) < 8)
    return " ".join([*names, version]).strip()


def read_prices(text):
    """The price list of the settings, or the one above if it cannot be read.

    :return: ``(prices, problem)``; the problem is empty when the text is right
    """
    if not (text or "").strip():
        return PRICES, ""
    try:
        prices = json.loads(text)
    except ValueError as error:
        return PRICES, str(error)
    if not isinstance(prices, dict):
        return PRICES, "it is not an object"
    for model, price in prices.items():
        rates = [price, *([price["long"]] if _has_long(price) else [])]
        for rate in rates:
            if not isinstance(rate, dict):
                return PRICES, model
            if any(not isinstance(rate.get(kind), int | float) for kind in KINDS):
                return PRICES, model
    return prices, ""


def _has_long(price):
    return isinstance(price, dict) and bool(price.get("long"))


def cost(prices, model, input_tokens=0, output_tokens=0, cache_write=0, cache_read=0):
    """Dollars of one request. A model without a price costs like the dearest one."""
    if not prices:
        return 0.0
    price = prices.get(model) or max(prices.values(), key=lambda item: item["input"])
    prompt = input_tokens + cache_write + cache_read
    if _has_long(price) and prompt > price["long"].get("above", 0):
        price = price["long"]
    dollars = (
        input_tokens * price["input"]
        + output_tokens * price["output"]
        + cache_write * price["cache_write"]
        + cache_read * price["cache_read"]
    ) / 1_000_000
    return round(dollars, 6)
