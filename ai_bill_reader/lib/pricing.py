"""What a reading costs, in US dollars, from the tokens the API reports.

An estimate for the usage log and the monthly cap: the bill of the API
provider is the reference. Prices per million tokens (input, output); the
long-prompt rate applies when the whole prompt is longer than the threshold.
"""

MODELS = {
    "claude-haiku-5-5": {
        "label": "Claude Haiku 5.5",
        "rates": [(100_000, 0.10, 0.50), (None, 0.50, 2.50)],
    },
    "claude-sonnet-5-6": {
        "label": "Claude Sonnet 5.6",
        "rates": [(None, 2.00, 10.00)],
    },
}
DEFAULT_MODEL = "claude-haiku-5-5"
CACHE_WRITE = 1.25  # 5-minute cache writes, times the input rate
CACHE_READ = 0.10


def rates(model, prompt_tokens):
    """``(input, output)`` dollars per million tokens."""
    info = MODELS.get(model) or MODELS[DEFAULT_MODEL]
    for threshold, input_rate, output_rate in info["rates"]:
        if threshold is None or prompt_tokens <= threshold:
            return input_rate, output_rate
    return info["rates"][-1][1:]


def cost(model, input_tokens=0, output_tokens=0, cache_write=0, cache_read=0):
    prompt = input_tokens + cache_write + cache_read
    input_rate, output_rate = rates(model, prompt)
    dollars = (
        input_tokens * input_rate
        + cache_write * input_rate * CACHE_WRITE
        + cache_read * input_rate * CACHE_READ
        + output_tokens * output_rate
    ) / 1_000_000
    return round(dollars, 6)
